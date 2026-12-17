"""Offline guards for the Python 3.15 CI lane and its diff selection."""
import sys
from pathlib import Path

import pytest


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
    assert f'uv run --locked --python 3.15 python -S -m scripts.ci_checks run-tests --junitxml build/test-results/pytest-3.15{suffix}.xml --lane ${{{{ matrix.lane }}}}\n' in test_job
    assert f'          name: junit-py3.15{suffix}\n          path: build/test-results/pytest-3.15{suffix}.xml\n' in test_job
    collector = text.split('\n  failure-identity:\n', 1)[1]
    assert ('"junit-py3.15/pytest-3.15.xml"{0}' in collector
            and "needs.changes.outputs.run_all != 'false' && ',\"junit-py3.15-heavy/pytest-3.15-heavy.xml\"' || ''" in collector)
    assert 'uv run --locked pytest ' not in test_job


@pytest.mark.parametrize(("run_all", "suites", "expected"), [
    ("false", '["ci"]', ["tests/test_ci_python_matrix.py", "tests/test_fleet.py"]),
    ("false", '["svg"]', [
        "tests/test_ci_python_matrix.py", "tests/test_fleet.py", "tests/test_svg_render.py", "tests/test_svg_figure.py",
    ]),
    ("true", '["ci"]', []),
    ("false", '["unrecognized"]', []),
    ("", "", []),
])
def test_junit_runs_only_the_selected_files_or_falls_back(run_all, suites, expected):
    from scripts import ci_checks
    assert ci_checks.select_pytest_targets(run_all, suites) == expected


def test_full_suite_lanes_partition_every_test_file():
    from scripts import ci_checks
    root = WORKFLOW.parents[2]
    heavy = ci_checks.select_pytest_targets("true", "[]", "heavy")
    assert heavy == list(ci_checks.HEAVY_TEST_FILES) and len(set(heavy)) == len(heavy) > 0
    assert all((root / path).is_file() and path.startswith("tests/test_") for path in heavy)
    # main ignores exactly the heavy files, so each test file runs in one lane and none is dropped.
    assert ci_checks.select_pytest_targets("true", "[]", "main") == [f"--ignore={path}" for path in heavy]
    assert ci_checks.select_pytest_targets("", "", "main") == [f"--ignore={path}" for path in heavy]
    assert ci_checks.select_pytest_targets("false", '["ci"]', "main") == ci_checks.select_pytest_targets("false", '["ci"]')
    for run_all, lane in (("false", "heavy"), ("true", "other")):
        with pytest.raises(ValueError):
            ci_checks.select_pytest_targets(run_all, "[]", lane)


def test_runtime_guard_accepts_actual_interpreter(capsys):
    from scripts import ci_checks
    ci_checks.check_runtime_python(f'{sys.version_info.major}.{sys.version_info.minor}')
    assert sys.executable in capsys.readouterr().out


def test_runtime_guard_rejects_mislabeled_interpreter():
    from scripts import ci_checks
    wrong_minor = sys.version_info.minor + 1
    try:
        ci_checks.check_runtime_python(f'{sys.version_info.major}.{wrong_minor}')
    except AssertionError:
        return
    raise AssertionError('expected AssertionError for mismatched UV_PYTHON')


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
    from scripts import ci_checks as checks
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
    from scripts import ci_checks
    from shared import load_vendored

    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    assert ci_checks._cli_args is cli
    assert ci_checks.Command is cli.Command
    assert ci_checks.run_command is cli.run_command

    root = WORKFLOW.parents[2]
    result = cli.run_command(
        cli.Command((sys.executable, "-S", "-m", "scripts.ci_checks", "--help")),
        cwd=root, timeout=15, max_output_bytes=65536,
    )
    assert result.returncode == 0, result.stderr
    assert "run-tests" in result.stdout
    assert "check-python" not in result.stdout
    for path in (root / ".github/workflows").glob("*.yml"):
        assert "scripts/ci_checks.py " not in path.read_text(encoding="utf-8"), path


def test_ci_python_version_check_and_pytest_share_interpreter(monkeypatch, tmp_path):
    from scripts import ci_checks
    from types import SimpleNamespace

    calls = []

    def observe(command, **kwargs):
        calls.append((command.argv, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(ci_checks, "ROOT", tmp_path)
    monkeypatch.setattr(ci_checks, "run_command", observe)
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    assert ci_checks.cmd_run_tests(
        run_all="true", selected_suites="[]", junitxml=Path("reports/test.xml"),
        uv_python=version,
    ) == 0
    assert calls == [(ci_checks.Command([
        sys.executable, "-m", "pytest", "-q", f"--junitxml={tmp_path / 'reports/test.xml'}",
    ]).argv, {"check": True, "capture": False, "cwd": tmp_path})]
    assert (tmp_path / "reports").is_dir()
    with pytest.raises(AssertionError):
        ci_checks.cmd_run_tests(
            run_all="true", selected_suites="[]", junitxml=Path("wrong/test.xml"),
            uv_python=f"{sys.version_info.major}.{sys.version_info.minor + 1}",
        )
    assert len(calls) == 1
    assert not (tmp_path / "wrong").exists()


def test_single_command_steps_use_native_providers_without_local_wrappers():
    from scripts import ci_checks
    text = WORKFLOW.read_text(encoding="utf-8")
    compile_step = text.split("Compile subproject entries", 1)[1].split("- name:", 1)[0]
    assert "python -S -m py_compile" in compile_step
    entries = ["talkcompress.py","RulePeerCodec/rule_peer_codec.py","SentenceCalibratedMosaic/sentence_calibrated_mosaic.py","ShorthandSessionEdge/shorthand_session_edge.py","DensityFacadeRoute/density_facade_route.py","MorphoGrammarMinimal/morpho_grammar_minimal.py","TokenCostHeuristic/token_cost_heuristic.py"]
    assert all(entry in compile_step and (WORKFLOW.parents[2] / entry).is_file() for entry in entries)
    browser = text.split("\n  browser:\n", 1)[1].split("\n  failure-identity:", 1)[0]
    assert "uv run --locked --only-group browser --python 3.15 python -m playwright install --with-deps --only-shell chromium" in browser
    assert "uv run --locked --only-group browser --python 3.15 python -m pytest -q" in browser
    assert "tests/test_svg_render.py tests/test_svg_figure.py" in browser
    assert "--junitxml=build/test-results/pytest-browser.xml" in browser
    for command in ("compile-entries", "browser-install", "browser-tests"):
        assert f"scripts.ci_checks {command}" not in text
    assert not any(hasattr(ci_checks, name) for name in ("cmd_compile_entries", "cmd_browser_install", "cmd_browser_tests"))


def test_model_jobs_call_existing_cli_and_native_cleanup_directly():
    from scripts import ci_checks

    root = WORKFLOW.parent
    air = (root / "ai-readability.yml").read_text(encoding="utf-8")
    svg = (root / "svg-l3-matrix.yml").read_text(encoding="utf-8")
    # Provider changes must exercise the real model lanes, not only Python unit tests.
    model_paths = ("scripts/ci_checks.py", "vendor/makimonolib/__init__.py",
                   "vendor/makimonolib/_cacherecycle.py", "vendor/makimonolib/model_prepare.py",
                   "vendor/makimonolib/model_runtime.py")
    for workflow, events in ((air, ("pull_request", "push")), (svg, ("pull_request",))):
        for event in events:
            block = workflow.split(f"\n  {event}:\n", 1)[1].split("    paths:\n", 1)[1]
            paths = []
            for line in block.splitlines():
                if not line.startswith("      - "):
                    break
                paths.append(line.removeprefix("      - "))
            assert set(model_paths) <= set(paths)
    for command in ("air-stop", "air-judge-nli", "svg-l3-stop"):
        assert f"scripts.ci_checks {command}" not in air + svg
        assert not hasattr(ci_checks, "cmd_" + command.replace("-", "_"))
    assert air.count("continue-on-error: true\n        env:") >= 2
    for model in ("MODEL", "JUDGE"):
        assert f'talklib.ai_readability stop --log "out/llama-server-${model}-$SHARD.log"' in air
    assert "uv sync --locked --only-group judge" in air
    assert "uv run --no-sync python -m talklib.ai_readability judge merged/readability.json" in air
    assert '--out "out/judge-$RESTORER-$JUDGE-$SHARD.json"' in air
    assert "if: always()\n        continue-on-error: true\n        run: python -S -m talklib.ai_readability stop --log out/llama-server.log" in svg
