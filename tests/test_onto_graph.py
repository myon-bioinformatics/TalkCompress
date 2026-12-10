"""Pinned ONTO typed-graph contract for TalkCompress mapping data."""

from __future__ import annotations

import pytest

from shared import load_vendored

_graph = load_vendored("talkcompress_onto", "vendor/onto.py")
CycleError, Graph, GraphError, aggregate, dependency_order = (
    _graph.CycleError, _graph.Graph, _graph.GraphError,
    _graph.aggregate, _graph.dependency_order,
)


def _g() -> Graph:
    g = Graph()
    for n, t in (("a", "Form"), ("b", "Form"), ("c", "Candidate"), ("en", "EnglishSource")):
        g.add(n, t)
    g.link("c", "proposesForm", "a")
    g.link("c", "forSource", "en")
    g.link("a", "follows", "b")
    g.link("a", "follows", "b")  # duplicate triple is ignored
    return g


def test_typed_nodes_and_collision():
    g = _g()
    assert [n["id"] for n in g.of_type("Form")] == ["a", "b"]
    g.add("a", "Form", status="pass")
    g.add("a", "Form", status="fail")  # never overwritten
    assert g.nodes["a"]["status"] == "pass"
    with pytest.raises(GraphError):
        g.add("a", "Candidate")


def test_adjacency_both_directions_and_order():
    g = _g()
    assert len(g.edges) == 3
    assert g.out("c") == ["a", "en"] and g.out("c", "forSource") == ["en"]
    assert g.inc("a") == ["c"] and g.in_edges("b") == [("follows", "a")]


def test_reverse_index():
    assert _g().reverse_index("forSource") == {"en": ["c"]}


def test_filtered_traversal():
    g = _g()
    assert g.traverse("c", ["proposesForm", "follows"]) == ["a", "b"]
    assert g.traverse("c", ["forSource"]) == ["en"]
    assert g.traverse("b", ["follows", "proposesForm"], direction="in") == ["a", "c"]
    assert g.traverse("c", None, max_depth=1) == ["a", "en"]
    with pytest.raises(ValueError):
        g.traverse("c", direction="up")


def test_dangling_edge_detected():
    g = _g()
    g.link("c", "rejectedBy", "missing")
    with pytest.raises(GraphError, match="dangling"):
        g.validate()


def test_aggregate():
    rows = [{"lang": "pt", "status": "pass"}, {"lang": "de", "status": "untested"}, {"lang": "pt", "status": "pass"}]
    res = aggregate(rows, "lang", "status")
    assert list(res) == ["de", "pt"] and res["pt"]["pass"] == 2


def test_dependency_order_and_cycle():
    order = dependency_order({"follow": {"base"}, "derived": {"follow"}})
    assert order.index("base") < order.index("follow") < order.index("derived")
    with pytest.raises(CycleError):
        dependency_order({"x": {"y"}, "y": {"x"}})


def test_pinned_onto_graph_runs_alone_on_the_standard_library(tmp_path):
    """shared/kgraph.py is used as one file: copied alone, it imports under ``python -I -S``."""
    import subprocess, sys
    from pathlib import Path

    (tmp_path / "onto.py").write_bytes((Path(__file__).resolve().parents[1] / "vendor/onto.py").read_bytes())
    code = (
        "import sys; sys.path.insert(0, '.')\n"
        "import onto as k\n"
        "assert 'ontolib' not in sys.modules\n"
        "g = k.Graph(); g.add('a','Form'); g.add('b','Form'); g.link('a','follows','b')\n"
        "assert g.traverse('a', ['follows']) == ['b']\n"
        "assert k.dependency_order({'f': {'b'}}) == ['b', 'f']\n"
        "assert k.aggregate([{'l': 'pt', 's': 'pass'}], 'l', 's')['pt']['pass'] == 1\n"
        "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-I", "-S", "-c", code], cwd=tmp_path, capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.strip() == "ok", out.stderr

def test_onto_is_the_owner_of_typed_graph():
    from pathlib import Path
    import hashlib
    import json

    root = Path(__file__).resolve().parents[1]
    assert not (root / "shared/kgraph.py").exists()
    assert not (root / "vendor/onto_typed_graph.py").exists()
    assert not (root / "vendor/onto_graph.py").exists()
    lock = json.loads((root / "vendor.lock.json").read_text(encoding="utf-8"))
    rows = [row for row in lock["files"]
            if row["destination"] == "vendor/onto.py"]
    assert len(rows) == 1
    row = rows[0]
    assert row["repository"] == "myon-bioinformatics/ONTO"
    assert row["ref"] == "main"  # 🔁 own sources follow main
    assert row["source"] == "onto.py"
    raw = (root / row["destination"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == row["sha256"]
