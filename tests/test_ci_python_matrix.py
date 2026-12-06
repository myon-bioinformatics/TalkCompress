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
    assert '${{ matrix.' not in test_job and 'if: ${{ !cancelled() }}' in test_job
    assert 'uv sync' not in test_job
    assert '$GITHUB_PATH' not in test_job
    assert 'python -S -m scripts.ci_checks run-tests --junitxml build/test-results/pytest-3.15.xml' in test_job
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
    from scripts import ci_checks as checks
    from types import SimpleNamespace
    calls = []
    def observe(command, **kwargs):
        calls.append((command.argv, kwargs))
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(checks, "run_command", observe)
    monkeypatch.setattr(checks, "ROOT", tmp_path)
    assert checks.cmd_compile_entries() == 0
    assert calls[0][0][:3] == (sys.executable, "-m", "py_compile")
    assert calls[0][1]["check"] is True
    assert calls[0][1]["capture"] is False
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
    for path in (root / ".github/workflows").glob("*.yml"):
        assert "scripts/ci_checks.py " not in path.read_text(encoding="utf-8"), path


def test_ci_python_version_check_uses_module_entry(monkeypatch, tmp_path):
    from scripts import ci_checks
    from types import SimpleNamespace

    calls = []

    def observe(command, **kwargs):
        calls.append((command.argv, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(ci_checks, "ROOT", tmp_path)
    monkeypatch.setattr(ci_checks, "run_command", observe)
    # The first command is the nested runtime-version guard, not a second
    # independent loader or a path derived from the CI script's location.
    assert ci_checks.cmd_run_tests(
        run_all="true", selected_suites="[]", junitxml=tmp_path / "test.xml",
        uv_python="3.15",
    ) == 0
    assert calls[0][0][:7] == (
        "uv", "run", "--locked", "python", "-m", "scripts.ci_checks", "check-python",
    )

