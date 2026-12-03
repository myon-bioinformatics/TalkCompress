"""Ordered snapshot benchmark; reuse existing grammar and session accounting.

No graph semantics, database calls, model calls or codec checkout. Lexicon
training sees only the first snapshot (or explicitly supplied training data).
"""
from __future__ import annotations

import hashlib
import json

from RulePeerCodec import json_lexicon, snapshot_delta
from RulePeerCodec.session_cost import measure_framed_session, measure_transformed_session, utf8_bytes

MAX_SNAPSHOTS = 16


def _delta_pair(count):
    # Sender and receiver have independent state. A corrupt packet fails before
    # advancing the receiver. All packets (including full snapshots) are charged.
    sent = received = None
    kinds = []

    def send(text):
        nonlocal sent
        wire = snapshot_delta.make_update(sent, text, count=count)
        sent = text
        kinds.append(json.loads(wire)["kind"])
        return wire

    def receive(wire):
        nonlocal received
        received = snapshot_delta.apply_update(received, wire)
        return received

    return send, receive, kinds


def evaluate(snapshots, *, tokenizer=None, tokenizer_name=None, lexicon=False, training=None):
    from scripts.compare_spell_alphabets import MAX_BYTES, _message_codec, _select_session

    if not 2 <= len(snapshots) <= MAX_SNAPSHOTS:
        raise ValueError("session needs 2..16 snapshots")
    for text in snapshots:
        snapshot_delta.snapshot_bytes(text)
    if training is not None and not lexicon:
        raise ValueError("training requires lexicon")
    train = list(training) if training is not None else [snapshots[0]]
    if not 1 <= len(train) <= MAX_SNAPSHOTS:
        raise ValueError("training needs 1..16 snapshots")
    for text in train:
        snapshot_delta.snapshot_bytes(text)

    rows = []
    lexicon_status = "not_requested"
    def measure(make_pair, setup, count, unit):
        send, receive, kinds = make_pair(count)
        separate = measure_transformed_session(snapshots, setup_wire=setup,
                                               encode=send, decode=receive,
                                               count=count, unit=unit)
        separate["packet_kinds"] = list(kinds)
        send, receive, _ = make_pair(count)
        framed = measure_framed_session(snapshots, setup_wire=setup,
                                        encode=send, decode=receive,
                                        count=count, unit=unit)
        if not separate["exact_roundtrip"] or not framed["exact_roundtrip"]:
            raise ValueError("snapshot session roundtrip mismatch")
        return separate, framed

    def add(method, setup, make_pair):
        bytes_separate, bytes_framed = measure(make_pair, setup, utf8_bytes, "utf8_bytes")
        tokens, tokens_framed = (measure(make_pair, setup, tokenizer, "tokens")
                                 if tokenizer is not None else (None, None))
        rows.append({
            "method": method, "charset": "snapshot",
            "grammar_sha256": hashlib.sha256(setup.encode("utf-8")).hexdigest(),
            "session_utf8": bytes_separate, "framed_utf8": bytes_framed,
            "session_tokens": tokens, "framed_tokens": tokens_framed,
        })

    add("snapshot.delta", '{"v":1,"kind":"snapshot.delta"}', _delta_pair)
    if lexicon:
        if any(utf8_bytes(text) > MAX_BYTES for text in [*snapshots, *train]):
            lexicon_status = "not_applicable: existing grammar byte limit"
        else:
            # Validate ALL evaluation JSON without fitting a dictionary on it.
            for text in snapshots:
                json_lexicon._source(text.encode("utf-8"), MAX_BYTES)
            for name, entries in json_lexicon.session_candidates(
                    (text.encode("utf-8") for text in train), max_bytes=MAX_BYTES):
                grammar = {"version": 1, "steps": [{"op": "json.lexicon", "entries": entries}]}
                setup = json.dumps(grammar, ensure_ascii=False, separators=(",", ":"))
                def pair(count, *, grammar=grammar, setup=setup):
                    send, receive = _message_codec(grammar, setup, None, None)
                    return send, receive, []
                add(name, setup, pair)
                lexicon_status = "measured"
            if lexicon_status != "measured":
                lexicon_status = "not_applicable: no repeated training lexemes"

    return {
        "schema": "talkcompress-snapshot-session/1",
        "input_sha256": [hashlib.sha256(text.encode("utf-8")).hexdigest() for text in snapshots],
        "input_utf8_bytes": [utf8_bytes(text) for text in snapshots],
        "training_sha256": ([hashlib.sha256(text.encode("utf-8")).hexdigest() for text in train]
                            if lexicon else []),
        "training_policy": ("explicit" if training is not None else "first_snapshot") if lexicon else None,
        "tokenizer": tokenizer_name if tokenizer is not None else None,
        "token_policy": "exact wire, no leading space or chat template",
        "lexicon_status": lexicon_status,
        "results": rows,
        "selections": {key: _select_session(rows, key) for key in
                       ("session_utf8", "framed_utf8", "session_tokens", "framed_tokens")},
        "llm_readability": "not_measured",
    }



def evaluate_matrix(snapshots, *, lexicon=False, training=None):
    """Run the same ordered inputs against the three pinned tokenizer families.

    Missing backends remain missing, with a reason. No heuristic or fallback
    tokenizer is substituted. The independent UTF-8 result is always measured.
    """
    from scripts.compare_spell_alphabets import load_counter, _tokenizer_provenance

    names = ("o200k_base", "cl100k_base", "qwen3")
    reports = {}
    for name in names:
        counter, unavailable = load_counter(name, exact_wire=True)
        report = evaluate(snapshots, tokenizer=counter, tokenizer_name=name,
                          lexicon=lexicon, training=training)
        report["requested_tokenizer"] = name
        report["tokenizer_unavailable_reason"] = unavailable
        if counter is not None:
            report["tokenizer_source"] = _tokenizer_provenance(name)
        reports[name] = report
    return {
        "schema": "talkcompress-snapshot-matrix/1",
        "tokenizers": reports,
        "complete_tokenizer_measurement": all(
            reports[name]["tokenizer"] == name for name in names),
    }
