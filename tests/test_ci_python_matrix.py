"""Offline guards for the Python 3.15 CI lane and its diff selection."""
import sys
from pathlib import Path

import tomllib


WORKFLOW = Path(__file__).resolve().parents[1] / '.github/workflows/ci.yml'


def test_uv_python_is_bound_to_315_for_test_job():
    text = WORKFLOW.read_text()
    test_job = text.split('\n  test:\n', 1)[1].split('\n  browser:', 1)[0]
    assert '\n    env:\n' in test_job
    assert '\n      UV_PYTHON: "3.15"\n' in test_job
    assert '\n          python-version: "3.15"\n' in test_job
    assert 'if: ${{ !cancelled() }}' in test_job
    # The only matrix axis is the lane: the full suite is two halves on separate runners, a selected run is one.
    assert '${{ matrix.python' not in test_job and '${{ matrix.os' not in test_job
    assert "\n      fail-fast: false\n" in test_job
    assert ("        lane: ${{ fromJSON(needs.changes.outputs.run_all != 'false' && '[\"main\",\"heavy\"]' || '[\"main\"]') }}\n") in test_job
    assert 'uv sync' not in test_job
    assert '$GITHUB_PATH' not in test_job
    suffix = "${{ matrix.lane == 'heavy' && '-heavy' || '' }}"
    assert f'uv run --locked --python 3.15 python -S build/nagoyaction/nagoyaction.py localci pytest --junitxml build/test-results/pytest-3.15{suffix}.xml --lane ${{{{ matrix.lane }}}}\n' in test_job
    assert f'          name: junit-py3.15{suffix}\n          path: build/test-results/pytest-3.15{suffix}.xml\n' in test_job
    collector = text.split('\n  failure-identity:\n', 1)[1]
    assert ('"junit-py3.15/pytest-3.15.xml"{0}' in collector
            and "needs.changes.outputs.run_all != 'false' && ',\"junit-py3.15-heavy/pytest-3.15-heavy.xml\"' || ''" in collector)
    assert 'uv run --locked pytest ' not in test_job


def _assert_sentinel_gate(job):
    # 🐺 Err-o-RoadRunner watches each lane's one suite run; 🎭 NagoyAction gates the declared propositions on its observation.
    deps, facts = "build/sentinel-deps", "build/sentinel/sentinel-facts.json"
    suffix = "${{ matrix.lane == 'heavy' && '-heavy' || '' }}"
    junit = f"build/test-results/pytest-3.15{suffix}.xml"
    suite = f"uv run --locked --python 3.15 python -S build/nagoyaction/nagoyaction.py localci pytest --junitxml {junit} --lane ${{{{ matrix.lane }}}}"
    observed = "        if: ${{ !cancelled() && hashFiles('build/sentinel/sentinel-facts.json') != '' }}"
    steps = job.split("\n      - ")
    run = next(i for i, step in enumerate(steps) if "          " + suite in step.splitlines())
    folded = lambda step: " ".join(line.strip() for line in step.split("        run: >-\n", 1)[1].splitlines() if line.startswith("          "))
    assert folded(steps[run]) == (  # default --exit-mode child: the step's exit code is the suite's
        f"python -S {deps}/erroroadrunner/erroroadrunner.py run --timeout 600 --summary"
        f" --junit {junit} --report-json build/sentinel/sentinel.json --facts-json {facts}"
        ' --require "finishes=timed_out == false" --require "not_hung=hung == false"'
        f' --expect "keeps_talking=longest_silence_seconds < 120" -- {suite}')
    # 🤝 The parent's shared action fetches the five providers and runs the gate; its own contents are pinned by the parent's tests.
    shared = "        uses: myon-bioinformatics/myon-bioinformatics/.github/actions/sentinel@main"
    gate, raw = steps[run + 1], steps[run + 2]
    # Not junit-py*: the collector's expected reports and artifact pattern stay exact. Defaults: build/sentinel-deps, build/sentinel.
    assert gate.rstrip("\n").splitlines() == [
        "name: Gate and preserve the suite observation", observed, shared, "        with:", "          stage: gate",
        "          scope: ${{ github.run_id }}/attempt-${{ github.run_attempt }}/py3.15-${{ matrix.lane }}",
        f"          artifact: sentinel-py3.15{suffix}"]
    assert raw.startswith("name: Preserve raw JUnit\n        if: always()\n") and f"          path: {junit}\n" in raw
    callers = [i for i, step in enumerate(steps) if "actions/sentinel@" in step]
    assert callers == [callers[0], run + 1] and callers[0] < run
    assert [line for line in steps[callers[0]].splitlines() if not line.lstrip().startswith("#")] == [
        "name: Fetch the sentinel and its gate providers", shared, "        with:", "          stage: fetch"]
    assert f"path: {deps}/" not in job  # no hand-written provider checkout beside the shared one


def test_suite_runs_under_the_sentinel_and_its_propositions_gate_the_job():
    import pytest

    text = WORKFLOW.read_text(encoding="utf-8")
    job = text.split("\n  test:\n", 1)[1].split("\n  browser:", 1)[0]
    _assert_sentinel_gate(job)
    assert "build/" in (WORKFLOW.parents[2] / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert 'artifact-pattern: "junit-py*"' in text and "timeout-minutes: 15" in job
    gate_if = ("      - name: Gate and preserve the suite observation\n"
               "        if: ${{ !cancelled() && hashFiles('build/sentinel/sentinel-facts.json') != '' }}")
    shared = "        uses: myon-bioinformatics/myon-bioinformatics/.github/actions/sentinel@main\n"
    for old, new in (
            (' --require "not_hung=hung == false"', ""),
            ("run --timeout 600 --summary", "run --timeout 600 --summary --exit-mode signal"),
            (gate_if, gate_if + "\n        continue-on-error: true"),
            (gate_if, gate_if.replace("!cancelled() && ", "")),
            ("          stage: gate\n", "          stage: gate\n          observation: build/other\n"),
            ("/attempt-${{ github.run_attempt }}/py3.15-${{ matrix.lane }}\n", "/py3.15-${{ matrix.lane }}\n"),
            ("artifact: sentinel-py3.15", "artifact: junit-py3.15-sentinel"),
            ("--lane ${{ matrix.lane }}\n", "--lane ${{ matrix.lane }} || true\n"),
            (shared + "        with:\n          stage: fetch\n", shared + "        with:\n          stage: gate\n"),
            ("          stage: fetch\n", "          stage: fetch\n          path: build/other-deps\n"),
            (shared + "        with:\n          stage: fetch\n", shared.replace("@main", "@v1") + "        with:\n          stage: fetch\n"),
            (shared + "        with:\n          stage: gate\n", shared.replace("@main", "@v1") + "        with:\n          stage: gate\n")):
        mutated = job.replace(old, new)
        assert mutated != job, old
        with pytest.raises((AssertionError, StopIteration)):
            _assert_sentinel_gate(mutated)


def test_declared_lanes_reference_real_files():
    root = WORKFLOW.parents[2]
    config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["nagoyaction"]["pytest"]
    heavy = config["heavy"]
    assert len(set(heavy)) == len(heavy) > 0
    common = ["tests/test_ci_python_matrix.py", "tests/test_fleet.py"]
    assert config["suites"] == {"ci": common, "svg": [*common, "tests/test_svg_render.py", "tests/test_svg_figure.py"]}
    assert all((root / path).is_file() for path in heavy + config["suites"]["svg"])


def test_shared_failure_handoff_includes_change_detection():
    text = WORKFLOW.read_text()
    collector = text.split("\n  failure-identity:\n", 1)[1].split("\n  actionlint:\n", 1)[0]
    assert "needs: [changes, test, browser, actionlint, python-result-parity]" in collector
    assert "if: ${{ !cancelled() }}" in collector
    assert "producer-failed: ${{ contains(needs.*.result, 'failure') }}" in collector
    assert "contents: read" in collector and "actions: read" in collector
    assert ": write" not in collector
    lint = text.split("\n  actionlint:\n", 1)[1]
    assert "enforce-rfp: true" in lint
    browser_job = text.split("\n  browser:\n", 1)[1].split("\n  failure-identity:\n", 1)[0]
    assert "sudo apt-get" not in browser_job
    assert ".nano-apt/ci/nano_apt.py --list ci/apt-fonts.txt --install --strict" in browser_job
    assert (WORKFLOW.parents[2] / "ci/apt-fonts.txt").is_file()



def test_onto_history_ci_follows_main_and_artifact_matches_test_contract():
    text = WORKFLOW.read_text()
    job = text.split("\n  test:\n", 1)[1].split("\n  browser:", 1)[0]
    assert ("repository: myon-bioinformatics/OnTautoLogy\n          ref: main\n"
            "          fetch-depth: 0\n          path: build/onto-history\n") in job
    assert "TALKCOMPRESS_ONTO_HISTORY_ROOT: ${{ needs.changes.outputs.run_all != 'false' && matrix.lane == 'main' && 'build/onto-history' || '' }}" in job
    assert job.count("needs.changes.outputs.run_all != 'false' && matrix.lane == 'main'") == 3
    assert "name: onto-snapshot-history" in job
    assert "path: build/measurements/onto-snapshot-history.json" in job
    assert "workflow_dispatch:" not in text

def test_ci_uses_checked_cli_args_for_observed_svg_status(monkeypatch, tmp_path):
    from talklib import model_jobs as checks
    from types import SimpleNamespace
    calls = []
    def observe(command, **kwargs):
        calls.append((command.argv, kwargs))
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(checks, "run_command", observe)
    monkeypatch.setattr(checks, "ROOT", tmp_path)
    from scripts.svg_l3_bench import FIGURES

    source = tmp_path / FIGURES / "fixture.svg"
    source.parent.mkdir(parents=True)
    source.write_text("<svg/>", encoding="utf-8")
    assert checks.cmd_svg_l3_measure(model="fixture") == 0
    assert str(FIGURES / "fixture.svg") in calls[-1][0]
    assert calls[-1][1]["check"] is False
    assert (tmp_path / "out/svg_l3_exit_status.txt").read_text() == "svg_l3_exit_status=1\n"


def test_ci_uses_same_locked_provider_and_canonical_module_entry():
    from talklib import model_jobs
    from shared import load_vendored

    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    assert model_jobs._cli_args is cli
    assert model_jobs.Command is cli.Command
    assert model_jobs.run_command is cli.run_command

    root = WORKFLOW.parents[2]
    result = cli.run_command(
        cli.Command((sys.executable, "-S", "-m", "talklib.model_jobs", "unknown")),
        cwd=root, timeout=15, max_output_bytes=65536,
    )
    assert result.returncode != 0 and "unknown model step" in result.stderr
    for path in (root / ".github/workflows").glob("*.yml"):
        assert "talklib/model_jobs.py " not in path.read_text(encoding="utf-8"), path


def test_single_command_steps_use_native_providers_without_local_wrappers():
    from talklib import model_jobs
    text = WORKFLOW.read_text(encoding="utf-8")
    compile_step = text.split("Compile subproject entries", 1)[1].split("- name:", 1)[0]
    assert "python -S -m py_compile" in compile_step
    entries = ["talkcompress.py","RulePeerCodec/rule_peer_codec.py","SentenceCalibratedMosaic/sentence_calibrated_mosaic.py","ShorthandSessionEdge/shorthand_session_edge.py","DensityFacadeRoute/density_facade_route.py","MorphoGrammarMinimal/morpho_grammar_minimal.py","TokenCostHeuristic/token_cost_heuristic.py"]
    assert all(entry in compile_step and (WORKFLOW.parents[2] / entry).is_file() for entry in entries)
    browser = text.split("\n  browser:\n", 1)[1].split("\n  failure-identity:", 1)[0]
    setup = browser.split("- name: Prepare Chromium via the browser dependency group", 1)[1].split("- ", 1)[0]
    assert "uses: myon-bioinformatics/myon-bioinformatics/.github/actions/setup-chromium@main" in setup
    assert "cli: uv run --locked --only-group browser --python 3.15 python -m playwright" in setup
    assert "profile: shell" in setup
    assert 'cache: "true"' in setup
    assert "uv run --locked --only-group browser --python 3.15 python -m pytest -q" in browser
    assert "tests/test_svg_render.py tests/test_svg_figure.py" in browser
    assert "--junitxml=build/test-results/pytest-browser.xml" in browser
    for command in ("compile-entries", "browser-install", "browser-tests"):
        assert f"talklib.model_jobs {command}" not in text
    assert not any(hasattr(model_jobs, name) for name in ("cmd_compile_entries", "cmd_browser_install", "cmd_browser_tests"))


def test_model_jobs_call_existing_cli_and_native_cleanup_directly():
    from talklib import model_jobs

    root = WORKFLOW.parent
    air = (root / "ai-readability.yml").read_text(encoding="utf-8")
    svg = (root / "svg-l3-matrix.yml").read_text(encoding="utf-8")
    # Provider changes must exercise the real model lanes, not only Python unit tests.
    model_paths = ( "talklib/model_jobs.py", "vendor/makimonolib/__init__.py",
                   "vendor/makimonolib/_cacherecycle.py", "vendor/makimonolib/model_prepare.py",
                   "vendor/makimonolib/model_runtime.py")
    for workflow, events in ((air, ("pull_request",)), (svg, ("pull_request",))):
        for event in events:
            block = workflow.split(f"\n  {event}:\n", 1)[1].split("    paths:\n", 1)[1]
            paths = []
            for line in block.splitlines():
                if not line.startswith("      - "):
                    break
                paths.append(line.removeprefix("      - "))
            assert set(model_paths) <= set(paths)
            assert ("pipelines/air.toml" if workflow == air else "pipelines/svg.toml") in paths
    for command in ("air-stop", "air-judge-nli", "svg-l3-stop"):
        assert f"talklib.model_jobs {command}" not in air + svg
        assert not hasattr(model_jobs, "cmd_" + command.replace("-", "_"))
    assert air.count("continue-on-error: true\n        env:") >= 2
    for model in ("MODEL", "JUDGE"):
        assert f'talklib.ai_readability stop --log "out/llama-server-${model}-$SHARD.log"' in air
    assert "uv sync --locked --only-group judge" in air
    assert "uv run --no-sync python -m talklib.ai_readability judge merged/readability.json" in air
    assert '--out "out/judge-$RESTORER-$JUDGE-$SHARD.json"' in air
    assert "if: always()\n        continue-on-error: true\n        run: python -S -m talklib.ai_readability stop --log out/llama-server.log" in svg


def test_model_pipeline_order_and_failure_cleanup():
    root = WORKFLOW.parents[2]
    for name, workflow, expected in (
        ("air", "ai-readability", ["weights", "serve", "restore", "serve-judge", "judge"]),
        ("svg", "svg-l3-matrix", ["fetch", "start", "measure", "summarize"]),
    ):
        path = f"pipelines/{name}.toml"
        plan = tomllib.loads((root / path).read_text(encoding="utf-8"))
        assert plan["root"] == ".."
        assert [step["name"] for step in plan["step"]] == expected
        for step in plan["step"]:
            if step["name"] == "fetch":
                assert step["run"] == ["python", "talklib/fetch_l3_model.py", "{model}", "models/model.gguf"]
            else:
                assert step["run"][1:] == ["-S", "-m", "talklib.model_jobs", step["name"]]
        text = (WORKFLOW.parent / f"{workflow}.yml").read_text(encoding="utf-8")
        assert "scripts.ci_checks" not in text
        if name == "air":
            assert f"run {path} --only weights serve restore" in text
            assert f"run {path} --only serve-judge judge" in text
        else:
            assert f'run {path} -v "model=$MODEL"' in text
            assert "if: always()\n        run: python -S -m talklib.model_jobs collect" in text
