"""Pinned real ONTO revisions, not synthetic mutations or copied fixtures.

The normal full CI checks out just the two source files. Missing tokenizers
are recorded explicitly, never replaced by character counts. Byte recovery is
mandatory. CI publishes the machine-readable matrix separately from JUnit.
"""
import hashlib
import json
import os
from pathlib import Path

import pytest

from scripts.snapshot_session import evaluate_matrix

REPO = "myon-bioinformatics/OnTautoLogy"
SOURCE = "examples/detail-propositions.json"
PINS = (
    ("before", "f597e0c41054b1e1c6bff0dd9d06e77651f30325",
     "2794f7430a7770339185117bcd1cd14e1d2cbc86"),
    ("after", "8748a49329b3fdde0ca398fa439d911c046e8f5f",
     "319938df540bffcb8f840b678c5d6541fea9cafa"),
)


def git_blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def test_real_onto_snapshot_history(record_property):
    root = os.getenv("TALKCOMPRESS_ONTO_HISTORY_ROOT")
    if not root:
        pytest.skip("set TALKCOMPRESS_ONTO_HISTORY_ROOT to the two pinned checkouts")
    root = Path(root)
    snapshots, sources = [], []
    for label, commit, blob in PINS:
        path = root / label / SOURCE
        raw = path.read_bytes()
        assert git_blob_sha(raw) == blob, f"wrong ONTO revision for {label}"
        snapshots.append(raw.decode("utf-8"))
        sources.append({"repository": REPO, "commit": commit, "path": SOURCE,
                        "git_blob_sha": blob, "sha256": hashlib.sha256(raw).hexdigest(),
                        "utf8_bytes": len(raw)})
    assert snapshots[0] != snapshots[1]
    # Assert the real observed new top-level subject without altering the input.
    before, after = map(json.loads, snapshots)
    assert set(after) - set(before) == {"ピカチュウが働きかける対象と手段"}
    matrix = evaluate_matrix(snapshots, lexicon=True)
    matrix["dataset"] = "onto-detail-propositions-actual-history"
    matrix["sources"] = sources
    summary = {}
    for name, report in matrix["tokenizers"].items():
        assert report["input_sha256"] == [x["sha256"] for x in sources]
        assert report["training_sha256"] == [sources[0]["sha256"]]
        assert report["lexicon_status"] == "measured"
        for row in report["results"]:
            for key in ("session_utf8", "framed_utf8", "session_tokens", "framed_tokens"):
                if row[key] is not None:
                    assert row[key]["exact_roundtrip"]
        for key, selected in report["selections"].items():
            if selected["status"] == "measured":
                assert selected["selected_total"] <= selected["original_total"]
        summary[name] = {
            "separate": report["selections"]["session_tokens"],
            "framed": report["selections"]["framed_tokens"],
            "missing": report["tokenizer_unavailable_reason"],
        }
    summary["utf8"] = matrix["tokenizers"]["o200k_base"]["selections"]["session_utf8"]
    summary["utf8_framed"] = matrix["tokenizers"]["o200k_base"]["selections"]["framed_utf8"]
    record_property("onto_snapshot_benchmark", json.dumps(summary, ensure_ascii=False))
    output = os.getenv("TALKCOMPRESS_ONTO_HISTORY_REPORT")
    if output:
        destination = Path(output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(matrix, ensure_ascii=False, indent=2, sort_keys=True,
                                          allow_nan=False) + "\n", encoding="utf-8")
