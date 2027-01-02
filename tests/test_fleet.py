"""🚢 Fleet contracts through the parent's shared checks (vendor/fleet_check.py): its locked bytes, and scripts."""
import unittest
from pathlib import Path

from shared import load_vendored

ROOT = Path(__file__).resolve().parents[1]
fleet = load_vendored("talkcompress_fleet_check", "vendor/fleet_check.py")


class VendorLock(unittest.TestCase):
    def test_vendor_loading_delegates_to_locked_cli_args(self):
        from unittest.mock import patch

        provider = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
        with patch.object(provider, "load_vendored", wraps=provider.load_vendored) as delegate:
            self.assertIs(load_vendored("talkcompress_fleet_check", "vendor/fleet_check.py"), fleet)
            delegate.assert_called_with("talkcompress_fleet_check", ROOT / "vendor/fleet_check.py")  # after the cli_args bootstrap itself

    def test_fleet_check_matches_locked_source(self):
        fleet.check_lock(ROOT, sources={
            "vendor/fleet_check.py": (fleet.PARENT, "tools/fleet_check.py"),
            "vendor/xprobe.py": ("myon-bioinformatics/xprobe", "xprobe.py"),
            "vendor/xprobe-LICENSE": ("myon-bioinformatics/xprobe", "LICENSE"),
            "formal/lean-toolchain": (fleet.PARENT, "tests/fixtures/lean/lean-toolchain"),
            "AGENTS.md": (fleet.PARENT, "templates/agents/TalkCompress.md"),  # 📜 written for this repository in the parent
        })


# 🧰 Scripts: 📝 each one describes itself and ⌨️ one that reads sys.argv declares its arguments (argparse /
# cli_args). Read with ast, never run; the portfolio's script catalog reads the same facts.

class ScriptsDescribeThemselves(unittest.TestCase):
    def test_every_script_has_a_description_and_declared_arguments(self):
        fleet.check_scripts(ROOT)

    def test_pull_request_ci_stays_quick(self):
        # ⏱ push limited to branches, superseded PR runs cancelled, every job timed (fleet_check.check_ci)
        fleet.check_ci(fleet.repo_root(__file__))

    def test_onto_graph_imports_only_the_standard_library(self):
        fleet.check_imports(fleet.repo_root(__file__), "vendor/onto.py")

    def test_no_top_level_vendor_package_imports(self):
        # 📦 vendored modules load by path under a repo-unique name (cli_args README: Loading a vendored copy)
        self.assertEqual(fleet.check_no_vendor_package_imports(ROOT), [])


def test_historical_qa_fidelity_replay_receipt_is_frozen():
    """Historic offline rescoring is not fresh model or functional evidence."""
    import hashlib

    assert not (ROOT / "docs/qa-fidelity-validation.md").exists()
    assert not (ROOT / "docs/qa-fidelity-replay.json").exists()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    marker = "#### QA fidelity replay receipt\n"
    assert readme.count(marker) == 1
    _, _, rest = readme.partition(marker)
    _, opening, rest = rest.partition("\n~~~toon\n")
    evidence, closing, _ = rest.partition("\n~~~\n")
    assert opening and closing
    assert hashlib.sha256(evidence.encode("utf-8")).hexdigest() == (
        "85a0d433470ddac40a40a2fd1521f52d79268d2ca87a646df1d1f85a239bed93"
    )


def test_historical_g4_live_receipt_is_frozen():
    """Keep the historical model, policy and all per-trial results together."""
    import hashlib

    assert not (ROOT / "docs/measurements/g4-live-20261122.json").exists()
    report = (ROOT / "docs/measurements/g4-live.md").read_text(encoding="utf-8")
    marker = "## Historical per-trial receipt\n"
    assert report.count(marker) == 1
    assert "[per-trial report](#historical-per-trial-receipt)" in report
    _, _, rest = report.partition(marker)
    _, opening, rest = rest.partition("\n~~~toon\n")
    evidence, closing, _ = rest.partition("\n~~~\n")
    assert opening and closing
    assert hashlib.sha256(evidence.encode("utf-8")).hexdigest() == (
        "9184a839c73240c8708b192bbb7603a3ac5c550f6ad58bc43a789e51c11fd88d"
    )



def test_historical_notation_statistics_exact_typed_receipts():
    """Preserve both original full measurement records, not new measurements."""
    import copy
    import hashlib
    import json
    import unittest

    from shared import json_structure

    codec = json_structure()
    directory = ROOT / "docs/o200k-lookup/notations"
    text = (directory / "self-notation-statistics.toon").read_text(encoding="utf-8")
    reports = codec.parse_toon(text)
    expected = {
        "extra_notations": ("self-extra-notations-statistics.json",
            "b05d7a504cc0eb1e8605a99ef35d696935e2a12144f59d00dedd00229d683980"),
        "kaomoji": ("self-kaomoji-statistics.json",
            "5bce4f68b48bd965ae3a981495be2e2155e193c8df2185750f6a96ef9c5a22a2"),
    }
    assert list(reports) == list(expected)
    assert codec.dump_toon(reports) == text
    for name, (old_name, digest) in expected.items():
        assert not (directory / old_name).exists()
        projection = reports[name]
        restored = codec.restore_typed_json(projection)
        original = json.dumps(restored, ensure_ascii=False, indent=2)
        assert hashlib.sha256(original.encode("utf-8")).hexdigest() == digest
        assert codec.verify_projected_json(projection, original)
        assert projection["number_tokens"]
        wrong = copy.deepcopy(projection)
        wrong["number_tokens"].append(wrong["number_tokens"][0])
        with unittest.TestCase().assertRaises(ValueError):
            codec.restore_typed_json(wrong)

def test_unicode_range_cost_emitter_uses_existing_audit_entrypoint():
    import contextlib
    import hashlib
    import io
    import sys
    import types
    from unittest.mock import patch
    from scripts import audit_unicode_estimate as module

    assert not (ROOT / "scripts/gen_unicode_range_costs.py").exists()
    # The former emitter's exact stdout for a deterministic synthetic encoder:
    # all three ranges, cost clamp, 80-cell lines and final newline.
    calls = []
    def encoding(name):
        assert name == "o200k_base"
        return types.SimpleNamespace(encode=lambda c: calls.append(ord(c)) or list(range(ord(c) % 12)))
    fake = types.SimpleNamespace(get_encoding=encoding)
    with patch.dict(sys.modules, {"tiktoken": fake}), contextlib.redirect_stdout(io.StringIO()) as out:
        assert module.main(["--range-costs"]) is None
    assert hashlib.sha256(out.getvalue().encode()).hexdigest() == "5ebf96cd339114842f5d20efc17f681ea710f9a412f89927893c1e4521762434"
    assert calls == [*range(0xff01, 0xff5f), *range(0xff61, 0xffa0), *range(0x1d400, 0x1d800)]
    # The original audit command passes the same paths and prints the same metrics.
    with patch.object(module, "audit", return_value={"metrics": {"n": 1}}) as run, contextlib.redirect_stdout(io.StringIO()) as out:
        assert module.main(["--baseline", "before", "--output", "measure.json"]) is None
        run.assert_called_once_with(Path("before"), Path("measure.json"))
    assert out.getvalue() == '{\n  "n": 1\n}\n'
    for args in ([], ["--baseline", "before"], ["--output", "measure.json"],
                 ["--range-costs", "--baseline", "before"]):
        with unittest.TestCase().assertRaises(SystemExit) as error, contextlib.redirect_stderr(io.StringIO()):
            module.main(args)
        assert error.exception.code == 2
