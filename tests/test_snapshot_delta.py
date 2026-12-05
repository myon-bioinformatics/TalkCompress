import hashlib
import json

import pytest

from RulePeerCodec.snapshot_delta import apply_update, make_update, update_candidates, MAX_SNAPSHOT_BYTES
from RulePeerCodec.json_lexicon import session_candidates
from talklib.snapshot_session import evaluate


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



def test_replay_uses_existing_codec_and_verifies_all_generations():
    from RulePeerCodec.snapshot_delta import replay_updates

    first = '{"label":"東京🧬","result":"failed"}\r\n' * 100
    second = first.replace("failed", "passed", 1)
    third = second + "追記\n"
    snapshots = [first, second, third]
    digests = [hashlib.sha256(text.encode()).hexdigest() for text in snapshots]
    # The final full checkpoint cannot conceal a missing/corrupted earlier packet.
    packets = [make_update(None, first), make_update(first, second), make_update(None, third)]
    assert json.loads(packets[1])["kind"] == "delta"
    assert replay_updates(iter(packets), digests).encode() == third.encode()
    assert replay_updates(iter(packets[1:]), digests[1:], base=first) == third
    # Repeated unchanged states are valid and still count as distinct positions.
    unchanged = make_update(third, third)
    assert replay_updates([packets[2], unchanged], [digests[2], digests[2]]) == third

    # Use the existing xprobe expectation runner; valid individual packets
    # must not pass when a trusted ordered manifest says otherwise.
    from shared import load_vendored

    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    wrong_full = make_update(None, first)
    cases = [
        {"name": "missing-middle", "value": [packets[0], packets[2]], "raises": ValueError},
        {"name": "missing-tail", "value": packets[:2], "raises": ValueError},
        {"name": "extra", "value": packets + [packets[2]], "raises": ValueError},
        {"name": "reordered", "value": [packets[1], packets[0], packets[2]], "raises": ValueError},
        {"name": "valid-wrong-full", "value": [packets[0], wrong_full, packets[2]], "raises": ValueError},
        {"name": "corrupt-middle", "value": [packets[0], "{}", packets[2]], "raises": ValueError},
        {"name": "normal", "value": packets, "expected": third},
    ]
    report = probe.run_cases(lambda wires: replay_updates(iter(wires), digests), cases)
    assert report["passed"], report


def test_replay_bounds_and_expected_digest_contract():
    from RulePeerCodec.snapshot_delta import MAX_REPLAY_PACKETS, replay_updates

    digest = hashlib.sha256(b"x").hexdigest()
    packet = make_update(None, "x")
    for expected in ([], [digest.upper()], [True], [digest] * (MAX_REPLAY_PACKETS + 1)):
        with pytest.raises(ValueError):
            replay_updates([packet], expected)

    def unexpected_reads():
        yield packet
        yield packet
        raise AssertionError("must stop at the first extra packet")

    with pytest.raises(ValueError, match="extra"):
        replay_updates(unexpected_reads(), [digest])
    with pytest.raises(ValueError, match="missing"):
        replay_updates([], [digest])
    with pytest.raises(ValueError, match="base hash"):
        replay_updates([make_update("x" * 1000, "x" * 1000 + "y")],
                       [hashlib.sha256(("x" * 1000 + "y").encode()).hexdigest()],
                       base="wrong")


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


def test_shared_packet_json_contract():
    from RulePeerCodec.snapshot_delta import packet_json, unique_packet_keys

    value = {"日本語": "🧬\r\n", "entries": [1, True, None]}
    assert packet_json(value) == json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    assert json.loads(packet_json(value), object_pairs_hook=unique_packet_keys) == value
    with pytest.raises(ValueError, match="duplicate packet key"):
        json.loads('{"nested":{"x":1,"x":2}}', object_pairs_hook=unique_packet_keys)
    with pytest.raises(ValueError):
        packet_json({"value": float("nan")})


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
    from talklib.compare_spell_alphabets import main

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
    from talklib.tokenizer import load_counter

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



def test_matrix_preserves_missing_measurement_and_same_inputs(monkeypatch):
    from talklib import compare_spell_alphabets as bench
    from talklib import tokenizer
    from talklib.snapshot_session import evaluate_matrix

    calls = []
    def load(name, *, exact_wire=False):
        calls.append((name, exact_wire))
        return (None, "offline") if name == "qwen3" else (len, None)

    monkeypatch.setattr(tokenizer, "load_counter", load)
    monkeypatch.setattr(tokenizer, "tokenizer_provenance", lambda name: {"test_double": name})
    matrix = evaluate_matrix(['{"id":"東京"}', '{"id":"大阪"}'], lexicon=True)
    assert matrix["schema"] == "talkcompress-snapshot-matrix/1"
    assert not matrix["complete_tokenizer_measurement"]
    reports = matrix["tokenizers"]
    assert calls == [(name, True) for name in ("o200k_base", "cl100k_base", "qwen3")]
    assert reports["qwen3"]["tokenizer_unavailable_reason"] == "offline"
    assert reports["qwen3"]["selections"]["framed_tokens"]["selected_total"] is None
    assert reports["o200k_base"]["input_sha256"] == reports["qwen3"]["input_sha256"]
    assert reports["o200k_base"]["selections"]["session_utf8"] == reports["qwen3"]["selections"]["session_utf8"]


def test_snapshot_cli_roundtrip_and_corrupted_base_do_not_overwrite(tmp_path, capsys):
    from talkcompress import main

    base = tmp_path / "base.json"
    source = tmp_path / "source.json"
    wire = tmp_path / "update.json"
    output = tmp_path / "restored.json"
    wrong = tmp_path / "wrong.json"
    raw = ('{"label":"東京🧬","value":1}\r\n' * 100).encode()
    base.write_bytes(raw)
    target = raw.replace(b'"value":1', b'"value":2', 1)
    source.write_bytes(target)
    wrong.write_bytes(raw + b"wrong")
    assert main(["snapshot", "--mode", "encode", "--base", str(base),
                 "--input", str(source), "--output", str(wire)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["kind"] == "delta"
    assert result["sha256"] == hashlib.sha256(target).hexdigest()
    with pytest.raises(SystemExit):
        main(["snapshot", "--mode", "decode", "--base", str(wrong),
              "--input", str(wire), "--output", str(output)])
    assert not output.exists()
    assert main(["snapshot", "--mode", "decode", "--base", str(base),
                 "--input", str(wire), "--output", str(output)]) == 0
    assert output.read_bytes() == target
    with pytest.raises(SystemExit):
        main(["snapshot", "--mode", "decode", "--base", str(base),
              "--input", str(wire), "--output", str(base)])
    assert base.read_bytes() == raw


def test_snapshot_cli_full_recovery_and_requested_tokenizer_unavailable(tmp_path, monkeypatch, capsys):
    import talkcompress as bench
    from talklib import tokenizer

    target = tmp_path / "target"
    wire = tmp_path / "wire"
    restored = tmp_path / "restored"
    target.write_bytes("新しい初期状態\n".encode())
    monkeypatch.setattr(tokenizer, "load_counter", lambda *a, **kw: (None, "offline"))
    with pytest.raises(SystemExit):
        bench.main(["snapshot", "--mode", "encode", "--tokenizer", "qwen3",
                    "--input", str(target), "--output", str(wire)])
    assert not wire.exists()
    assert bench.main(["snapshot", "--mode", "encode", "--input", str(target),
                       "--output", str(wire)]) == 0
    assert json.loads(capsys.readouterr().out)["kind"] == "full"
    assert bench.main(["snapshot", "--mode", "decode", "--input", str(wire),
                       "--output", str(restored)]) == 0
    assert restored.read_bytes() == target.read_bytes()


def test_session_cli_all_tokenizers(tmp_path, monkeypatch, capsys):
    from talklib import compare_spell_alphabets as bench
    from talklib import tokenizer

    a = tmp_path / "a"
    b = tmp_path / "b"
    a.write_text("東京", encoding="utf-8")
    b.write_text("大阪", encoding="utf-8")
    monkeypatch.setattr(tokenizer, "load_counter", lambda *a, **kw: (None, "offline"))
    assert bench.main(["session", "--input", str(a), "--input", str(b),
                       "--tokenizer", "all"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert set(result["tokenizers"]) == {"o200k_base", "cl100k_base", "qwen3"}
    assert not result["complete_tokenizer_measurement"]



def test_snapshot_cli_records_exact_counter_provenance(tmp_path, capsys, monkeypatch):
    import talkcompress as bench
    from talklib import tokenizer

    source, wire = tmp_path / "source", tmp_path / "wire"
    source.write_bytes("日本語🧬\r\n".encode())
    calls = []
    def load(name, *, exact_wire=False):
        calls.append((name, exact_wire))
        return len, None
    monkeypatch.setattr(tokenizer, "load_counter", load)
    monkeypatch.setattr(tokenizer, "tokenizer_provenance", lambda name: {"test_double": name})
    assert bench.main(["snapshot", "--mode", "encode", "--tokenizer", "qwen3",
                       "--input", str(source), "--output", str(wire)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert calls == [("qwen3", True)]
    assert result["selection_unit"] == "tokens"
    assert result["tokenizer_source"] == {"test_double": "qwen3"}
    assert result["packet_tokenizer_tokens"] == len(wire.read_bytes().decode())
