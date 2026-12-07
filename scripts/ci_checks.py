"""CI helper commands for TalkCompress declarative workflows."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from shared import load_vendored

ROOT = Path(__file__).resolve().parents[1]
_cli_args = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
Command, run_command = _cli_args.Command, _cli_args.run_command

COMPILE_ENTRIES = (
    "talkcompress.py",
    "RulePeerCodec/rule_peer_codec.py",
    "SentenceCalibratedMosaic/sentence_calibrated_mosaic.py",
    "ShorthandSessionEdge/shorthand_session_edge.py",
    "DensityFacadeRoute/density_facade_route.py",
    "MorphoGrammarMinimal/morpho_grammar_minimal.py",
    "TokenCostHeuristic/token_cost_heuristic.py",
)

ROUTE_SOURCE = (
    "https://raw.githubusercontent.com/myon-bioinformatics/CaChereCyCle/"
    "df746c7339e70b1ab2bdd0e9f8c62e6afab1278f/store.jsonl"
)


def check_runtime_python(uv_python: str) -> None:
    expected = tuple(int(part) for part in uv_python.split("."))
    print("pytest interpreter:", sys.executable, sys.version)
    if sys.version_info[:2] != expected:
        raise AssertionError(f"{sys.version_info[:2]!r} != {expected!r}")


def select_pytest_targets(run_all: str, selected_suites: str) -> list[str]:
    if run_all != "false":
        return []
    suite_map = {
        '["ci"]': ["tests/test_ci_python_matrix.py", "tests/test_fleet.py"],
        '["svg"]': [
            "tests/test_ci_python_matrix.py",
            "tests/test_fleet.py",
            "tests/test_svg_render.py",
            "tests/test_svg_figure.py",
        ],
        '["ci","svg"]': [
            "tests/test_ci_python_matrix.py",
            "tests/test_fleet.py",
            "tests/test_svg_render.py",
            "tests/test_svg_figure.py",
        ],
    }
    return list(suite_map.get(selected_suites, []))


def cmd_compile_entries() -> int:
    run_command(Command([sys.executable, "-m", "py_compile", *COMPILE_ENTRIES]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_check_python(*, uv_python: str) -> int:
    check_runtime_python(uv_python)
    return 0


def cmd_run_tests(*, run_all: str, selected_suites: str, junitxml: Path, uv_python: str) -> int:
    junitxml.parent.mkdir(parents=True, exist_ok=True)
    run_command(Command([
        "uv", "run", "--locked", "python", "-m", "scripts.ci_checks",
        "check-python", "--uv-python", uv_python,
    ]), check=True, capture=False, cwd=ROOT)
    targets = select_pytest_targets(run_all, selected_suites)
    run_command(Command(["uv", "run", "--locked", "python", "-m", "pytest", "-q", *targets, f"--junitxml={junitxml}"]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_browser_install() -> int:
    run_command(Command([
        "uv", "run", "--locked", "--only-group", "browser", "--python", "3.15",
        "python", "-m", "playwright", "install", "--with-deps", "--only-shell", "chromium",
    ]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_browser_tests(*, junitxml: Path) -> int:
    junitxml.parent.mkdir(parents=True, exist_ok=True)
    run_command(Command([
        "uv", "run", "--locked", "--only-group", "browser", "--python", "3.15",
        "python", "-m", "pytest", "-q", "tests/test_svg_render.py", "tests/test_svg_figure.py",
        f"--junitxml={junitxml}",
    ]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_air_restore(*, model: str, llama: str, shard: str, shards: str, per_lang: str) -> int:
    bin_args = ["--llama-bin", "llama-bin/llama-server"] if llama == "build" else []
    run_command(Command([sys.executable, "-m", "talklib.ai_readability", "fetch", model]), check=True, capture=False, cwd=ROOT)
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "models" / model / "provenance.json", out_dir / f"weights-{model}.json")
    run_command(Command([
        sys.executable, "-m", "talklib.ai_readability", "serve",
        "--model", model, *bin_args, "--log", f"out/llama-server-{model}-{shard}.log",
    ]), check=True, capture=False, cwd=ROOT)
    run_command(Command([
        sys.executable, "-m", "talklib.ai_readability", "restore",
        "--model", model, *bin_args, "--shard", shard, "--shards", shards,
        "--per-lang", per_lang, "--out", f"out/shard-{model}-{shard}.json",
    ]), check=True, capture=False, cwd=ROOT)
    if shard == "0":
        try:
            run_command(Command([
                sys.executable, "-m", "talklib.ai_readability", "route",
                "--model", model, *bin_args, "--out", f"out/route-{model}.json",
                "--source", ROUTE_SOURCE,
            ]), cwd=ROOT, timeout=900, check=True, capture=False)
        except (subprocess.SubprocessError, OSError):
            print("::warning::route comparison did not finish")
    return 0


def cmd_air_stop(*, model: str, shard: str) -> int:
    run_command(Command([sys.executable, "-m", "talklib.ai_readability", "stop", "--log", f"out/llama-server-{model}-{shard}.log"]), capture=False,
         cwd=ROOT, check=False)
    return 0


def cmd_air_verify_judge(*, judge: str) -> int:
    run_command(Command([sys.executable, "-m", "talklib.ai_readability", "fetch", judge]), check=True, capture=False, cwd=ROOT)
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "models" / judge / "provenance.json", out_dir / f"weights-{judge}.json")
    return 0


def cmd_air_judge_nli(*, judge: str, restorer: str, shard: str, shards: str) -> int:
    run_command(Command(["uv", "sync", "--locked", "--only-group", "judge"]), check=True, capture=False, cwd=ROOT)
    run_command(Command([
        "uv", "run", "--no-sync", "python", "-m", "talklib.ai_readability", "judge", "merged/readability.json",
        "--model", judge, "--shard", shard, "--shards", shards,
        "--out", f"out/judge-{restorer}-{judge}-{shard}.json",
    ]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_air_judge_llm(*, judge: str, restorer: str, llama: str, shard: str, shards: str) -> int:
    bin_args = ["--llama-bin", "llama-bin/llama-server"] if llama == "build" else []
    run_command(Command([
        sys.executable, "-m", "talklib.ai_readability", "serve",
        "--model", judge, *bin_args, "--log", f"out/llama-server-{judge}-{shard}.log",
    ]), check=True, capture=False, cwd=ROOT)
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
    run_command(Command([
        "docker", "run", "--detach", "--name", "svg-l3-model", "--cpus=2", "--memory=6g",
        "-p", "127.0.0.1:8080:8080",
        "-v", f"{ROOT / 'models'}:/models:ro",
        "-v", f"{ROOT / 'shared'}:/lab/shared:ro",
        llama_image, "-m", "/models/model.gguf", "--host", "0.0.0.0", "--port", "8080",
        "-c", llama_context, "-t", "2", "-tb", "2", "-ngl", "0", "--parallel", "1",
        "--jinja", "--reasoning-format", "none", "--reasoning", "off", *extra,
    ]), check=True, capture=False)
    for _ in range(90):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=2) as resp:
                if resp.status == 200:
                    return 0
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(2)
    run_command(Command(["docker", "logs", "svg-l3-model"]), capture=False, check=False)
    return 1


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
    for cmd, target in (
        (["docker", "logs", "svg-l3-model"], out_dir / "llama-server.log"),
        (["docker", "inspect", "svg-l3-model"], out_dir / "container.json"),
    ):
        res = run_command(Command(cmd), check=False, capture=True)
        target.write_text((res.stdout or "") + (res.stderr or ""), encoding="utf-8")
    return 0


def cmd_svg_l3_stop() -> int:
    run_command(Command(["docker", "rm", "-f", "svg-l3-model"]), capture=False, check=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("compile-entries", help="Compile top-level and subproject Python entrypoints.")

    cp = sub.add_parser("check-python", help="Verify running interpreter matches UV_PYTHON.")
    cp.add_argument("--uv-python", default=os.environ.get("UV_PYTHON", "3.15"), help="Expected major.minor version.")

    rt = sub.add_parser("run-tests", help="Run affected pytest targets or full suite with JUnit output.")
    rt.add_argument("--run-all", default=os.environ.get("RUN_ALL", "true"), help="Change-detection run_all flag.")
    rt.add_argument("--selected-suites", default=os.environ.get("SELECTED_SUITES", "[]"), help="Selected suites JSON.")
    rt.add_argument("--junitxml", type=Path, default=Path("build/test-results/pytest-3.15.xml"), help="JUnit path.")
    rt.add_argument("--uv-python", default=os.environ.get("UV_PYTHON", "3.15"), help="Expected Python version.")

    sub.add_parser("browser-install", help="Sync browser dependency group and install Playwright Chromium.")

    bt = sub.add_parser("browser-tests", help="Run browser SVG rendering pytest targets with JUnit output.")
    bt.add_argument("--junitxml", type=Path, default=Path("build/test-results/pytest-browser.xml"), help="JUnit path.")

    ar = sub.add_parser("air-restore", help="Fetch weights, start llama-server, restore shard, and run route probe.")
    ar.add_argument("--model", default=os.environ.get("MODEL", ""), help="Restorer model key.")
    ar.add_argument("--llama", default=os.environ.get("LLAMA", ""), help="Llama server mode.")
    ar.add_argument("--shard", default=os.environ.get("SHARD", "0"), help="Shard index.")
    ar.add_argument("--shards", default=os.environ.get("SHARDS", "1"), help="Total shards.")
    ar.add_argument("--per-lang", default=os.environ.get("PER_LANG", "0"), help="Items per language.")

    as_p = sub.add_parser("air-stop", help="Stop ai-readability llama-server for this model/shard.")
    as_p.add_argument("--model", default=os.environ.get("MODEL", ""), help="Model key.")
    as_p.add_argument("--shard", default=os.environ.get("SHARD", "0"), help="Shard index.")

    avj = sub.add_parser("air-verify-judge", help="Verify judge model files and copy provenance.")
    avj.add_argument("--judge", default=os.environ.get("JUDGE", ""), help="Judge model key.")

    ajn = sub.add_parser("air-judge-nli", help="Run NLI ONNX judge for a shard.")
    ajn.add_argument("--judge", default=os.environ.get("JUDGE", ""), help="Judge model key.")
    ajn.add_argument("--restorer", default=os.environ.get("RESTORER", ""), help="Restorer model key.")
    ajn.add_argument("--shard", default=os.environ.get("SHARD", "0"), help="Shard index.")
    ajn.add_argument("--shards", default=os.environ.get("SHARDS", "1"), help="Total shards.")

    ajl = sub.add_parser("air-judge-llm", help="Run LLM logprob judge for a shard.")
    ajl.add_argument("--judge", default=os.environ.get("JUDGE", ""), help="Judge model key.")
    ajl.add_argument("--restorer", default=os.environ.get("RESTORER", ""), help="Restorer model key.")
    ajl.add_argument("--llama", default=os.environ.get("LLAMA", ""), help="Llama server mode.")
    ajl.add_argument("--shard", default=os.environ.get("SHARD", "0"), help="Shard index.")
    ajl.add_argument("--shards", default=os.environ.get("SHARDS", "1"), help="Total shards.")

    arp = sub.add_parser("air-report", help="Generate ai-readability summary report.")
    arp.add_argument("--model", default=os.environ.get("MODEL", ""), help="Restorer model key.")

    sls = sub.add_parser("svg-l3-start", help="Start pinned llama.cpp container for SVG L3.")
    sls.add_argument("--model", default=os.environ.get("MODEL", ""), help="Model key.")
    sls.add_argument("--llama-image", default=os.environ.get("LLAMA_IMAGE", ""), help="Container image.")
    sls.add_argument("--llama-context", default=os.environ.get("LLAMA_CONTEXT", "4096"), help="Context size.")

    slm = sub.add_parser("svg-l3-measure", help="Run shared/svg_l3.py on figures and record exit status.")
    slm.add_argument("--model", default=os.environ.get("MODEL", ""), help="Model key.")

    sub.add_parser("svg-l3-summarize", help="Summarize SVG L3 measurements and append step summary.")

    slc = sub.add_parser("svg-l3-collect", help="Collect SVG L3 container provenance and logs.")
    slc.add_argument("--llama-image", default=os.environ.get("LLAMA_IMAGE", ""), help="Container image.")
    slc.add_argument("--llama-max-tokens", default=os.environ.get("LLAMA_MAX_TOKENS", ""), help="Max tokens.")
    slc.add_argument("--llama-context", default=os.environ.get("LLAMA_CONTEXT", ""), help="Context size.")

    sub.add_parser("svg-l3-stop", help="Remove SVG L3 container if present.")

    args = parser.parse_args(argv)
    if args.command == "compile-entries":
        return cmd_compile_entries()
    if args.command == "check-python":
        return cmd_check_python(uv_python=args.uv_python)
    if args.command == "run-tests":
        return cmd_run_tests(run_all=args.run_all, selected_suites=args.selected_suites,
                             junitxml=args.junitxml, uv_python=args.uv_python)
    if args.command == "browser-install":
        return cmd_browser_install()
    if args.command == "browser-tests":
        return cmd_browser_tests(junitxml=args.junitxml)
    if args.command == "air-restore":
        return cmd_air_restore(model=args.model, llama=args.llama, shard=args.shard,
                               shards=args.shards, per_lang=args.per_lang)
    if args.command == "air-stop":
        return cmd_air_stop(model=args.model, shard=args.shard)
    if args.command == "air-verify-judge":
        return cmd_air_verify_judge(judge=args.judge)
    if args.command == "air-judge-nli":
        return cmd_air_judge_nli(judge=args.judge, restorer=args.restorer, shard=args.shard, shards=args.shards)
    if args.command == "air-judge-llm":
        return cmd_air_judge_llm(judge=args.judge, restorer=args.restorer, llama=args.llama,
                                 shard=args.shard, shards=args.shards)
    if args.command == "air-report":
        return cmd_air_report(model=args.model)
    if args.command == "svg-l3-start":
        return cmd_svg_l3_start(model=args.model, llama_image=args.llama_image, llama_context=args.llama_context)
    if args.command == "svg-l3-measure":
        return cmd_svg_l3_measure(model=args.model)
    if args.command == "svg-l3-summarize":
        return cmd_svg_l3_summarize()
    if args.command == "svg-l3-collect":
        return cmd_svg_l3_collect(llama_image=args.llama_image, llama_max_tokens=args.llama_max_tokens,
                                  llama_context=args.llama_context)
    if args.command == "svg-l3-stop":
        return cmd_svg_l3_stop()
    raise SystemExit(2)


if __name__ == "__main__":
    raise SystemExit(main())
