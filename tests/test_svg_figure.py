"""Frozen L3 input pairs; figure construction belongs to the rendering providers."""
import hashlib
import json
from pathlib import Path

import pytest

from shared.svg_dsl import analyze, canonicalize

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/figures"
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


def test_frozen_example_pairs_are_byte_identical():
    assert {p.name for p in EXAMPLES.iterdir() if p.is_file()} == set(FROZEN)
    for name, expected in FROZEN.items():
        data = (EXAMPLES / name).read_bytes()
        assert git_blob_id(data) == expected, name
        if name.endswith(".json"):
            assert isinstance(json.loads(data)["items"], list)
            assert Path(name).with_suffix(".svg").name in FROZEN


@pytest.mark.parametrize("name", SVG_NAMES)
def test_example_figure_is_valid_dsl_and_idempotent(name):
    svg = (EXAMPLES / name).read_text(encoding="utf-8")
    result = analyze(svg)
    assert result.ok, result.errors
    assert canonicalize(result.canonical) == result.canonical


def test_l2_renders_example_figure_when_chromium_present(renderer):
    from shared.svg_render import l2_check
    report = l2_check((EXAMPLES / SVG_NAMES[0]).read_text(encoding="utf-8"), renderer)
    assert report["ok"]
