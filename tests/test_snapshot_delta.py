import hashlib
import json

import pytest

from RulePeerCodec.snapshot_delta import apply_update, make_update, update_candidates, MAX_SNAPSHOT_BYTES
from RulePeerCodec.json_lexicon import session_candidates
from scripts.snapshot_session import evaluate


def test_updates_preserve_exact_bytes_and_detect_wrong_base():
    base = ('{"id":"東京","value":1,"note":"🧬"}\r\n' * 70)
    target = base.replace('"value":1', '"value":2', 1) + "追記\n"
    wire = make_update(base, target)
    assert json.loads(wire)["kind"] == "delta"
    assert apply_update(base, wire).encode() == target.encode()
    assert json.loads(wire)["base_sha256"] == hashlib.sha256(base.encode()).hexdigest()
    for wrong in (None, base + "x", target):
        with pytest.raises(ValueError, match="base hash"):
            apply_update(wrong, wire)
    full = make_update(None, target)
    assert apply_update("unrelated", full) == target


def test_line_candidates_for_separated_changes_and_full_tie():
    base = "\n".join(f"行{i}: " + "a" * 40 for i in range(200))
    target = base.replace("行10:", "修正10:").replace("行190:", "修正190:")
    candidates = dict(update_candidates(base, target))
    assert "lines" in candidates
    assert len(candidates["lines"].encode()) < len(candidates["splice"].encode())
    for wire in candidates.values():
        assert apply_update(base, wire) == target
    assert json.loads(make_update(base, target, count=lambda _: 1))["kind"] == "full"
    assert json.loads(make_update(base, "x"))["kind"] == "full"


@pytest.mark.parametrize("mutation", ["base", "target", "bounds", "bool", "overlap", "fields"])
def test_invalid_updates_fail_closed(mutation):
    base, target = "日本語" * 500, "日本語" * 500 + "x"
    packet = json.loads(dict(update_candidates(base, target))["splice"])
    if mutation == "base":
        packet["base_sha256"] = "0" * 64
    elif mutation == "target":
        packet["sha256"] = "0" * 64
    elif mutation == "bounds":
        packet["edits"] = [[0, len(base) + 1, "x"]]
    elif mutation == "bool":
        packet["edits"] = [[True, 2, "x"]]
    elif mutation == "overlap":
        packet["edits"] = [[0, 2, "x"], [1, 3, "y"]]
    else:
        packet["untrusted"] = "x"
    with pytest.raises(ValueError):
        apply_update(base, json.dumps(packet, ensure_ascii=False))


def test_expansion_limit_duplicate_key_and_counter():
    with pytest.raises(ValueError, match="byte limit"):
        make_update(None, "a" * (MAX_SNAPSHOT_BYTES + 1))
    packet = dict(update_candidates("x", "y"))["splice"]
    bad = json.loads(packet)
    bad["edits"] = [[0, 0, "a" * MAX_SNAPSHOT_BYTES]]
    with pytest.raises(ValueError, match="byte limit"):
        apply_update("x", json.dumps(bad))
    with pytest.raises(ValueError, match="duplicate"):
        apply_update(None, '{"v":1,"v":1}')
    with pytest.raises(ValueError, match="nonnegative"):
        make_update(None, "x", count=lambda _: True)


def test_heterogeneous_session_charges_first_full_and_selects_raw_for_ties():
    base = json.dumps({"nodes": [{"id": f"node-{i}", "label": "日本語"} for i in range(50)]},
                      ensure_ascii=False, indent=2)
    snapshots = [base, base.replace("node-10", "node-new"), base + "\r\n"]
    result = evaluate(snapshots, tokenizer=len, tokenizer_name="test-double", lexicon=True)
    delta = result["results"][0]
    assert delta["session_utf8"]["packet_kinds"] == ["full", "delta", "delta"]
    assert delta["session_utf8"]["exact_roundtrip"]
    assert delta["framed_tokens"]["exact_roundtrip"]
    assert result["training_sha256"] == [result["input_sha256"][0]]
    assert result["training_policy"] == "first_snapshot"
    assert any(row["method"].startswith("json.lexicon-") for row in result["results"])
    for selected in result["selections"].values():
        assert selected["selected_total"] <= selected["original_total"]
    tiny = evaluate(["a", "b"], tokenizer=None)
    assert tiny["selections"]["session_utf8"]["method"] == "raw"
    assert tiny["selections"]["framed_tokens"]["status"] == "unavailable"


def test_explicit_dictionary_training_and_no_future_leakage():
    training = [b'{"shared_key":"common_value"}', b'{"shared_key":"common_value"}']
    choices = list(session_candidates(training, max_bytes=8192))
    assert choices and all('"future_term"' not in entries for _, entries in choices)
    result = evaluate(['{"x":1}', '{"future_term":"future_term"}'],
                      lexicon=True, training=[x.decode() for x in training])
    assert result["training_policy"] == "explicit"
    assert result["lexicon_status"] == "measured"
    assert result["training_sha256"] != result["input_sha256"]
    assert evaluate(['{"x":1}', '{"future_term":"future_term"}'],
                    lexicon=True)["lexicon_status"].startswith("not_applicable")


def test_large_delta_remains_available_without_lexicon():
    a = '{"value":"' + "東京" * 2000 + '"}'
    b = a.replace("東京", "大阪", 1)
    report = evaluate([a, b], lexicon=True)
    assert report["lexicon_status"].startswith("not_applicable")
    assert report["results"][0]["session_utf8"]["exact_roundtrip"]


def test_session_cli_binary_file_input_and_no_cccc(tmp_path, capsys):
    from scripts.compare_spell_alphabets import main

    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_bytes('{"長いキー":"東京"}\r\n'.encode())
    b.write_bytes('{"長いキー":"大阪"}\n'.encode())
    assert main(["session", "--input", str(a), "--input", str(b),
                 "--json-lexicon", "--tokenizer", "none"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["input_sha256"] == [hashlib.sha256(p.read_bytes()).hexdigest() for p in (a, b)]
    assert report["selections"]["session_tokens"]["selected_total"] is None


@pytest.mark.parametrize("name", ["o200k_base", "cl100k_base", "qwen3"])
def test_pinned_onto_fixture_session_with_explicit_checkout(name):
    import os
    from pathlib import Path
    from scripts.compare_spell_alphabets import load_counter

    root = os.getenv("TALKCOMPRESS_ONTO_ROOT")
    if not root:
        pytest.skip("set TALKCOMPRESS_ONTO_ROOT to an explicit ONTO checkout")
    counter, reason = load_counter(name, exact_wire=True)
    if counter is None:
        pytest.skip(reason)
    path = Path(root) / "examples/kg-p01.json"
    original = path.read_bytes().decode("utf-8")
    # Controlled changes to the actual fixture; not historical ONTO revisions.
    modified = original.replace("夜間", "夜間運用", 1)
    assert modified != original
    report = evaluate([original, modified, original], tokenizer=counter,
                      tokenizer_name=name, lexicon=True)
    assert report["training_sha256"] == [report["input_sha256"][0]]
    assert all(row["framed_tokens"]["exact_roundtrip"] for row in report["results"])
    selected = report["selections"]["framed_tokens"]
    assert selected["selected_total"] <= selected["original_total"]
    print(name, selected)
