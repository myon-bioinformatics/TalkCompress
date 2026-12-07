"""Compare tool selection and answer latency on a saved CaChereCyCle cohort.

The archived keyword lists reproduce the original prompts. Only preparing their
tool schemas is timed. An empty candidate list goes directly to answer generation.
After a tool call, a fixed response exercises final answer generation without
running external tools. Timing summaries count completed samples explicitly.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import platform
import re
import time
import unicodedata
import urllib.request
from pathlib import Path
from statistics import fmean

ENTRY = "mcp-toolcall-lab.route-judgments"
METHODS = ("all", "keyword", "ngram")
KINDS = ("cue", "paraphrase", "plain")
NGRAM_SIZES = (2, 3)
NGRAM_LIMIT = 3
NGRAM_MIN_SCORE = 0.10
SYSTEM = "必要なら道具を 1 つ呼ぶ。不要なら短く答える。"
TOOL_RESULT = "Benchmark fixture: no live tool data is available. Give a short final reply."
MAX_TOKENS = 128
TIMEOUT = 30


def load_cohort(source: str, entry: str) -> tuple[dict, str]:
    if "://" in source:
        with urllib.request.urlopen(source, timeout=60) as response:
            text = response.read().decode("utf-8")
    else:
        text = Path(source).read_text(encoding="utf-8")
    for row in map(json.loads, filter(str.strip, text.splitlines())):
        if row["id"] == entry:
            data = base64.b64decode(row["b64"], validate=True)
            sha = hashlib.sha256(data).hexdigest()
            if sha != row["sha256"]:
                raise ValueError(f"checksum mismatch for {entry}")
            spec = json.loads(data)
            if spec.get("schema") != "tool-route-judgments/1":
                raise ValueError(f"unsupported cohort schema: {spec.get('schema')!r}")
            return spec, sha
    raise ValueError(f"CaChereCyCle entry not found: {entry}")


def grams(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    return {word[i:i + n] for word in words for n in NGRAM_SIZES for i in range(len(word) - n + 1)}


def ngram_scores(query: str, index: dict[str, set[str]]) -> dict[str, float]:
    features = grams(query)
    return {
        name: len(features & terms) / math.sqrt(len(features) * len(terms)) if features and terms else 0.0
        for name, terms in index.items()
    }


def choose(method: str, question: dict, tools: dict, index: dict) -> list[dict]:
    if method == "all":
        return list(tools.values())
    if method == "keyword":
        saved = set(question["keyword"]["offered"])
        return [tool for name, tool in tools.items() if name in saved]
    scores = ngram_scores(question["text"], index)
    ranked = sorted(scores, key=scores.get, reverse=True)
    selected = {name for name in ranked[:NGRAM_LIMIT] if scores[name] >= NGRAM_MIN_SCORE}
    # Keep the catalog order for every strategy, including ranking ties.
    return [tool for name, tool in tools.items() if name in selected]


def request(url: str, messages: list[dict], tools: list[dict], settings: dict) -> dict:
    body = {"messages": messages, **settings}
    if tools:
        body.update(tools=tools, tool_choice="auto")
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    record = {"seconds": None, "inference_seconds": None, "finish_reason": None,
              "message": None, "usage": None, "error": None}
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            raw = response.read()
        record["seconds"] = time.perf_counter() - start
        payload = json.loads(raw)
        choice = payload["choices"][0]
        message = choice["message"]
        if not isinstance(message, dict):
            raise ValueError("invalid completion message")
        timings = payload.get("timings") or {}
        ms = [timings.get(key) for key in ("prompt_ms", "predicted_ms")]
        if all(type(value) in (int, float) and math.isfinite(value) and value >= 0 for value in ms):
            record["inference_seconds"] = sum(ms) / 1000
        record.update(finish_reason=choice["finish_reason"], message=message, usage=payload.get("usage"))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        if record["seconds"] is None:
            record["seconds"] = time.perf_counter() - start
    return record


def answer_status(response: dict) -> str:
    if response["error"]:
        return "request_error"
    if response["finish_reason"] != "stop":
        return "unfinished"
    content = response["message"].get("content")
    if response["message"].get("tool_calls") or not isinstance(content, str) or not content.strip():
        return "invalid_answer"
    return "complete"


def tool_call(response: dict, offered: list[str]) -> dict | None:
    message = response["message"] or {}
    calls = message.get("tool_calls")
    if response["finish_reason"] != "tool_calls" or not isinstance(calls, list) or len(calls) != 1:
        return None
    call = calls[0]
    if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
        return None
    return call if call["function"].get("name") in offered else None


def tool_reply(call: dict) -> dict:
    call_id = call["id"]
    if not isinstance(call_id, str) or not call_id:
        raise ValueError("invalid tool call id")
    if not isinstance(json.loads(call["function"]["arguments"]), dict):
        raise ValueError("tool arguments must be a JSON object")
    return {"role": "tool", "tool_call_id": call_id, "content": TOOL_RESULT}


def trial(question: dict, expected: list[str], method: str, tools: dict, index: dict,
          url: str, settings: dict) -> dict:
    start = time.perf_counter()
    candidates = choose(method, question, tools, index)
    offered = [tool["function"]["name"] for tool in candidates]
    prepared = time.perf_counter() - start
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question["text"]}]
    first = request(url, messages, candidates, settings)
    call = tool_call(first, offered)
    selected = call["function"]["name"] if call else None
    status = answer_status(first)
    selection_valid = not candidates or call is not None or status == "complete"
    followup = None
    if call is not None:
        try:
            reply = tool_reply(call)
        except (KeyError, TypeError, ValueError):
            status = "invalid_tool_call"
        else:
            assistant = {**first["message"], "role": "assistant"}
            followup = request(url, [*messages, assistant, reply], [], settings)
            status = answer_status(followup)
    elapsed = time.perf_counter() - start
    requests = [first, followup] if followup is not None else [first]
    times = [record["inference_seconds"] for record in requests]
    return {
        "offered": offered,
        "candidate_hit": bool(set(offered) & set(expected)) if expected else not offered,
        "candidate_preparation_seconds": prepared,
        "candidate_selection_seconds": None if method == "keyword" else prepared,
        "tool_selection_skipped": not candidates,
        "tool_selection_valid": selection_valid,
        "selected": selected,
        "correct": selection_valid and (selected in expected if expected else selected is None),
        "llm_inference_seconds": sum(times) if None not in times else None,
        "llm_http_seconds": sum(record["seconds"] for record in requests),
        "llm_request_count": len(requests),
        "answer_status": status,
        "answer_completion_seconds": elapsed if status == "complete" else None,
        "turn_elapsed_seconds": elapsed,
        "first_request": first,
        "followup_request": followup,
    }


def mean(values) -> dict:
    measured = [value for value in values if value is not None]
    return {"n": len(measured), "mean_seconds": round(fmean(measured), 6) if measured else None}


def summarize(trials: list[dict]) -> dict:
    timing_keys = ("candidate_preparation_seconds", "candidate_selection_seconds", "llm_inference_seconds",
                   "llm_http_seconds", "answer_completion_seconds", "turn_elapsed_seconds")
    correct = sum(result["correct"] for result in trials)
    return {
        "n": len(trials),
        "correct": correct,
        "accuracy": correct / len(trials) if trials else None,
        "candidate_hits": sum(result["candidate_hit"] for result in trials),
        "tool_selection_skipped": sum(result["tool_selection_skipped"] for result in trials),
        "llm_inference_skipped": sum(result["llm_request_count"] == 0 for result in trials),
        "llm_request_errors": sum(
            record["error"] is not None for result in trials
            for record in (result["first_request"], result["followup_request"]) if record is not None
        ),
        "answers_completed": sum(result["answer_status"] == "complete" for result in trials),
        **{key: mean(result[key] for result in trials) for key in timing_keys},
    }


def paired_latency(rows: list[dict], method: str) -> dict:
    pairs = [(row["methods"]["all"], row["methods"][method]) for row in rows]
    # Same questions, with both requests presenting tools and receiving a server response.
    choices = [(a["first_request"], b["first_request"]) for a, b in pairs if all(
        not result["tool_selection_skipped"] and not result["first_request"]["error"] for result in (a, b)
    )]
    timings = [(a["inference_seconds"], b["inference_seconds"]) for a, b in choices
               if a["inference_seconds"] is not None and b["inference_seconds"] is not None]
    answers = [(a["answer_completion_seconds"], b["answer_completion_seconds"]) for a, b in pairs
               if a["answer_completion_seconds"] is not None and b["answer_completion_seconds"] is not None]

    def compare(samples) -> dict:
        return {"all": mean(a for a, _ in samples), method: mean(b for _, b in samples)}

    return {
        "tool_selection_http_seconds": compare([(a["seconds"], b["seconds"]) for a, b in choices]),
        "tool_selection_inference_seconds": compare(timings),
        "answer_completion_seconds": compare(answers),
    }


def route(source: str, url: str, model: str, *, temperature: float, seed: int, entry: str = ENTRY) -> dict:
    spec, sha = load_cohort(source, entry)
    tools = {tool["function"]["name"]: tool for tool in spec["tools"]}
    index_start = time.perf_counter()
    index = {name: grams(f"{name} {tool['function']['description']}") for name, tool in tools.items()}
    index_seconds = time.perf_counter() - index_start
    settings = {"temperature": temperature, "seed": seed, "max_tokens": MAX_TOKENS, "stream": False,
                "cache_prompt": False, "chat_template_kwargs": {"enable_thinking": False}}
    rows = []
    for i, question in enumerate(spec["questions"]):
        expected = spec["expected_tools"][question["expected"]]
        offset = i % len(METHODS)
        order = METHODS[offset:] + METHODS[:offset]
        results = {method: trial(question, expected, method, tools, index, url, settings) for method in order}
        rows.append({"id": i + 1, "text": question["text"], "kind": question["kind"],
                     "expected_family": question["expected"], "expected_tools": expected,
                     "order": order, "methods": results})
    cohorts = {"overall": rows, **{kind: [row for row in rows if row["kind"] == kind] for kind in KINDS}}
    return {
        "schema": "tool-route-llama/2", "model": model, "entry": entry, "entry_sha256": sha, "source": source,
        "runner": {"cpus": os.cpu_count(), "machine": platform.machine()},
        "request": {"settings": settings, "timeout_seconds": TIMEOUT, "system": SYSTEM},
        "keyword": {"source": "saved_candidate_lists", "classification_timed": False},
        "ngram": {"sizes": NGRAM_SIZES, "top_k": NGRAM_LIMIT, "min_cosine": NGRAM_MIN_SCORE,
                  "index_source": "tool_names_and_descriptions", "index_seconds": index_seconds},
        "tool_response": {"mode": "fixed_fixture", "content": TOOL_RESULT},
        "summary": {method: {kind: summarize([row["methods"][method] for row in cohort])
                             for kind, cohort in cohorts.items()} for method in METHODS},
        "paired_vs_all": {method: {kind: paired_latency(cohort, method) for kind, cohort in cohorts.items()}
                          for method in METHODS[1:]},
        "rows": rows,
    }
