"""Canonical imports use Python's normal module cache, not global aliases."""
import subprocess
import sys
from pathlib import Path

from DensityFacadeRoute import density_facade_route as density
from MorphoGrammarMinimal import morpho_grammar_minimal as morpho
from RulePeerCodec import rulebook
from shared import ledger
from scripts import paragraph_roundtrip


def test_runtime_and_measurements_share_the_canonical_modules():
    assert ledger._morpho() is morpho
    assert paragraph_roundtrip.density() is density
    assert sys.modules["RulePeerCodec.rulebook"] is rulebook


def test_clean_process_has_no_short_name_aliases():
    root = Path(__file__).resolve().parents[1]
    code = """
import sys
from DensityFacadeRoute import density_facade_route as density
from MorphoGrammarMinimal import morpho_grammar_minimal as morpho
from SentenceCalibratedMosaic import sentence_calibrated_mosaic
from RulePeerCodec import rulebook, rule_peer_codec
from shared import ledger
assert ledger._morpho() is morpho
assert density.main(["--layer", "E", "--text", "a cat"]) == 0
assert all(name not in sys.modules for name in (
    "morpho_grammar_minimal", "sentence_calibrated_mosaic", "token_cost_heuristic",
    "rule_peer_codec_rulebook", "rule_peer_codec", "density_facade_route"))
"""
    subprocess.run([sys.executable, "-S", "-c", code], cwd=root, check=True)


def test_paragraph_callers_use_same_module():
    from scripts import ai_readability, paragraph_replay
    assert ai_readability.pr is paragraph_replay.pr is paragraph_roundtrip

def test_roundtrip_callers_share_canonical_modules_in_fresh_process():
    root = Path(__file__).resolve().parents[1]
    code = """
import sys
from scripts import (
    roundtrip, paragraph_roundtrip, mapping_graph, pt_roundtrip,
    reaudit_a_3bot_roundtrip, reaudit_b_4bot_roundtrip,
    remaining_roundtrip_20261110, rescore_accepted_sources, live_roundtrip,
)
for caller in (
    mapping_graph, pt_roundtrip, reaudit_a_3bot_roundtrip,
    reaudit_b_4bot_roundtrip, remaining_roundtrip_20261110,
    rescore_accepted_sources,
):
    assert caller.rt is roundtrip
assert live_roundtrip.roundtrip is roundtrip
assert paragraph_roundtrip.norm is roundtrip.norm
assert 'roundtrip' not in sys.modules
assert sys.modules['scripts.roundtrip'] is roundtrip
"""
    subprocess.run([sys.executable, "-S", "-c", code], cwd=root, check=True)
