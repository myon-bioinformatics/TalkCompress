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

    def test_onto_typed_graph_imports_only_the_standard_library(self):
        fleet.check_imports(fleet.repo_root(__file__), "vendor/onto_typed_graph.py")

    def test_no_top_level_vendor_package_imports(self):
        # 📦 vendored modules load by path under a repo-unique name (cli_args README: Loading a vendored copy)
        self.assertEqual(fleet.check_no_vendor_package_imports(ROOT), [])
