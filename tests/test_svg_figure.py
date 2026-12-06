"""Frozen L3 input pairs; figure construction belongs to the rendering providers."""
import hashlib
import json
from pathlib import Path

import pytest

from shared.svg_dsl import analyze, canonicalize

from scripts.svg_l3_bench import FIGURES

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / FIGURES
# Exact Git blob identities from the pre-retirement tree, not newly generated
# expected output. The JSON specs and SVG inputs are both research evidence.
FROZEN = {
    "chart_auto.json": "f4935825a8f8c7eca243a27b535d0f783068981e",
    "chart_auto.svg": "24e8e02e3021475c4fda1440896d5d6eca9efda0",
    "chart_line.json": "5ea8dbcfe2bb4fab0f294bd5e36c0824191965f9",
    "chart_line.svg": "256c1a0aac6b101fbc70ebe3cc0e5086e3c34590",
    "chart_two.json": "f10141badcaa6f922e973629e0e3fdfc62dea00b",
    "chart_two.svg": "4fdf297e3679c4f40d462eebd5d63c699d604199",
    "flow_basic.json": "1de3a01ee1bd1eec18de20b01d0f5a71a1594fe5",
    "flow_basic.svg": "e4e37de2e24316f396a074b701eac1c6a9eb632c",
    "flow_center.json": "e2ac25e607be28283d07419458ab6bfbe73d323d",
    "flow_center.svg": "94a9ea0aa116d337052f8146beb37e2e7ff9b988",
    "polyline_only.json": "cc7c63f79de5da8bf35f7560306f24a866892720",
    "polyline_only.svg": "9664a180b49fa9837fb969d975aa1e6a1179186c",
}
SVG_NAMES = sorted(name for name in FROZEN if name.endswith(".svg"))


def git_blob_id(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data,
                        usedforsecurity=False).hexdigest()


def test_frozen_svg_pairs_are_byte_identical():
    assert {p.name for p in FIXTURES.iterdir() if p.is_file()} == set(FROZEN)
    for name, expected in FROZEN.items():
        data = (FIXTURES / name).read_bytes()
        assert git_blob_id(data) == expected, name
        if name.endswith(".json"):
            assert isinstance(json.loads(data)["items"], list)
            assert Path(name).with_suffix(".svg").name in FROZEN


@pytest.mark.parametrize("name", SVG_NAMES)
def test_fixture_figure_is_valid_dsl_and_idempotent(name):
    svg = (FIXTURES / name).read_text(encoding="utf-8")
    result = analyze(svg)
    assert result.ok, result.errors
    assert canonicalize(result.canonical) == result.canonical


def test_l2_renders_fixture_figure_when_chromium_present(renderer):
    from shared.svg_render import l2_check
    report = l2_check((FIXTURES / SVG_NAMES[0]).read_text(encoding="utf-8"), renderer)
    assert report["ok"]


def test_retired_examples_inputs_remain_byte_identical():
    assert not (ROOT / "examples").exists()
    frozen = {
        "tests/fixtures/g1_bullets/s1_en_notes.txt": "72df5eab711701df672c593470aa20e38e8ee8ef",
        "tests/fixtures/g1_bullets/s2_readme_intro.txt": "0220499a351acd89ef49f3b76f0e692a37042db6",
        "tests/fixtures/g1_bullets/s3_layer_e_principle.txt": "b02e9225862f39fb82a9bb84d295f62a46ac39a3",
        "tests/fixtures/g1_bullets/s4_issue40_ja_goal.txt": "30dbc3bc4c655b185214de2ba2f7c6c334e4f178",
        "tests/fixtures/g1_bullets/s5_todo_rule_peer_codec.txt": "a7dd1c57ba9f8bc16590db37c064a9a392f2283e",
        "tests/fixtures/g1_bullets/s6_en_chat.txt": "b5a3e36761ab9fbf7e4abafd95f073686a59bddd",
        "tests/fixtures/sample_chat.jsonl": "704a6b60c7adcccc15a191837f10848a5b853da8",
        "tests/fixtures/session-cost.json": "0d9a0fe4e02d3dc030eabf8c088ca49bc0dbea1c",
        "tests/fixtures/window_chat.jsonl": "cde3129953907fbf58e1d3498e20027e2ddc1800",
    }
    for name, expected in frozen.items():
        assert git_blob_id((ROOT / name).read_bytes()) == expected, name
