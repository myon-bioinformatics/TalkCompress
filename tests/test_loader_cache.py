"""Canonical imports use Python's normal module cache, not global aliases."""
import sys
from pathlib import Path

import pytest

from DensityFacadeRoute import density_facade_route as density
from MorphoGrammarMinimal import morpho_grammar_minimal as morpho
from RulePeerCodec import rulebook
from shared import ledger, load_vendored

run_cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py").run_cli
from talklib import paragraph_roundtrip


@pytest.mark.parametrize("script", (
    "shared/lex_policy.py", "shared/qa_fidelity.py", "shared/svg_l3.py", "shared/svg_render.py",
    "talklib/corpus.py", "talklib/ai_readability.py",
))
def test_direct_clis_resolve_package_dependencies_from_other_cwd(script, tmp_path):
    root = Path(__file__).resolve().parents[1]
    result = run_cli(root / script, "--help", python_options=("-S",), cwd=tmp_path, timeout=15)
    assert result.returncode == 0, result.stderr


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
from scripts import build_corpus
from talklib import ai_readability, corpus, route_benchmark
from shared import ledger, llama_cmd, qa_fidelity, svg_dsl, svg_l3, svg_render
assert ledger._morpho() is morpho
assert build_corpus.cm is corpus
assert sys.modules['talklib.corpus'] is corpus
assert not (corpus.ROOT / 'scripts/corpus_manifest.py').exists()
assert not (corpus.ROOT / 'scripts/corpus_fetch.py').exists()
assert llama_cmd.final_answer is qa_fidelity.final_answer
assert svg_l3.Probe is qa_fidelity.Probe
assert svg_l3.canonicalize is svg_render.canonicalize is svg_dsl.canonicalize
assert density.main(["--layer", "E", "--text", "a cat"]) == 0
assert all(name not in sys.modules for name in (
    "morpho_grammar_minimal", "sentence_calibrated_mosaic", "token_cost_heuristic",
    "rule_peer_codec_rulebook", "rule_peer_codec", "density_facade_route",
    "corpus_manifest", "corpus_fetch", "llama_cmd", "qa_fidelity", "keep_check", "svg_dsl"))
assert all(str(corpus.ROOT / directory) not in sys.path for directory in (
    "scripts", "shared", "TokenCostHeuristic", "RulePeerCodec", "SentenceCalibratedMosaic",
    "ShorthandSessionEdge", "DensityFacadeRoute", "MorphoGrammarMinimal"))
"""
    result = run_cli("-c", code, python_options=("-S",), cwd=root)
    assert result.returncode == 0, result.stderr


def test_paragraph_callers_use_same_module():
    from talklib import ai_readability, route_benchmark
    assert ai_readability.pr is paragraph_roundtrip
    assert not (Path(__file__).resolve().parents[1] / "scripts" / "paragraph_roundtrip.py").exists()
    assert not (Path(__file__).resolve().parents[1] / "scripts" / "paragraph_replay.py").exists()
    assert ai_readability.route_benchmark is route_benchmark
    assert not (Path(__file__).resolve().parents[1] / "scripts" / "route_benchmark.py").exists()
    assert not (Path(__file__).resolve().parents[1] / "scripts" / "ai_readability.py").exists()

def test_roundtrip_callers_share_canonical_modules_in_fresh_process():
    root = Path(__file__).resolve().parents[1]
    code = """
import sys
from scripts import (
    roundtrip, mapping_graph, pt_roundtrip,
    reaudit_a_3bot_roundtrip, reaudit_b_4bot_roundtrip,
    remaining_roundtrip_20261110, rescore_accepted_sources, live_roundtrip,
)
from talklib import paragraph_roundtrip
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
    result = run_cli("-c", code, python_options=("-S",), cwd=root)
    assert result.returncode == 0, result.stderr
