"""The two latest real revisions of an OnTautoLogy JSON file on main, not synthetic mutations.

The normal full CI checks out OnTautoLogy main with history. The source is read
only from commits that add or modify it, so a later TOON switch (which deletes
the JSON path) leaves the measured JSON revisions unchanged; TOON text is not
JSON and cannot feed the JSON lexicon. Missing tokenizers
are recorded explicitly, never replaced by character counts. Byte recovery is
mandatory. CI publishes the machine-readable matrix separately from JUnit.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess

import pytest

from talklib.snapshot_session import evaluate_matrix

REPO = "myon-bioinformatics/OnTautoLogy"
SOURCE = "examples/detail-propositions.json"


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          check=True).stdout


def git_blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def revisions(root):
    """(label, commit) of the file's previous and latest revision on the checkout."""
    commits = git(root, "log", "-2", "--format=%H", "--diff-filter=AM", "--", SOURCE).decode().split()
    assert len(commits) == 2, "OnTautoLogy main history with two revisions of the source required"
    return (("before", commits[1]), ("after", commits[0]))


def test_real_onto_snapshot_history(record_property):
    root = os.getenv("TALKCOMPRESS_ONTO_HISTORY_ROOT")
    if not root:
        pytest.skip("set TALKCOMPRESS_ONTO_HISTORY_ROOT to an OnTautoLogy checkout with history")
    root = Path(root)
    snapshots, sources = [], []
    for label, commit in revisions(root):
        raw = git(root, "show", f"{commit}:{SOURCE}")
        blob = git(root, "rev-parse", f"{commit}:{SOURCE}").decode().strip()
        assert git_blob_sha(raw) == blob, f"wrong OnTautoLogy bytes for {label}"
        snapshots.append(raw.decode("utf-8"))
        sources.append({"repository": REPO, "commit": commit, "path": SOURCE,
                        "git_blob_sha": blob, "sha256": hashlib.sha256(raw).hexdigest(),
                        "utf8_bytes": len(raw)})
    assert snapshots[0] != snapshots[1]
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
