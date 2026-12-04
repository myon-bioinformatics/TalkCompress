"""Offline guards for the Python 3.15 CI lane and its diff selection."""
import os, shlex, subprocess, sys
from pathlib import Path
from textwrap import dedent

import pytest


WORKFLOW = Path(__file__).resolve().parents[1] / '.github/workflows/ci.yml'


def test_uv_python_is_bound_to_315_for_test_job():
    text = WORKFLOW.read_text()
    test_job = text.split('\n  test:\n', 1)[1].split('\n  browser:', 1)[0]
    assert '\n    env:\n' in test_job
    assert '\n      UV_PYTHON: "3.15"\n' in test_job
    assert '\n          python-version: "3.15"\n' in test_job
    assert '${{ matrix.' not in test_job and 'if: ${{ !cancelled() }}' in test_job
    assert 'uv sync' not in test_job
    assert '$GITHUB_PATH' not in test_job
    assert 'python -S scripts/ci_checks.py run-tests --junitxml build/test-results/pytest-3.15.xml' in test_job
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
    sys.path.insert(0, str(WORKFLOW.parents[2] / "scripts"))
    import ci_checks
    assert ci_checks.select_pytest_targets(run_all, suites) == expected


def test_runtime_guard_accepts_actual_interpreter(capsys):
    sys.path.insert(0, str(WORKFLOW.parents[2] / "scripts"))
    import ci_checks
    ci_checks.check_runtime_python(f'{sys.version_info.major}.{sys.version_info.minor}')
    assert sys.executable in capsys.readouterr().out


def test_runtime_guard_rejects_mislabeled_interpreter():
    sys.path.insert(0, str(WORKFLOW.parents[2] / "scripts"))
    import ci_checks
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



def test_onto_history_ci_pins_and_artifact_match_test_contract():
    from test_onto_snapshot_history import PINS, SOURCE

    text = WORKFLOW.read_text()
    job = text.split("\n  test:\n", 1)[1].split("\n  browser:", 1)[0]
    for label, commit, _ in PINS:
        assert f"ref: {commit}" in job
        assert f"path: build/onto-history/{label}" in job
    assert job.count(f"sparse-checkout: {SOURCE}") == 2
    assert "TALKCOMPRESS_ONTO_HISTORY_ROOT:" in job
    assert "name: onto-snapshot-history" in job
    assert "path: build/measurements/onto-snapshot-history.json" in job
    assert "workflow_dispatch:" not in text

def test_ci_uses_checked_cli_args_for_compilation_and_observed_svg_status(monkeypatch, tmp_path):
    from runpy import run_path
    from types import SimpleNamespace

    checks = run_path(str(WORKFLOW.parents[2] / "scripts/ci_checks.py"))
    calls = []
    def observe(command, **kwargs):
        calls.append((command.argv, kwargs))
        return SimpleNamespace(returncode=1)

    globals_ = checks["cmd_compile_entries"].__globals__
    monkeypatch.setitem(globals_, "run_command", observe)
    monkeypatch.setitem(globals_, "ROOT", tmp_path)
    assert checks["cmd_compile_entries"]() == 0
    assert calls[0][0][:3] == (sys.executable, "-m", "py_compile")
    assert calls[0][1]["check"] is True
    assert calls[0][1]["capture"] is False
    assert checks["cmd_svg_l3_measure"](model="fixture") == 0
    assert calls[-1][1]["check"] is False
    assert (tmp_path / "out/svg_l3_exit_status.txt").read_text() == "svg_l3_exit_status=1\n"
