"""Offline plumbing for talklib/ai_readability.py: a fake OpenAI-style server stands in for llama-server."""
from __future__ import annotations

import base64, hashlib, json, math, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from talklib import fetch_l3_model as model_files
from talklib import ai_readability as ar, route_benchmark


class Echo(BaseHTTPRequestHandler):
    """Restores by echoing the compressed paragraph back; the judge says YES unless A == B differs in length."""

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["messages"][0]["content"]
        if prompt.startswith("Two "):  # judge: only logprobs matter, never the generated text
            a, b = prompt.rsplit("\nA: ", 1)[1].split("\nB: ")
            p_yes = 0.9 if abs(len(a) - len(b)) < 3 else 0.2
            top = [{"token": "YES", "logprob": math.log(p_yes)}, {"token": " no", "logprob": math.log(1 - p_yes)}]
            choice = {"finish_reason": "length", "message": {"content": "X"}, "logprobs": {"content": [{"top_logprobs": top}]}}
        else:
            choice = {"finish_reason": "stop", "message": {"content": prompt.split("\n\n", 1)[1]}}
        data = json.dumps({"choices": [choice], "usage": {"completion_tokens": 1}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


@pytest.fixture()
def url():
    srv = HTTPServer(("127.0.0.1", 0), Echo)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/v1/chat/completions"
    srv.shutdown()


def test_presets_are_catalog_driven_and_shards_cover_once():
    p = ar.plan("pr-smoke")
    assert p["restorers"] == ["qwen3-0.6b"] and p["items_per_restorer"] == 39 and p["llama"] == "build"
    jm = json.loads(p["judge_matrix"])["include"]  # the NLI judge fixes its own shard count (1)
    assert [(x["restorer"], x["judge"], x["backend"], x["shard"], x["shards"]) for x in jm] == [
        ("qwen3-0.6b", "mdeberta-xnli-onnx", "nli-onnx", 0, 1),  # the default judge first, then the candidates
        ("qwen3-0.6b", "mdeberta-xnli-onnx-int8", "nli-onnx", 0, 1), ("qwen3-0.6b", "minilm-l6-xnli-onnx", "nli-onnx", 0, 1)]
    llm = json.loads(ar.plan("pr-smoke", judges=["lfm2.5-1.2b-qad"])["judge_matrix"])["include"]
    assert [(x["backend"], x["shard"], x["shards"]) for x in llm] == [("llm-logprob", s, 4) for s in range(4)]
    assert all(x["sha256"] == model_files.load()[x["model"]]["sha256"] for x in json.loads(p["models"])["include"])
    pair = ar.plan("full-pair", shards=2, judges=["qwen-0.5b"])
    assert pair["items_per_restorer"] == 180
    # Every restore shard exactly once; route probes use a separate dependency barrier.
    assert [(x["restorer"], x["shard"]) for x in json.loads(pair["restore_matrix"])["include"]] == [
        (r, s) for r in ("qwen3-0.6b", "qwen3-1.7b") for s in (0, 1)]
    assert [(x["restorer"], x["shard"]) for x in json.loads(pair["route_matrix"])["include"]] == [
        (r, "route") for r in ("qwen3-0.6b", "qwen3-1.7b")]
    assert json.loads(pair["restorer_matrix"]) == {"restorer": ["qwen3-0.6b", "qwen3-1.7b"]}
    # push (accuracy, qwen3-1.7b) never finished the route probe in 900 s: no route job; the weekly 0.6b run keeps it
    assert json.loads(ar.plan("accuracy")["route_matrix"]) == {"include": []}
    assert [x["shard"] for x in json.loads(ar.plan("full")["route_matrix"])["include"]] == ["route"]
    for name, cfg in ar.PRESETS.items():  # every preset resolves against the catalog
        assert all(k in model_files.load() for k in [*cfg["restorers"], *ar.DEFAULTS["judges"]]), name
    items = ar.select(ar.pr.load_json(ar.pr.path("pack", 1)), 1)
    ids = [x["id"] for s in range(4) for x in ar.shard_of(items, s, 4)]
    assert sorted(ids) == sorted(x["id"] for x in items) and len(set(ids)) == len(ids)
    for bad in ({"judges": ["no-such-judge"]}, {"restorers": ["nope"]}, {"llama": "gpu"}):
        with pytest.raises(SystemExit):
            ar.plan("pr-smoke", **bad)
    with pytest.raises(SystemExit):
        ar.plan("no-such-preset")
    assert set(ar.EVENT_PRESETS.values()) <= set(ar.PRESETS)


def test_ci_event_picks_preset(tmp_path, capsys):
    for event, preset in ar.EVENT_PRESETS.items():
        gh = tmp_path / f"{event}.txt"
        assert ar.main(["plan", "--event", event, "--github-output", str(gh)]) == 0
        lines = dict(line.split("=", 1) for line in gh.read_text(encoding="utf-8").splitlines())
        assert lines["preset"] == preset
    with pytest.raises(SystemExit):
        ar.main(["plan", "--event", "push", "--preset", "full"])


def test_restore_merge_judge_report_end_to_end(tmp_path, url):
    for s in range(2):
        assert ar.main(["restore", "--shard", str(s), "--shards", "2", "--per-lang", "1", "--url", url,
                        "--out", str(tmp_path / f"shard-{s}.json")]) == 0
    shard = json.loads((tmp_path / "shard-0.json").read_text(encoding="utf-8"))
    a0 = shard["answers"][0]  # traceable: inputs, raw response and pins are in the shard file
    assert {"id", "prompt", "prompt_sha256", "restore_prompt_sha256", "compressed_text", "response", "raw", "answer"} <= set(a0)
    assert shard["restore_prompt_version"] == ar.RESTORE_PROMPT_VERSION and a0["raw"].startswith("1. ")
    assert a0["restore_prompt_sha256"] == ar.pr.sha256(a0["prompt"]) != a0["prompt_sha256"]
    assert shard["restore"]["sha256"] and shard["restore"]["llama"] == "image" and shard["restore"]["inputs_sha256"]
    assert ar.main(["merge", str(tmp_path / "shard-*.json"), "--out", str(tmp_path / "m.json")]) == 0
    m = json.loads((tmp_path / "m.json").read_text(encoding="utf-8"))
    assert m["items_answered"] == m["items_expected"] == 39
    assert all(v["status"] == "ok" and v["format_followed"] for v in m["items"].values())
    assert m["summary"]["control"]["all"]["format_followed"] == m["summary"]["control"]["all"]["judgements"]
    ctl = m["summary"]["control"]["all"]
    assert ctl["notation_tolerant"] >= ctl["semantic_rule"] >= ctl["exact"]
    assert m["summary"]["control"]["size"]["o200k_delta_pct"] == 0
    assert m["failures"] and all(f["reasons"] for f in m["failures"])
    for s in range(2):
        assert ar.main(["judge", str(tmp_path / "m.json"), "--model", "lfm2.5-1.2b-qad", "--url", url,
                        "--shard", str(s), "--shards", "2", "--out", str(tmp_path / f"judge-{s}.json")]) == 0
    j0 = json.loads((tmp_path / "judge-0.json").read_text(encoding="utf-8"))
    assert j0["judge"]["backend"] == "llm-logprob" and all(0 <= v["score"] <= 1 for v in j0["scores"])
    assert ar.main(["report", str(tmp_path / "m.json"), str(tmp_path / "judge-*.json"),
                    "--out", str(tmp_path / "r.json"), "--markdown", str(tmp_path / "r.md")]) == 0
    r = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert r["ai_readability"] == {"status": "measured", "restorer": "qwen3-0.6b", "judges": ["rule", "lfm2.5-1.2b-qad"]}
    j = r["judges"]["lfm2.5-1.2b-qad"]
    assert j["shards"] == 2 and j["pins"]["sha256"] == model_files.load()["lfm2.5-1.2b-qad"]["sha256"] and j["threshold"] == 0.5
    for meth, s in j["summary"].items():
        assert s["sentences"] == r["rule"][meth]["sentences"]
        assert s["rule_pass_judge_yes"] + s["rule_pass_judge_no"] == r["rule"][meth]["notation_tolerant"]
        assert 0 <= s["agreement_rate"] <= 1 and 0 <= s["mean_score"] <= 1
    assert sum(s["rule_fail_judge_yes"] for s in j["summary"].values()) > 0  # the judge can disagree with the rules
    md = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "agreement with notation_tolerant" in md and "one sentence per line" in md and ar.RESTORE_PROMPT_VERSION in md
    # YES/NO is derived from the scores afterwards: a threshold above every score turns all into NO.
    strict = ar.report(m, ar.expand([str(tmp_path / "judge-*.json")]), threshold=0.95)
    assert all(s["judge_yes"] == 0 for s in strict["judges"]["lfm2.5-1.2b-qad"]["summary"].values())


def test_nli_backend_is_pluggable(tmp_path, url, monkeypatch):
    """The NLI plug-in needs onnxruntime; here a stand-in with the same contract proves the wiring."""
    assert ar.main(["restore", "--per-lang", "1", "--url", url, "--out", str(tmp_path / "shard-0.json")]) == 0
    m = ar.merge([tmp_path / "shard-0.json"])
    seen = {}

    def fake(pairs, entry, model_dir, url_):
        seen["model_dir"] = model_dir
        return [{"score": 1.0 if p["notation_tolerant"] else 0.0, "p_entail_fwd": 1.0, "p_entail_bwd": 1.0} for p in pairs]

    monkeypatch.setitem(ar.JUDGE_BACKENDS, "nli-onnx", fake)
    res = ar.judge(m, "mdeberta-xnli-onnx", url, {}, model_dir=tmp_path)
    assert res["judge"]["backend"] == "nli-onnx" and "llama" not in res["judge"] and seen["model_dir"] == tmp_path
    ar.write(tmp_path / "judge-nli.json", res)
    rep = ar.report(m, [tmp_path / "judge-nli.json"])
    for s in rep["judges"]["mdeberta-xnli-onnx"]["summary"].values():
        assert s["rule_pass_judge_no"] == 0 and s["rule_fail_judge_yes"] == 0  # this stand-in mirrors the rules


@pytest.fixture()
def route_store(tmp_path):
    def tool(name, description):
        return {"type": "function", "function": {"name": name, "description": description,
                                                "parameters": {"type": "object"}}}

    spec = {
        "schema": "tool-route-judgments/1",
        "tools": [tool("fetch_weather", "天気予報"), tool("fetch_music", "音楽の検索")],
        "expected_tools": {"weather": ["fetch_weather"], "none": []},
        "questions": [
            {"text": "天気予報", "kind": "cue", "expected": "weather", "keyword": {"offered": ["fetch_weather"]}},
            {"text": "天気", "kind": "paraphrase", "expected": "weather", "keyword": {"offered": []}},
            {"text": "挨拶", "kind": "plain", "expected": "none", "keyword": {"offered": []}},
        ],
    }
    raw = json.dumps(spec).encode()
    store = tmp_path / "store.jsonl"
    row = {"id": route_benchmark.ENTRY, "sha256": hashlib.sha256(raw).hexdigest(),
           "b64": base64.b64encode(raw).decode()}
    store.write_text(json.dumps({"id": "other"}) + "\n" + json.dumps(row), encoding="utf-8")
    return store


def test_route_compares_answer_and_tool_selection(tmp_path, route_store, monkeypatch, url, capsys):
    def respond(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body["cache_prompt"] is False
        offered = [tool["function"]["name"] for tool in body.get("tools", [])]
        question = body["messages"][1]["content"]
        last = body["messages"][-1]
        if last["role"] == "tool":
            assert last["tool_call_id"] == "weather-1" and "no live tool data" in last["content"]
            assert not offered and "tool_choice" not in body
            choice = {"finish_reason": "stop", "message": {"content": "天気は未確認です"}}
        elif question == "挨拶" and offered:
            choice = {"finish_reason": "length", "message": {"content": "こんにちは"}}
        elif "fetch_weather" in offered:
            assert body["tool_choice"] == "auto"
            choice = {"finish_reason": "tool_calls", "message": {"tool_calls": [
                {"id": "weather-1", "type": "function", "function": {"name": "fetch_weather", "arguments": "{}"}}
            ]}}
        else:
            assert "tools" not in body and "tool_choice" not in body
            choice = {"finish_reason": "stop", "message": {"content": "こんにちは"}}
        payload = {"choices": [choice], "timings": {"prompt_ms": 100, "predicted_ms": 200}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    monkeypatch.setattr(Echo, "do_POST", respond)
    report = tmp_path / "route.json"
    assert ar.main(["route", "--model", "m", "--source", str(route_store), "--url", url, "--out", str(report)]) == 0
    line = capsys.readouterr().out.strip()
    assert line.startswith("ROUTE_RESULT {") and "\n" not in line
    assert "rows" not in json.loads(line[13:])
    result = json.loads(report.read_text(encoding="utf-8"))
    assert result["schema"] == "tool-route-llama/2"
    assert result["entry"] == route_benchmark.ENTRY
    assert result["entry_sha256"] == json.loads(route_store.read_text(encoding="utf-8").splitlines()[-1])["sha256"]
    cue, paraphrase, plain = result["rows"]
    assert len({row["order"][0] for row in result["rows"]}) == 3
    assert cue["methods"]["all"]["llm_inference_seconds"] == 0.6
    assert cue["methods"]["all"]["answer_completion_seconds"] > 0
    skipped = paraphrase["methods"]["keyword"]
    assert skipped["offered"] == [] and skipped["tool_selection_skipped"] and not skipped["correct"]
    assert skipped["answer_completion_seconds"] > 0 and skipped["llm_inference_seconds"] == 0.3
    assert paraphrase["methods"]["ngram"]["selected"] == "fetch_weather"
    assert plain["methods"]["keyword"]["correct"]
    assert not plain["methods"]["all"]["correct"]
    assert plain["methods"]["all"]["answer_completion_seconds"] is None
    keyword = result["summary"]["keyword"]
    assert (keyword["overall"]["correct"], keyword["overall"]["tool_selection_skipped"],
            keyword["overall"]["llm_inference_skipped"]) == (2, 2, 0)
    assert keyword["overall"]["candidate_selection_seconds"] == {"n": 0, "mean_seconds": None}
    assert keyword["overall"]["candidate_preparation_seconds"]["n"] == 3
    assert keyword["plain"]["accuracy"] == 1
    paired = result["paired_vs_all"]["keyword"]["overall"]
    assert paired["tool_selection_inference_seconds"]["all"] == {"n": 1, "mean_seconds": 0.3}
    assert paired["answer_completion_seconds"]["all"]["n"] == 2


def test_route_errors_and_missing_server_timings_are_not_counted_as_zero(route_store, url, monkeypatch):
    def respond(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"choices":[{"finish_reason":"stop","message":{"content":"reply"}}]}')

    monkeypatch.setattr(Echo, "do_POST", respond)
    response = ar.route(str(route_store), url, "m")
    assert response["summary"]["all"]["overall"]["answers_completed"] == 3
    assert response["summary"]["all"]["overall"]["llm_inference_seconds"] == {"n": 0, "mean_seconds": None}
    assert response["summary"]["all"]["overall"]["llm_http_seconds"]["n"] == 3

    down = ar.route(str(route_store), "http://127.0.0.1:9/v1/chat/completions", "m")
    overall = down["summary"]["all"]["overall"]
    assert overall["llm_request_errors"] == 3 and overall["correct"] == 0
    assert overall["answer_completion_seconds"] == {"n": 0, "mean_seconds": None}


def test_unreachable_server_is_recorded_not_raised(tmp_path):
    res = ar.restore(0, 60, "qwen3-0.6b", "http://127.0.0.1:9/v1/chat/completions", 1, ar.llama_pin(None))
    assert res["answers"] and all(a["status"] == "error" for a in res["answers"])
    ar.write(tmp_path / "s.json", res)
    m = ar.merge([tmp_path / "s.json"])
    assert all(f["reasons"][0].startswith("no_answer") or f["reasons"] for f in m["failures"])
    r = ar.report(m, [])
    assert r["judges"] == {} and r["rule"]["control"]["no_answer"] >= 1


def test_restore_prompt_numbers_the_input_sentences_not_the_gold():
    pack = {p["id"]: p for p in ar.pr.load_json(ar.pr.path("pack", 1))}
    gold = {p["id"]: p["sentences"] for p in ar.pr.load_json(ar.pr.SOURCES)["paragraphs"]}
    # Latin: the input splits on ";" into 7 pieces while the gold has 4 sentences; the B mosaic has 4 tiles.
    ctl = pack["la-caesar-01|control"]["compressed_text"]
    assert len(ar.input_sentences(ctl)) == 7 != len(gold["la-caesar-01"])
    assert len(ar.input_sentences(pack["la-caesar-01|BEF"]["compressed_text"])) == 4
    prompt = ar.restore_prompt("la", ctl)
    assert "Its 7 sentences are numbered" in prompt and "Write them in Latin; do not translate." in prompt
    body = prompt.split("\n\n", 1)[1].split("\n")
    assert [ln.split(". ", 1)[0] for ln in body] == [str(k) for k in range(1, 8)]
    assert ar.input_sentences("") == [""]


def test_unnumber():
    assert ar.unnumber("1. Uno.\r\n\n2) Due.\n 3、三。\nNo number.") == "Uno.\nDue.\n三。\nNo number."
    assert ar.pr.split_answer(ar.unnumber("1. A.\n2. B."), 2) == (["A.", "B."], True)


def test_merge_rejects_shards_from_another_restore_prompt(tmp_path, url):
    assert ar.main(["restore", "--per-lang", "1", "--shards", "60", "--url", url, "--out", str(tmp_path / "s.json")]) == 0
    s = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    s["restore_prompt_version"] = "paragraph-restore-v1"  # an old shard (pack prompt, unnumbered answers)
    ar.write(tmp_path / "s.json", s)
    with pytest.raises(SystemExit):
        ar.merge([tmp_path / "s.json"])


@pytest.mark.parametrize("numeric_score", [None, 0.9])
def test_report_separates_model_coverage_from_failed_recovery(tmp_path, numeric_score, monkeypatch):
    merged = {
        "run": "fixture", "prompt_version": "fixture",
        "restore": {"model": "fixture", "repository": "fixture", "revision": "test", "llama_commit": "test"},
        "summary": {}, "items_expected": 2, "items_answered": 1, "shard_elapsed_seconds": [0],
        "pairs": [
            {"id": "restored", "gold_index": [1], "got_index": [1], "method": "control", "notation_tolerant": True},
            {"id": "restored", "gold_index": [2], "got_index": [], "method": "control", "notation_tolerant": False},
        ],
        "failures": [{"method": "control", "reasons": ["no_answer"], "gold_index": [1, 2]}],
    }
    path = tmp_path / "judge.json"
    path.write_text(json.dumps({
        "judge": {"model": "fixture", "threshold": 0.5, "backend": "fixture",
                  "repository": "fixture", "revision": "test"},
        "readability_sha256": ar.pr.sha256(json.dumps(merged, sort_keys=True)),
        "elapsed_seconds": 0,
        "scores": [{"id": "restored", "gold_index": [1], "score": numeric_score}],
    }), encoding="utf-8")

    # Two distinct judges and two shards for the first judge, with exact raw
    # evidence hashes (including the trailing newline/CRLF). Each input is
    # opened once; parsing and provenance must use that same snapshot.
    original = json.loads(path.read_text(encoding="utf-8"))
    second = tmp_path / "judge-second.json"
    second.write_bytes((json.dumps({**original, "scores": []}) + "\r\n").encode("utf-8"))
    other = tmp_path / "judge-other.json"
    other.write_bytes(json.dumps({**original, "judge": {**original["judge"], "model": "other"}}).encode("utf-8"))
    files = [path, other, second]
    digests = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    counts = dict.fromkeys(files, 0)
    open_path = type(path).open

    def counted_open(self, *args, **kwargs):
        if self in counts:
            counts[self] += 1
        return open_path(self, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(type(path), "open", counted_open)
        report = ar.report(merged, files)
    assert counts == dict.fromkeys(files, 1)
    assert list(report["judges"]) == ["fixture", "other"]
    assert report["judges"]["fixture"]["judge_files"] == {f.name: digests[f.name] for f in (path, second)}
    assert report["judges"]["other"]["judge_files"] == {other.name: digests[other.name]}
    assert report["judges"]["fixture"]["shards"] == 2
    assert report["judges"]["other"]["summary"] == report["judges"]["fixture"]["summary"]
    row = report["judges"]["fixture"]["summary"]["control"]
    assert row["sentences"] == 4
    assert row["judge_not_restored"] == 3
    assert row["judge_no"] == row.get("rule_fail_judge_no", 0) == 0
    assert row["scored_sentences"] == int(numeric_score is not None)
    assert row["agreement_rate"] == (None if numeric_score is None else 1.0)
    assert row["judge_equivalent_rate"] == (0.0 if numeric_score is None else 0.25)
    assert "agreement with notation_tolerant (scored only)" in ar.markdown(report)
    assert report["failure_reasons"] == {"no_answer": 1}


# --- judge weights from GitHub Release assets (t1246u / t1247u) -----------------------------------

def test_judges_come_from_this_repos_prereleases_and_cache_keys_name_the_source():
    cat, base = model_files.load(), "https://github.com/myon-bioinformatics/TalkCompress/releases/download/"
    judges = [*ar.DEFAULTS["judges"], *ar.DEFAULTS["judge_candidates"]]
    assert ar.DEFAULTS["judges"] == ["mdeberta-xnli-onnx"]  # candidates never replace the default
    for k in judges:
        e = cat[k]
        assert e["backend"] == "nli-onnx" and "readability" in e["lanes"]
        # tag naming: judge-model-<catalog key>-<first 8 of the HF revision>, one prerelease per entry
        assert e["release_url"] == f"{base}judge-model-{k}-{e['revision'][:8]}/"
        names = [ar.local_name(e, f["filename"]) for f in [e, *e["files"]]]
        assert len(set(names)) == len(names) and "tokenizer.json" in names and "config.json" in names
        assert all(f["bytes"] < 2 * 1024**3 for f in [e, *e["files"]])  # GitHub's per-asset limit
        assert ar.cache_key(k) == f"model-{k}-{e['sha256']}-judge-model-{k}-{e['revision'][:8]}"
    p = ar.plan("pr-smoke")
    keys = {x["model"]: x["cache_key"] for x in json.loads(p["models"])["include"]}
    assert keys["qwen3-0.6b"] == f"model-qwen3-0.6b-{cat['qwen3-0.6b']['sha256']}"  # HF restorers keep their cache
    assert all(x["cache_key"] == keys[x["judge"]] for x in json.loads(p["judge_matrix"])["include"])
    assert all(x["cache_key"] == keys[x["restorer"]]
               for matrix in ("restore_matrix", "route_matrix") for x in json.loads(p[matrix])["include"])
    assert [x["judge"] for x in json.loads(ar.plan("pr-smoke", judges=["minilm-l6-xnli-onnx"])["judge_matrix"])["include"]] == [
        "minilm-l6-xnli-onnx"]


def _release(tmp_path, monkeypatch, onnx: bytes, tok: bytes = b"{}"):
    """A fake catalog entry whose release_url is a local directory (file://), so no network is needed."""
    import hashlib
    rel = tmp_path / "release"; rel.mkdir()
    (rel / "model.onnx").write_bytes(b"ONNX"); (rel / "tokenizer.json").write_bytes(tok)
    entry = {"repository": "o/r", "revision": "0" * 40, "filename": "onnx/model.onnx", "bytes": len(onnx),
             "sha256": hashlib.sha256(onnx).hexdigest(), "url": "https://example.invalid/o/r/onnx/model.onnx",
             "backend": "nli-onnx", "release_url": rel.as_uri() + "/",
             "files": [{"filename": "onnx/tokenizer.json", "bytes": 2, "sha256": hashlib.sha256(b"{}").hexdigest()}]}
    monkeypatch.setattr(model_files, "load", lambda: {"j": entry})
    return rel


def test_fetch_downloads_release_assets_flat_and_records_the_source(tmp_path, monkeypatch):
    rel = _release(tmp_path, monkeypatch, b"ONNX")
    rec = ar.fetch("j", tmp_path / "models/j")
    assert sorted(p.name for p in (tmp_path / "models/j").iterdir()) == ["model.onnx", "provenance.json", "tokenizer.json"]
    assert rec["source"] == rel.as_uri() + "/" and rec["sha256_verified"] and rec["revision"] == "0" * 40
    assert ar.cache_key("j").endswith("-release")  # the tag is the last path segment of release_url


def test_fetch_fails_and_removes_bytes_on_sha256_mismatch(tmp_path, monkeypatch):
    _release(tmp_path, monkeypatch, b"EXPECTED")  # same length, different bytes in the release
    (tmp_path / "release/model.onnx").write_bytes(b"TAMPERED")
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        ar.fetch("j", tmp_path / "models/j")
    assert not (tmp_path / "models/j/model.onnx").exists()  # nothing unverified is left for actions/cache
    assert not list((tmp_path / "models/j").glob("*.part"))
    assert not (tmp_path / "models/j/provenance.json").exists()


def test_fetch_rechecks_cached_files(tmp_path, monkeypatch):
    _release(tmp_path, monkeypatch, b"ONNX")
    ar.fetch("j", tmp_path / "models/j")
    (tmp_path / "models/j/tokenizer.json").write_bytes(b"[]")  # a corrupted cache hit
    with pytest.raises(SystemExit, match="tokenizer.json"):
        ar.fetch("j", tmp_path / "models/j")
    assert not (tmp_path / "models/j/tokenizer.json").exists()
    assert not (tmp_path / "models/j/provenance.json").exists()


def test_route_cohort_rejects_wrong_id_and_corruption(route_store):
    assert route_benchmark.ENTRY == "MAKIMONO.route-judgments"
    spec, sha = route_benchmark.load_cohort(str(route_store), route_benchmark.ENTRY)
    assert len(spec["questions"]) == 3
    row = json.loads(route_store.read_text(encoding="utf-8").splitlines()[-1])
    assert sha == row["sha256"]
    with pytest.raises(ValueError, match="entry not found"):
        route_benchmark.load_cohort(str(route_store), "mcp-toolcall-lab.route-judgments")
    row["sha256"] = "0" * 64
    route_store.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        route_benchmark.load_cohort(str(route_store), route_benchmark.ENTRY)


def test_route_workflow_keeps_restore_dependency_and_artifacts_independent():
    from pathlib import Path
    from fnmatch import fnmatchcase

    text = (Path(__file__).resolve().parents[1] / ".github/workflows/ai-readability.yml").read_text(encoding="utf-8")
    restore = text.split("\n  restore:\n", 1)[1].split("\n  route:\n", 1)[0]
    route = text.split("\n  route:\n", 1)[1].split("\n  merge:\n", 1)[0]
    merge = text.split("\n  merge:\n", 1)[1].split("\n  judge:\n", 1)[0]
    assert "needs: [plan, weights, llama]" in restore and "needs: [plan, weights, llama]" in route
    assert "outputs.restore_matrix" in restore and "outputs.route_matrix" in route
    assert "needs.plan.outputs.route_matrix != '{\"include\":[]}'" in route  # an empty matrix skips the job
    assert "steps: &restore_steps" in restore and "steps: *restore_steps" in route
    assert "if: always()" in restore and "ai_readability stop" in restore and "name: air-shard-" in restore
    assert "needs: [plan, restore]" in merge and "route" not in merge
    pattern = next(line.split("pattern: ", 1)[1] for line in merge.splitlines() if "pattern: " in line)
    pattern = pattern.replace("${{ matrix.restorer }}", "model")
    assert fnmatchcase("air-shard-model-0", pattern) and fnmatchcase("air-shard-model-12", pattern)
    assert not fnmatchcase("air-shard-model-route", pattern)


@pytest.mark.parametrize("failure", ["timeout", "exit", "missing", "success"])
def test_route_warning_records_incomplete_evidence(tmp_path, monkeypatch, capsys, failure):
    import subprocess
    from talklib import model_jobs

    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(model_jobs, "ROOT", tmp_path)
    monkeypatch.setattr(model_jobs, "_air_weights", lambda model: 0)
    monkeypatch.setattr(model_jobs, "_air_server", lambda model, llama, shard: [])
    monkeypatch.setenv("GITHUB_SHA", "test-sha")
    calls = []

    def run(command, **kwargs):
        calls.append(command.argv)
        assert kwargs["timeout"] == 900 and kwargs["check"] is True
        if failure == "timeout":
            raise subprocess.TimeoutExpired("route", 900)
        if failure == "exit":
            raise subprocess.CalledProcessError(1, "route")
        if failure == "success":
            (out / "route-model.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(model_jobs, "run_command", run)
    assert model_jobs.cmd_air_restore(model="model", llama="build", shard="route", shards="2", per_lang="1") == 0
    assert len(calls) == 1 and "route" in calls[0]
    evidence = json.loads((out / "route-status-model.json").read_text(encoding="utf-8"))
    expected = {"timeout": "TimeoutExpired", "exit": "CalledProcessError", "missing": "missing_result", "success": None}[failure]
    assert evidence == {"model": "model", "git_sha": "test-sha",
                        "status": "incomplete" if expected else "completed", "reason": expected}
    assert ("::warning::" in capsys.readouterr().out) == bool(expected)
    assert (out / "route-model.json").is_file() == (failure == "success")


def test_ci_model_calls_reuse_current_interpreter(tmp_path, monkeypatch):
    from talklib import model_jobs

    monkeypatch.setattr(model_jobs, "ROOT", tmp_path)
    monkeypatch.setattr(model_jobs, "run_command", lambda *a, **kw: pytest.fail("extra interpreter"))
    calls = []
    receipt = {"model": "fixture", "sha256_verified": True}
    monkeypatch.setattr(ar, "fetch", lambda *args: calls.append(args) or receipt)
    monkeypatch.setattr(ar, "serve", lambda *args: calls.append(args) or {})
    directory = tmp_path / "models" / "fixture"
    assert model_jobs._air_weights("fixture") == 0
    assert calls == [("fixture", directory)]
    assert json.loads((tmp_path / "out/weights-fixture.json").read_text()) == receipt
    for mode in ("build", "docker"):
        binary = tmp_path / "llama-bin/llama-server" if mode == "build" else None
        args = model_jobs._air_server("fixture", mode, "route")
        assert args == (["--llama-bin", "llama-bin/llama-server"] if binary else [])
        assert calls[-1] == ("fixture", directory, binary, tmp_path / "out/llama-server-fixture-route.log")
