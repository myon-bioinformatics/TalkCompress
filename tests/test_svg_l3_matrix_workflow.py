"""#87: SVG L3 matrix workflow and its helper (no quality threshold)."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
from scripts import svg_l3_bench as bench  # noqa: E402


from shared import load_vendored


_cli_args = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
Command = _cli_args.Command
run_cli = _cli_args.run_cli
run_command = _cli_args.run_command

WORKFLOW = ROOT / ".github/workflows/svg-l3-matrix.yml"
from talklib.fetch_l3_model import load as _load_catalog  # noqa: E402
MODELS = _load_catalog()
_TOON = load_vendored("talkcompress_json_structure", "vendor/ironmate/ironlib/json_structure.py")
# 📜 the provider reads the catalog with Ironmate's pinned TOON reader, staged beside it
_READER = ("shared/__init__.py", "vendor/cli_args.py", "vendor/ironmate/ironlib/json_structure.py",
           *(p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "vendor/ironmate/toon_format").glob("*.py"))))


def test_catalog_has_seven_pinned_models_about_6_86_gb():
    assert len(bench.svg_models(MODELS)) == 7  # readability-only entries carry lanes=["readability"]
    for model in MODELS.values():
        assert re.fullmatch(r"[0-9a-f]{40}", model["revision"])
        assert re.fullmatch(r"[0-9a-f]{64}", model["sha256"])
        assert model["revision"] in model["url"]
    assert MODELS["qwen-0.5b"]["sha256"] == "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
    total = sum(m["bytes"] for m in bench.svg_models(MODELS).values())
    assert 6.8e9 < total < 10e9


def test_pull_request_never_fans_out():
    assert bench.select_models("pull_request", "all", MODELS) == ["qwen-0.5b"]
    assert bench.select_models("pull_request", "", MODELS) == ["qwen-0.5b"]


def test_dispatch_default_all_and_selection():
    assert bench.select_models("workflow_dispatch", "", MODELS) == ["qwen-0.5b"]
    assert bench.select_models("workflow_dispatch", "all", MODELS) == list(bench.svg_models(MODELS))
    assert bench.select_models("workflow_dispatch", "lfm3-1.7b, qwen-1.5b,lfm3-1.7b", MODELS) == ["lfm3-1.7b", "qwen-1.5b"]
    with pytest.raises(ValueError):
        bench.select_models("workflow_dispatch", "nope", MODELS)


def test_matrix_cli_writes_github_output(tmp_path):
    out = tmp_path / "o"
    result = run_cli("scripts/svg_l3_bench.py", "matrix", "workflow_dispatch", "all",
                     "--github-output", str(out), cwd=ROOT)
    assert result.returncode == 0, result.stderr
    assert json.loads(out.read_text().split("=", 1)[1]) == {"model": list(bench.svg_models(MODELS))}


@pytest.mark.parametrize("event,choice,catalog,expected,error", [
    ("pull_request", "all", {"qwen-0.5b": {}, "other": {}}, ["qwen-0.5b"], None),
    ("pull_request", "all", {"other": {}}, None, "default SVG L3 model"),
    ("push", "all", {"qwen-0.5b": {"lanes": ["readability"]}, "other": {}},
     None, "default SVG L3 model"),
    ("workflow_dispatch", "all", {"qwen-0.5b": {"lanes": ["readability"]}},
     None, "no SVG L3 models were declared"),
    ("workflow_dispatch", "all", {}, None, "no SVG L3 models were declared"),
    ("workflow_dispatch", "other", {"other": {}}, ["other"], None),
    ("workflow_dispatch", "all", {"other": {}}, ["other"], None),
])
def test_relocation_svg_l3_matrix_requires_declared_models(tmp_path, event, choice, catalog, expected, error):
    import os

    # The real entry and its declared provider are the only staged Python
    # sources; a separate cwd must not supply a fallback catalog.
    root = tmp_path / "移設 コード"
    cwd = tmp_path / "別 作業"
    cwd.mkdir()
    entry = "scripts/svg_l3_bench.py"
    provider = "talklib/fetch_l3_model.py"
    inputs = {name: (ROOT / name).read_bytes() for name in (entry, provider, *_READER)}
    inputs["shared/l3_models.toon"] = _TOON.dump_toon(catalog).encode("utf-8")
    for name, data in inputs.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    out = cwd / "matrix.out"
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
    env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
    result = _cli_args.run_command_bytes(
        Command((sys.executable, "-I", "-S", "-B", str(root / entry),
                 "matrix", event, choice, "--github-output", str(out))),
        cwd=cwd, env=_cli_args.build_env(env, inherit=False), stdin=b"", timeout=20,
        max_output_bytes=16384, allowed_codes=(0, 2),
    )
    if error is not None:
        assert result.returncode == 2 and error.encode() in result.stderr
        assert result.stdout == b"" and not out.exists()
    else:
        assert result.returncode == 0 and result.stderr == b""
        assert json.loads(result.stdout) == {"model": expected}
        assert out.read_bytes() == b"matrix=" + result.stdout
    assert inputs == {name: (root / name).read_bytes() for name in inputs}
    assert all((ROOT / name).read_bytes() == inputs[name] for name in (entry, provider))


# Generate single factors and a bounded, reproducible sample of combinations
# using the locked xprobe provider, not a consumer-side combination engine.
_MATRIX_PROBE = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
_MATRIX_FACTOR_PLAN = _MATRIX_PROBE.relocation_factor_cases(
    ["package", "module", "function", "placement", "cwd"],
    seed=20261215, combination_count=5, max_order=3,
)
_MATRIX_FACTOR_CASES = {
    "provider-" + case["id"]: case for case in _MATRIX_FACTOR_PLAN["cases"]
}


def test_relocation_svg_l3_benchmark_matrix_factor_plan():
    # Independent expected IDs: an empty, truncated or duplicate plan must
    # not silently reduce the parametrized execution coverage.
    expected = [
        "cwd", "function", "module", "package", "placement",
        "function+module+placement", "function+package+placement",
        "cwd+module+package", "package+placement", "cwd+function+module",
    ]
    assert _MATRIX_FACTOR_PLAN["candidate_total"] == 25
    assert _MATRIX_FACTOR_PLAN["selected_count"] == len(expected)
    assert [case["id"] for case in _MATRIX_FACTOR_PLAN["cases"]] == expected
    assert list(_MATRIX_FACTOR_CASES) == ["provider-" + name for name in expected]
    assert all(case["factors"] == case["id"].split("+")
               for case in _MATRIX_FACTOR_PLAN["cases"])


@pytest.fixture(scope="module")
def svg_matrix_relocation_batch(tmp_path_factory, selected_relocation_parameters):
    import os
    from functools import partial

    probe = _MATRIX_PROBE
    entry = "scripts/svg_l3_bench.py"
    provider = "talklib/fetch_l3_model.py"
    catalog = "shared/l3_models.toon"
    models = {"qwen-0.5b": {}, "probe-other": {"lanes": ["svg-l3"]},
              "readability": {"lanes": ["readability"]}}
    inputs = {entry: (ROOT / entry).read_bytes(), provider: (ROOT / provider).read_bytes(),
              catalog: _TOON.dump_toon(models).encode(),
              **{name: (ROOT / name).read_bytes() for name in _READER}}
    root = tmp_path_factory.mktemp("matrix-relocation")
    for name, data in inputs.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def plan(mode):
        layout = {name: name for name in inputs}
        case = _MATRIX_FACTOR_CASES.get(mode)
        if case is not None:
            factors = set(case["factors"])
        elif mode == "provider-combined":
            factors = {"package", "module", "function", "placement", "cwd"}
        elif mode == "provider-uncoordinated":
            factors = {"module"}
        elif mode == "coordinated":
            factors = {"placement", "cwd"}
        else:
            factors = {"cwd"}
        # Change each declared identifier and its known references together.
        renames = {}
        if "package" in factors:
            layout[provider] = layout[provider].replace("talklib/", "probe_lib/")
            renames.setdefault(entry, {})["talklib"] = "probe_lib"
        if "module" in factors:
            layout[provider] = layout[provider].replace("fetch_l3_model.py", "probe_model.py")
            if mode != "provider-uncoordinated":
                renames.setdefault(entry, {})["fetch_l3_model"] = "probe_model"
        if "function" in factors:
            renames.setdefault(entry, {})["load"] = "probe_load"
            renames[provider] = {"load": "probe_load"}
        if "placement" in factors:
            layout = {name: "移設 コード/" + target for name, target in layout.items()}
            layout[entry] = "移設 コード/probe_pkg/renamed.py"
        deleted = {"missing-catalog": catalog, "missing-provider": provider}.get(mode)
        return layout, renames, factors, deleted

    def observe(workspace, placements, *, attempts, change_cwd, shadow):
        cwd = workspace / "別 作業" if change_cwd else placements[entry].parent.parent
        cwd.mkdir(exist_ok=True)
        if shadow:
            fake = cwd / catalog
            fake.parent.mkdir(parents=True)
            fake.write_text("shadow:\n", encoding="utf-8")
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
        result = _cli_args.run_command_bytes(
            Command((sys.executable, "-I", "-S", "-B", str(placements[entry]),
                     "matrix", "workflow_dispatch", "all", "--github-output", "matrix.out")),
            cwd=cwd, env=_cli_args.build_env(env, inherit=False), stdin=b"", timeout=20,
            max_output_bytes=16384, allowed_codes=(0, 1),
        )
        out = cwd / "matrix.out"
        attempts.append((workspace, result.returncode, result.stderr, out.is_file()))
        if result.returncode:
            raise RuntimeError("matrix CLI failed")
        assert json.loads(result.stdout) == {"model": ["qwen-0.5b", "probe-other"]}
        assert out.read_bytes() == b"matrix=" + result.stdout
        return result.stdout

    modes = selected_relocation_parameters("test_relocation_svg_l3_benchmark_matrix_uses_provider", "mode")
    plans = [plan(mode) for mode in modes]
    baseline_attempts = []
    candidate_attempts = [[] for _ in modes]
    trials = [
        {"files": layout,
         **({"delete_files": [deleted]} if deleted else {}),
         **({"python_renames": renames} if renames else {}),
         "observe_candidate": partial(observe, attempts=attempts, change_cwd="cwd" in factors,
                                      shadow=mode in ("shadow", "missing-catalog", "missing-provider"))}
        for mode, (layout, renames, factors, deleted), attempts
        in zip(modes, plans, candidate_attempts, strict=True)
    ]
    reports = probe.relocation_probe_batch(
        root, trials, observe=partial(observe, attempts=baseline_attempts, change_cwd=False, shadow=False))
    assert len(baseline_attempts) == 1 and baseline_attempts[0][1:] == (0, b"", True)
    assert [report["baseline_reused"] for report in reports] == [False] + [True] * (len(modes) - 1)
    assert inputs == {name: (root / name).read_bytes() for name in inputs}
    assert (ROOT / entry).read_bytes() == inputs[entry]
    assert (ROOT / provider).read_bytes() == inputs[provider]
    return {mode: (plan, report, baseline_attempts + attempts)
            for mode, plan, report, attempts in zip(modes, plans, reports, candidate_attempts, strict=True)}


@pytest.mark.parametrize("mode", [
    *_MATRIX_FACTOR_CASES,
    "coordinated", "shadow", "missing-catalog", "missing-provider",
    "provider-combined", "provider-uncoordinated",
])
def test_relocation_svg_l3_benchmark_matrix_uses_provider(record_property, mode, svg_matrix_relocation_batch):
    catalog = "shared/l3_models.toon"
    (layout, renames, _, deleted), report, attempts = svg_matrix_relocation_batch[mode]
    case = _MATRIX_FACTOR_CASES.get(mode)
    if case is not None:
        record_property("svg_l3_matrix_factor_case", json.dumps({
            "seed": _MATRIX_FACTOR_PLAN["seed"], "case": case,
            "candidate_total": _MATRIX_FACTOR_PLAN["candidate_total"],
            "selected_count": _MATRIX_FACTOR_PLAN["selected_count"],
        }, sort_keys=True))
    record_property("svg_l3_matrix_provider_relocation", json.dumps(report, sort_keys=True))
    assert report["candidate_attempted"] is True and len(attempts) == 2, report
    assert attempts[0][1:] == (0, b"", True)
    if deleted:
        assert report["status"] == "deletion_failed", report
        assert attempts[1][1] == 1 and attempts[1][3] is False
        error = b"FileNotFoundError" if deleted == catalog else b"ModuleNotFoundError"
        assert error in attempts[1][2]
    elif mode == "provider-uncoordinated":
        assert report["status"] == "relocated_failed", report
        assert attempts[1][1] == 1 and attempts[1][3] is False
        assert b"ModuleNotFoundError" in attempts[1][2]
    else:
        assert report["status"] == "pass", report
        assert attempts[1][1:] == (0, b"", True)
        assert report["baseline_sha256"] == report["relocated_sha256"]
    if not deleted:
        assert report["mutation_plan"] == {
            "workspace_root_changed": True,
            "relative_paths_changed": sum(name != target for name, target in layout.items()),
            "contents_changed": len(renames),
            "files_removed": 0,
        }, report
        changed = bool(renames or any(name != target for name, target in layout.items()))
        assert (report["baseline_snapshot_sha256"] != report["candidate_snapshot_sha256"]) == changed
    assert all(not workspace.exists() for workspace, *_ in attempts)


def _req(fig, completed=True, usage=(10, 5)):
    row = {"figure": fig, "answer_completed": completed, "phase": "roundtrip"}
    row["response"] = {}
    row["usage"] = None if usage is None else {"prompt_tokens": usage[0], "completion_tokens": usage[1]}
    return row


def test_quality_failures_are_raw_numbers_not_failures():
    report = {"meta": {"model": "m", "max_tokens_env": "2048"}, "reports": [
        {"figure": "a.svg", "dsl_ok": False, "errors": ["bad element"], "description": "d"},
        {"figure": "b.svg", "dsl_ok": True, "hits": 1, "total": 4, "status": "incomplete", "unscorable": 2,
         "description": "d", "source_control": {"hits": 4, "total": 4, "status": "scored"}},
    ]}
    s = bench.summarize(report, [_req("a.svg"), _req("b.svg", completed=False), _req("b.svg")], ["a.svg", "b.svg"])
    assert s["measurement_complete"] is True
    a, b = s["figures"]
    assert (a["dsl_ok"], a["roundtrip"], a["completed"]) == (False, None, True)
    assert b["roundtrip"]["hits"] == 1 and b["roundtrip"]["total"] == 4 and b["completed"] is False
    assert b["source_control"]["hits"] == 4
    assert b["tokens"] == {"prompt": 20, "completion": 10, "requests": 2, "unfinished_answers": 1}
    assert "| b.svg | no | yes | 1/4 | 4/4 | 20 | 10 | 2 |" in bench.to_markdown(s)


@pytest.mark.parametrize("report,requests,expected", [
    (None, [_req("a.svg")], "report missing"),
    ({"reports": []}, [_req("a.svg")], "figures measured"),
    ({"reports": [{"figure": "a.svg", "execution_errors": {"describe": "boom"}}]}, [_req("a.svg")], "did not complete"),
    ({"reports": [{"figure": "a.svg", "run_error": "timeout"}]}, [_req("a.svg")], "did not complete"),
    ({"reports": [{"figure": "a.svg", "source_control": {"execution_errors": {"color": "x"}}}]}, [_req("a.svg")], "did not complete"),
    ({"reports": [{"figure": "a.svg"}]}, [_req("a.svg", usage=None)], "tokenizer"),
    ({"reports": [{"figure": "a.svg"}]}, [], "no model requests"),
])
def test_incomplete_measurement_fails(report, requests, expected):
    s = bench.summarize(report, requests, ["a.svg"])
    assert s["measurement_complete"] is False
    assert any(expected in p for p in s["problems"])


@pytest.mark.parametrize("mutation,reason", [
    ("foreign", "undeclared SVG"),
    ("missing_figure", "undeclared SVG"),
    ("missing_response", "response missing or invalid"),
    ("null_response", "response missing or invalid"),
    ("bool_prompt", "tokenizer counts"),
    ("negative_completion", "tokenizer counts"),
    ("invalid_usage", "tokenizer counts"),
    ("missing_counts", "tokenizer counts"),
    ("bool_completion", "tokenizer counts"),
])
def test_relocation_svg_l3_benchmark_request_evidence(mutation, reason):
    # The declared figure inventory is independent of the observed request log.
    report = {"reports": [{"figure": "a.svg", "dsl_ok": False}]}
    original = _req("a.svg")
    assert bench.summarize(report, [original], ["a.svg"])["measurement_complete"] is True
    row = _req("a.svg")
    if mutation == "foreign":
        row["figure"] = "renamed.svg"
    elif mutation == "missing_figure":
        del row["figure"]
    elif mutation == "missing_response":
        del row["response"]
        row["answer_completed"] = False
        row["error"] = "TimeoutError"
    elif mutation == "null_response":
        row["response"] = None
    elif mutation == "bool_prompt":
        row["usage"]["prompt_tokens"] = True
    elif mutation == "negative_completion":
        row["usage"]["completion_tokens"] = -1
    elif mutation == "invalid_usage":
        row["usage"] = [10, 5]
    elif mutation == "missing_counts":
        row["usage"] = {}
    elif mutation == "bool_completion":
        row["usage"]["completion_tokens"] = False

    rows = [original, row]
    frozen = json.dumps([report, rows], sort_keys=True)
    summary = bench.summarize(report, rows, ["a.svg"])
    assert summary["measurement_complete"] is False
    assert any(reason in p for p in summary["problems"])
    assert summary["figures"][0]["tokens"]["prompt"] == 10
    assert summary["figures"][0]["tokens"]["completion"] == 5
    assert json.dumps([report, rows], sort_keys=True) == frozen


def test_relocation_svg_l3_benchmark_zero_and_unfinished_are_measurements():
    report = {"reports": [{"figure": "a.svg", "dsl_ok": False, "status": "incomplete"}]}
    result = bench.summarize(report, [_req("a.svg", completed=False, usage=(0, 0))], ["a.svg"])
    assert result["measurement_complete"] is True
    assert result["figures"][0]["completed"] is False
    assert result["figures"][0]["tokens"] == {
        "prompt": 0, "completion": 0, "requests": 1, "unfinished_answers": 1,
    }


def test_summarize_cli_exit_codes(tmp_path):
    figs = tmp_path / "figs"; figs.mkdir(); (figs / "a.svg").write_text("<svg/>")
    rep = tmp_path / "r.json"; req = tmp_path / "q.jsonl"
    rep.write_text(json.dumps({"reports": [{"figure": "a.svg", "dsl_ok": False}]}))
    req.write_text(json.dumps(_req("a.svg")) + "\n")
    cmd = [sys.executable, "scripts/svg_l3_bench.py", "summarize", str(rep), str(req), "--out-dir", str(tmp_path / "o"), "--figures", str(figs)]
    assert run_command(Command(cmd), cwd=ROOT).returncode == 0
    assert json.loads((tmp_path / "o/summary.json").read_text())["figures"][0]["dsl_ok"] is False
    req.write_text("")
    assert run_command(Command(cmd), cwd=ROOT).returncode == 1



@pytest.fixture(scope="module")
def svg_figure_relocation_batch(tmp_path_factory, selected_relocation_parameters):
    import os
    from functools import partial

    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    entry = "scripts/svg_l3_bench.py"
    figure = (bench.FIGURES / "a.svg").as_posix()
    inputs = {
        entry: (ROOT / entry).read_bytes(),
        figure: b"<svg/>",
        "report.json": json.dumps({"reports": [{"figure": "a.svg", "dsl_ok": False}]}).encode(),
        "requests.jsonl": (json.dumps(_req("a.svg")) + "\n").encode(),
    }
    root = tmp_path_factory.mktemp("figure-relocation")
    for name, data in inputs.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def layout_for(mode):
        layout = {name: name for name in inputs}
        if mode == "coordinated":
            layout = {name: "移設 コード/" + name for name in inputs}
            layout[entry] = "移設 コード/probe_pkg/renamed.py"
        return layout

    def observe(workspace, placements, *, attempts, change_cwd, shadow):
        cwd = workspace / "別 作業" if change_cwd else placements[entry].parent.parent
        cwd.mkdir(exist_ok=True)
        if shadow:
            fake = cwd / bench.FIGURES / "b.svg"
            fake.parent.mkdir(parents=True)
            fake.write_text("<svg/>", encoding="utf-8")
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
        attempts.append(workspace)
        result = _cli_args.run_command_bytes(
            Command((sys.executable, "-I", "-S", "-B", str(placements[entry]), "summarize",
                     str(placements["report.json"]), str(placements["requests.jsonl"]), "--out-dir", "out")),
            cwd=cwd, env=_cli_args.build_env(env, inherit=False), stdin=b"", timeout=20,
            max_output_bytes=16384, allowed_codes=(0, 1),
        )
        assert result.returncode == 0, result.stderr
        summary = json.loads((cwd / "out/summary.json").read_bytes())
        assert summary["measurement_complete"] is True and summary["problems"] == []
        assert [(f["figure"], f["dsl_ok"]) for f in summary["figures"]] == [("a.svg", False)]
        assert (cwd / "out/summary.md").read_bytes() == result.stdout
        return json.dumps(summary, sort_keys=True).encode()

    modes = selected_relocation_parameters("test_relocation_svg_l3_benchmark_uses_declared_figures", "mode")
    baseline_attempts = []
    candidate_attempts = [[] for _ in modes]
    trials = [
        {"files": layout_for(mode),
         "observe_candidate": partial(observe, attempts=attempts, change_cwd=True, shadow=mode == "shadow")}
        for mode, attempts in zip(modes, candidate_attempts, strict=True)
    ]
    reports = probe.relocation_probe_batch(
        root, trials, observe=partial(observe, attempts=baseline_attempts, change_cwd=False, shadow=False))
    assert len(baseline_attempts) == 1
    assert [report["baseline_reused"] for report in reports] == [False] + [True] * (len(modes) - 1)
    assert inputs == {name: (root / name).read_bytes() for name in inputs}
    assert (ROOT / entry).read_bytes() == inputs[entry]
    return {mode: (report, baseline_attempts + attempts)
            for mode, report, attempts in zip(modes, reports, candidate_attempts, strict=True)}


@pytest.mark.parametrize("mode", ["cwd", "coordinated", "shadow"])
def test_relocation_svg_l3_benchmark_uses_declared_figures(record_property, mode, svg_figure_relocation_batch):
    report, attempts = svg_figure_relocation_batch[mode]
    record_property("svg_l3_benchmark_relocation", json.dumps(report, sort_keys=True))
    assert report["status"] == "pass" and report["candidate_attempted"] is True, report
    assert report["baseline_sha256"] == report["relocated_sha256"]
    assert len(attempts) == 2 and all(not workspace.exists() for workspace in attempts)


@pytest.mark.parametrize("directory", ["missing", "empty", "populated"])
def test_relocation_svg_l3_benchmark_explicit_figures(tmp_path, directory):
    import os

    figures = tmp_path / "figures"
    if directory != "missing":
        figures.mkdir()
    populated = directory == "populated"
    if populated:
        (figures / "a.svg").write_text("<svg/>", encoding="utf-8")
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"reports": [{"figure": "a.svg", "dsl_ok": False}] if populated else []}),
                      encoding="utf-8")
    requests = tmp_path / "requests.jsonl"
    requests.write_text(json.dumps(_req("a.svg")) + "\n", encoding="utf-8")
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
    env.update({key: str(tmp_path) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
    result = _cli_args.run_command_bytes(
        Command((sys.executable, "-I", "-S", "-B", str(ROOT / "scripts/svg_l3_bench.py"),
                 "summarize", str(report), str(requests), "--out-dir", "out", "--figures", "figures")),
        cwd=tmp_path, env=_cli_args.build_env(env, inherit=False), stdin=b"", timeout=20,
        max_output_bytes=16384, allowed_codes=(0, 1),
    )
    summary = json.loads((tmp_path / "out/summary.json").read_bytes())
    assert result.returncode == (0 if populated else 1)
    assert summary["measurement_complete"] is populated
    assert summary["problems"] == ([] if populated else ["no expected SVG figures were declared"])
    if not populated:
        assert bench.summarize({"reports": []}, [_req("a.svg")], [])["measurement_complete"] is False


def test_workflow_matches_issue_87_decisions():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'LLAMA_MAX_TOKENS: "2048"' in text and 'LLAMA_CONTEXT: "4096"' in text
    assert "pull_request:" in text and "workflow_dispatch:" not in text
    assert "svg_l3_bench.py matrix" in text and "fromJSON(needs.plan.outputs.matrix)" in text
    assert "fail-fast: false" in text
    # svg_l3.py's DSL exit 1 is recorded, not a verdict.
    measure = text.split("Measure every figure", 1)[1].split("- name:", 1)[0]
    assert "nagoyaction.py run pipelines/svg.toml" in measure
    model_jobs_text = (ROOT / "talklib/model_jobs.py").read_text(encoding="utf-8")
    assert '"-c", llama_context' in model_jobs_text and "svg_l3_exit_status=" in model_jobs_text
    assert "upload-artifact" in text and "if: always()" in text
    assert "playwright" not in text.lower() and "svg_render" not in text
    # Distinct from the manual-only svg-l3.yml that #152 removes.
    assert "svg-l3.yml" not in text.replace("svg-l3-matrix.yml", "")


def test_actions_pinned_to_full_sha():
    uses = re.findall(r"uses:\s*(\S+)", WORKFLOW.read_text(encoding="utf-8"))
    assert uses
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), ref


@pytest.mark.parametrize("extra,expected_problems", [
    ([], ["b.svg: no model requests were recorded"]),
    ([_req("wrong.svg")], ["model requests reference undeclared SVG figures", "b.svg: no model requests were recorded"]),
    ([{"response": {}, "usage": {"prompt_tokens": 1, "completion_tokens": 1}}],
     ["model requests reference undeclared SVG figures", "b.svg: no model requests were recorded"]),
])
def test_each_figure_requires_its_own_request_evidence(extra, expected_problems):
    report = {"reports": [
        {"figure": "a.svg", "dsl_ok": False},
        {"figure": "b.svg", "dsl_ok": True, "status": "scored"},
    ]}
    result = bench.summarize(report, [_req("a.svg")] + extra, ["a.svg", "b.svg"])
    assert result["measurement_complete"] is False
    assert result["problems"] == expected_problems
    assert result["figures"][0]["completed"] is True  # DSL failure is still a measured result.
    missing = result["figures"][1]
    assert missing["completed"] is False
    assert missing["tokens"]["requests"] == 0
    assert missing["execution_errors"] == {}  # Missing evidence is not a fabricated execution error.
    # With evidence for both figures, unfinished answers remain results, not quality failures.
    result = bench.summarize(report, [_req("a.svg"), _req("b.svg", completed=False)], ["a.svg", "b.svg"])
    assert result["measurement_complete"] is True


def test_missing_figure_requests_fail_cli_and_preserve_summary(tmp_path):
    figs = tmp_path / "figs"; figs.mkdir()
    for name in ("a.svg", "b.svg"):
        (figs / name).write_text("<svg/>")
    rep = tmp_path / "report.json"
    rep.write_text(json.dumps({"reports": [{"figure": name, "dsl_ok": True} for name in ("a.svg", "b.svg")]}))
    req = tmp_path / "requests.jsonl"
    req.write_text(json.dumps(_req("a.svg")) + "\n")
    out = tmp_path / "out"
    result = run_cli("scripts/svg_l3_bench.py", "summarize", str(rep), str(req),
                     "--out-dir", str(out), "--figures", str(figs), cwd=ROOT)
    assert result.returncode == 1
    summary = json.loads((out / "summary.json").read_text())
    assert summary["measurement_complete"] is False
    assert summary["figures"][1]["tokens"]["requests"] == 0
    assert "b.svg: no model requests were recorded" in (out / "summary.md").read_text()



@pytest.mark.parametrize("data", [b"TOO-LONG", b"x", b"BAD!"])
def test_model_fetch_rejects_invalid_download_before_publish(tmp_path, monkeypatch, data):
    import hashlib
    import io
    from talklib import fetch_l3_model as provider

    expected = b"GOOD"
    target = tmp_path / "model.gguf"

    class ObservedResponse(io.BytesIO):
        def read(self, n=-1):
            assert n == 1 << 20
            assert not target.exists()
            return super().read(n)

    monkeypatch.setattr("urllib.request.urlopen",
                        lambda url, timeout: ObservedResponse(data))
    monkeypatch.setattr(provider, "load", lambda: {"test": {
        "url": "https://example.invalid/model", "bytes": len(expected),
        "sha256": hashlib.sha256(expected).hexdigest(), "template": None,
    }})
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        provider.prepare("test", target)
    assert list(tmp_path.iterdir()) == []


def test_model_fetch_verified_cache_uses_streaming_hash_and_rejects_corruption(tmp_path, monkeypatch):
    import hashlib
    from talklib import fetch_l3_model as provider

    source = tmp_path / "source.gguf"
    source.write_bytes(b"GOOD")
    target = tmp_path / "model.gguf"
    monkeypatch.setattr(provider, "load", lambda: {"test": {
        "url": source.as_uri(), "bytes": 4,
        "sha256": hashlib.sha256(b"GOOD").hexdigest(), "template": None,
    }})
    def forbid_read_bytes(path):
        raise AssertionError("whole-file allocation is unnecessary")
    monkeypatch.setattr(Path, "read_bytes", forbid_read_bytes)
    receipt = provider.prepare("test", target)
    assert receipt["sha256_verified"]
    source.unlink()
    assert provider.prepare("test", target) == receipt
    target.write_bytes(b"BAD!")
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        provider.prepare("test", target)
    assert not target.exists()
    assert not target.with_name("model.gguf.provenance.json").exists()


def test_model_fetch_transport_failure_cleans_temporary_file(tmp_path, monkeypatch):
    import hashlib
    import io
    from talklib import fetch_l3_model as provider

    class Interrupted(io.BytesIO):
        def read(self, n=-1):
            raise OSError("interrupted")

    monkeypatch.setattr("urllib.request.urlopen",
                        lambda url, timeout: Interrupted())
    with pytest.raises(OSError, match="interrupted"):
        provider.ensure_model_file("https://example.invalid/model", tmp_path / "model.gguf",
                                   size=4, sha256=hashlib.sha256(b"GOOD").hexdigest(), label="test")
    assert list(tmp_path.iterdir()) == []
