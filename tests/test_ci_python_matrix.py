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
    assert 'uv run --locked python -m pytest -q' in test_job
    assert 'uv run --locked pytest ' not in test_job
    assert 'build/test-results/pytest-3.15.xml' in test_job


@pytest.mark.parametrize(("run_all", "suites", "expected"), [
    ("false", '["ci"]', ["tests/test_ci_python_matrix.py", "tests/test_fleet.py"]),
    ("false", '["svg"]', [
        "tests/test_ci_python_matrix.py", "tests/test_fleet.py", "tests/test_svg_render.py", "tests/test_svg_figure.py",
    ]),
    ("true", '["ci"]', []),
    ("false", '["unrecognized"]', []),
    ("", "", []),
])
def test_junit_runs_only_the_selected_files_or_falls_back(tmp_path, run_all, suites, expected):
    job = WORKFLOW.read_text().split('\n  test:\n', 1)[1].split('\n  browser:', 1)[0]
    command = job.split("      - name: Test with JUnit\n", 1)[1].split("        run: |\n", 1)[1]
    command = dedent(command.split("      - name: Preserve raw JUnit", 1)[0])

    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\ncase "$4" in -m) printf "%s\\n" "$@";; esac\n')
    uv.chmod(0o755)
    result = subprocess.run(
        ["bash", "-e", "-u", "-c", command],
        cwd=tmp_path,
        env={**os.environ, "PATH": f'{tmp_path}{os.pathsep}{os.environ["PATH"]}', "RUN_ALL": run_all, "SELECTED_SUITES": suites},
        capture_output=True, text=True, timeout=10, check=True,
    )
    assert result.stdout.splitlines() == [
        "run", "--locked", "python", "-m", "pytest", "-q", *expected, "--junitxml=build/test-results/pytest-3.15.xml",
    ]


def _runtime_assertion():
    lines = WORKFLOW.read_text().splitlines()
    command = next(line.strip() for line in lines if line.strip().startswith('uv run --locked python -c '))
    argv = shlex.split(command)
    assert argv[:5] == ['uv', 'run', '--locked', 'python', '-c']
    assert len(argv) == 6
    return argv[-1]


def test_runtime_guard_accepts_actual_interpreter():
    result = subprocess.run([sys.executable, '-c', _runtime_assertion()],
                            env={**os.environ, 'UV_PYTHON': f'{sys.version_info.major}.{sys.version_info.minor}'},
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert sys.executable in result.stdout


def test_runtime_guard_rejects_mislabeled_interpreter():
    wrong_minor = sys.version_info.minor + 1
    result = subprocess.run([sys.executable, '-c', _runtime_assertion()],
                            env={**os.environ, 'UV_PYTHON': f'{sys.version_info.major}.{wrong_minor}'},
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert 'AssertionError' in result.stderr


def test_shared_failure_handoff_includes_change_detection():
    collector = WORKFLOW.read_text().split("\n  failure-identity:\n", 1)[1]
    assert "needs: [changes, test, browser, python-result-parity]" in collector
    assert "if: ${{ !cancelled() }}" in collector
    assert "producer-failed: ${{ contains(needs.*.result, 'failure') }}" in collector
    assert "contents: read" in collector and "actions: read" in collector
    assert ": write" not in collector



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
