"""Verify the pinned ONTO provider and retirement of its obsolete paths."""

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
