"""Model server lifecycle and measurement receipts for the AIR and SVG pipelines."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from shared import load_vendored

ROOT = Path(__file__).resolve().parents[1]
_cli_args = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
Command, run_command = _cli_args.Command, _cli_args.run_command

ROUTE_SOURCE = (
    "https://raw.githubusercontent.com/myon-bioinformatics/CaChereCyCle/"
    "80fcde1e6d52522ee0f254684c5cff7425dedd42/store.jsonl"
)


def _air_weights(model: str) -> int:
    from talklib import ai_readability as air

    receipt = air.fetch(model, ROOT / "models" / model)
    air.write(ROOT / "out" / f"weights-{model}.json", receipt)
    return air.out(receipt)


def _binary_args(llama: str) -> list[str]:
    return ["--llama-bin", "llama-bin/llama-server"] if llama == "build" else []


def _air_server(model: str, llama: str, shard: str) -> list[str]:
    from talklib import ai_readability as air

    args = _binary_args(llama)
    binary = Path(args[1]) if args else None
    air.out(air.serve(model, ROOT / "models" / model, ROOT / binary if binary else None,
                      ROOT / "out" / f"llama-server-{model}-{shard}.log"))
    return args


def cmd_air_restore(*, model: str, llama: str, shard: str, shards: str, per_lang: str) -> int:
    bin_args = _binary_args(llama)
    if shard != "route":
        run_command(Command([
            sys.executable, "-m", "talklib.ai_readability", "restore",
            "--model", model, *bin_args, "--shard", shard, "--shards", shards,
            "--per-lang", per_lang, "--out", f"out/shard-{model}-{shard}.json",
        ]), check=True, capture=False, cwd=ROOT)
    else:  # Independent route job; preserve the warning-only measurement policy.
        result = ROOT / "out" / f"route-{model}.json"
        reason = None
        try:
            run_command(Command([
                sys.executable, "-m", "talklib.ai_readability", "route",
                "--model", model, *bin_args, "--out", f"out/route-{model}.json",
                "--source", ROUTE_SOURCE,
            ]), cwd=ROOT, timeout=900, check=True, capture=False)
        except (subprocess.SubprocessError, OSError) as exc:
            reason = type(exc).__name__
        if reason is None and not result.is_file():
            reason = "missing_result"
        if reason is not None:
            print("::warning::route comparison did not finish")
        (ROOT / "out" / f"route-status-{model}.json").write_text(
            json.dumps({"model": model, "git_sha": os.environ.get("GITHUB_SHA"),
                        "status": "incomplete" if reason else "completed",
                        "reason": reason}, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0


def cmd_air_judge_llm(*, judge: str, restorer: str, llama: str, shard: str, shards: str) -> int:
    bin_args = _binary_args(llama)
    run_command(Command([
        sys.executable, "-m", "talklib.ai_readability", "judge", "merged/readability.json",
        "--model", judge, *bin_args, "--shard", shard, "--shards", shards,
        "--out", f"out/judge-{restorer}-{judge}-{shard}.json",
    ]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_air_report(*, model: str) -> int:
    run_command(Command([
        sys.executable, "-m", "talklib.ai_readability", "report", "merged/readability.json",
        f"judges/judge-{model}-*.json", "--out", "report/report.json", "--markdown", "report/summary.md",
    ]), check=True, capture=False, cwd=ROOT)
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as handle:
            handle.write((ROOT / "report" / "summary.md").read_text(encoding="utf-8"))
    return 0


def cmd_svg_l3_start(*, model: str, llama_image: str, llama_context: str) -> int:
    models = json.loads((ROOT / "shared" / "l3_models.json").read_text(encoding="utf-8"))
    template = models[model].get("template") or ""
    extra = ["--chat-template-file", f"/lab/{template}"] if template else []
    from talklib.fetch_l3_model import model_runtime

    runtime = model_runtime()
    runtime.start_detached_model([
        "docker", "run", "--detach", "--name", "svg-l3-model", "--cpus=2", "--memory=6g",
        "-p", "127.0.0.1:8080:8080",
        "-v", f"{ROOT / 'models'}:/models:ro",
        "-v", f"{ROOT / 'shared'}:/lab/shared:ro",
        llama_image, "-m", "/models/model.gguf", "--host", "0.0.0.0", "--port", "8080",
        "-c", llama_context, "-t", "2", "-tb", "2", "-ngl", "0", "--parallel", "1",
        "--jinja", "--reasoning-format", "none", "--reasoning", "off", *extra,
    ], ROOT / "out/llama-server.log", container=True)
    try:
        runtime.LocalModelClient("http://127.0.0.1:8080").wait_ready(timeout=180)
    except runtime.ModelRuntimeError:
        # The always-run collection step captures logs before removing the owned container.
        return 1
    return 0


def cmd_svg_l3_measure(*, model: str) -> int:
    from scripts.svg_l3_bench import FIGURES

    figures = sorted(str(p.relative_to(ROOT)) for p in (ROOT / FIGURES).glob("*.svg"))
    result = run_command(Command([
        sys.executable, "shared/svg_l3.py", *figures,
        "--cmd", "python shared/llama_cmd.py", "--model", model,
        "--source-control", "-o", "out/l3-report.json",
    ]), capture=False, cwd=ROOT, check=False)
    # shared/svg_l3.py exits 1 when any figure fails the DSL; that is a result, not a job failure.
    line = f"svg_l3_exit_status={result.returncode}\n"
    sys.stdout.write(line)
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "svg_l3_exit_status.txt").write_text(line, encoding="utf-8")
    return 0


def cmd_svg_l3_summarize() -> int:
    result = run_command(Command([
        sys.executable, "scripts/svg_l3_bench.py", "summarize",
        "out/l3-report.json", "out/requests.jsonl", "--out-dir", "out",
    ]), capture=False, cwd=ROOT, check=False)
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    summary_md = ROOT / "out" / "summary.md"
    if summary_file and summary_md.is_file():
        with open(summary_file, "a", encoding="utf-8") as handle:
            handle.write(summary_md.read_text(encoding="utf-8"))
    return result.returncode


def cmd_svg_l3_collect(*, llama_image: str, llama_max_tokens: str, llama_context: str) -> int:
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    prov = ROOT / "models" / "model.gguf.provenance.json"
    if prov.is_file():
        shutil.copy2(prov, out_dir / prov.name)
    (out_dir / "run-provenance.json").write_text(json.dumps({
        "llama_image": llama_image,
        "llama_max_tokens": llama_max_tokens,
        "context": llama_context,
        "git_sha": os.environ.get("GITHUB_SHA", ""),
        "event": os.environ.get("GITHUB_EVENT_NAME", ""),
    }, indent=2) + "\n", encoding="utf-8")
    from talklib.fetch_l3_model import model_runtime

    model_runtime().stop_detached_model(out_dir / "llama-server.log", inspection=out_dir / "container.json")
    return 0


def main(step: str) -> int:
    env = os.environ
    match step:
        case "weights" | "verify-judge":
            return _air_weights(env["MODEL" if step == "weights" else "JUDGE"])
        case "serve" | "serve-judge":
            _air_server(env["MODEL" if step == "serve" else "JUDGE"], env["LLAMA"], env["SHARD"])
            return 0
        case "restore":
            return cmd_air_restore(model=env["MODEL"], llama=env["LLAMA"], shard=env["SHARD"],
                                   shards=env["SHARDS"], per_lang=env["PER_LANG"])
        case "judge":
            return cmd_air_judge_llm(judge=env["JUDGE"], restorer=env["RESTORER"], llama=env["LLAMA"],
                                     shard=env["SHARD"], shards=env["SHARDS"])
        case "report":
            return cmd_air_report(model=env["MODEL"])
        case "start":
            return cmd_svg_l3_start(model=env["MODEL"], llama_image=env["LLAMA_IMAGE"], llama_context=env["LLAMA_CONTEXT"])
        case "measure":
            return cmd_svg_l3_measure(model=env["MODEL"])
        case "summarize":
            return cmd_svg_l3_summarize()
        case "collect":
            return cmd_svg_l3_collect(llama_image=env["LLAMA_IMAGE"], llama_context=env["LLAMA_CONTEXT"],
                                      llama_max_tokens=env["LLAMA_MAX_TOKENS"])
        case _:
            raise SystemExit("unknown model step")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("expected one model step")
    raise SystemExit(main(sys.argv[1]))
