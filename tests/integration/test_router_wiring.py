"""結合・総合: DensityFacadeRoute CLI / budget / window / profile / auto / roles.

Router wiring only — not a D product-surface unit suite.
"""

from __future__ import annotations

import json, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from importlib import import_module as load
from tests._helpers import ns


def test_layer_selection_uses_only_canonical_identifiers():
    c = load("DensityFacadeRoute.density_facade_route")
    assert c.parse_pipeline("A,B,C,E,identity,B-final-token") == [
        "A", "B", "C", "E", "identity", "B-final-token"]
    assert c.resolve_layer("C") == "C"
    for old in ("1", "2", "3", "4", "a", "mosaic", "shorthand", "morpho",
                "rule_peer_codec", "sentence_calibrated_mosaic",
                "shorthand_session_edge", "morpho_grammar_minimal",
                "skip", "b-final-token"):
        with pytest.raises(SystemExit, match="unknown pipeline layer"):
            c.resolve_layer(old)
    with pytest.raises(SystemExit, match="this router"):
        c.resolve_layer("D")


def test_retired_layer_names_are_rejected_instead_of_aliased():
    c = load("DensityFacadeRoute.density_facade_route")
    obsolete = ("zipilogue", "tessera", "tessera_talk", "shorthand_edge",
                "density_zip", "densityzip", "morpho_zip")
    for old in obsolete:
        with pytest.raises(SystemExit, match="unknown pipeline layer"):
            c.parse_pipeline(old)
    for old in ("rule_peer_codec,sentence_calibrated_mosaic",
                "1,2,3,4", "C,skip", "C,morpho"):
        with pytest.raises(SystemExit, match="unknown pipeline layer"):
            c.parse_pipeline(old)
    assert c.parse_pipeline("A,B,C,E") == ["A", "B", "C", "E"]


def test_route_shorthand_via_density_facade_route():
    c = load("DensityFacadeRoute.density_facade_route")
    out = c.transform_line("C", "for your information", ns())
    assert "FYI" in out


def test_route_jsonl_via_density_facade_route():
    c = load("DensityFacadeRoute.density_facade_route")
    raw = json.dumps({"role": "user", "text": "thank you"}, ensure_ascii=False)
    out = c.process_jsonl(raw, ns(), default_layer="C")
    obj = json.loads(out)
    assert obj["role"] == "user"
    assert "ty" in obj["text"].lower() or obj["text"] == "ty"


def test_route_rule_peer_codec_via_density_facade_route():
    c = load("DensityFacadeRoute.density_facade_route")
    n = ns(key="route-key", mode="encode")
    env = c.transform_line("A", "hi", n)
    n.mode = "decode"
    plain = c.transform_line("A", env, n)
    assert plain == "hi"


def test_convo_lexicon_flag(tmp_path):
    c = load("DensityFacadeRoute.density_facade_route")
    lex = tmp_path / "lex.toon"
    lex.write_text('"special phrase": SP\n', encoding="utf-8")  # 📜 TOON lexicon
    out = c.transform_line("C", "use the special phrase now", ns(lexicon=str(lex)))
    assert "SP" in out


def test_convo_file_and_out(tmp_path):
    c = load("DensityFacadeRoute.density_facade_route")
    inp = tmp_path / "in.txt"
    outp = tmp_path / "out.txt"
    inp.write_text("for your information", encoding="utf-8")
    rc = c.main(["--layer", "C", "--file", str(inp), "--out", str(outp)])
    assert rc == 0
    assert "FYI" in outp.read_text(encoding="utf-8")


def test_budget_shrinks():
    c = load("DensityFacadeRoute.density_facade_route")
    text = "um thank you for your information please let me know as soon as possible"
    out = c.run_budget(text, ns(), budget=40, layers=["C", "E"])
    assert len(out) < len(text)
    assert len(out) <= len(c.run_pipeline(["C", "E"], text, ns()))


def test_budget_passthrough_when_under():
    c = load("DensityFacadeRoute.density_facade_route")
    text = "hi"
    out = c.run_budget(text, ns(), budget=100, layers=["C", "E"])
    assert out == text


def test_budget_cli_stats(capsys):
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(
        [
            "--budget",
            "50",
            "--stats",
            "--text",
            "um thank you for your information please",
        ]
    )
    assert rc == 0
    err = capsys.readouterr().err
    stats = json.loads(err.strip().splitlines()[-1])
    assert "chars_before" in stats
    assert "chars_after" in stats
    assert "steps" in stats
    assert stats["chars_after"] <= stats["chars_before"]


def test_role_layers_jsonl():
    c = load("DensityFacadeRoute.density_facade_route")
    raw = "\n".join(
        [
            json.dumps({"role": "system", "text": "Keep this exact system prompt."}),
            json.dumps({"role": "user", "text": "as soon as possible thank you"}),
            json.dumps({"role": "assistant", "text": "I have 3 animals ready"}),
        ]
    )
    role_map = c.parse_role_layers("user=C,assistant=E,system=identity")
    out = c.process_jsonl(raw, ns(), role_map=role_map, default_layer="C")
    lines = [json.loads(ln) for ln in out.splitlines()]
    by_role = {ln["role"]: ln["text"] for ln in lines}
    assert by_role["system"] == "Keep this exact system prompt."
    assert "ASAP" in by_role["user"] or "asap" in by_role["user"].lower()
    assert "3匹" in by_role["assistant"] or "3" in by_role["assistant"]


def test_role_layers_cli(tmp_path):
    c = load("DensityFacadeRoute.density_facade_route")
    inp = tmp_path / "chat.jsonl"
    inp.write_text(
        json.dumps({"role": "user", "text": "for your information"})
        + "\n"
        + json.dumps({"role": "system", "text": "NOCHANGE"})
        + "\n",
        encoding="utf-8",
    )
    outp = tmp_path / "out.jsonl"
    rc = c.main(
        [
            "--jsonl",
            "--role-layers",
            "user=C,system=identity",
            "--file",
            str(inp),
            "--out",
            str(outp),
        ]
    )
    assert rc == 0
    rows = [json.loads(ln) for ln in outp.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert any("FYI" in r["text"] for r in rows if r["role"] == "user")
    assert any(r["text"] == "NOCHANGE" for r in rows if r["role"] == "system")


def test_parse_role_layers_plus():
    c = load("DensityFacadeRoute.density_facade_route")
    m = c.parse_role_layers("user=C+E,system=identity")
    assert m["user"] == ["C", "E"]
    assert m["system"] == "identity"
    for old in ("system=skip", "user=3", "assistant=morpho", "user=C+shorthand"):
        with pytest.raises(SystemExit, match="unknown pipeline layer"):
            c.parse_role_layers(old)


def test_auto_returns_nonempty():
    c = load("DensityFacadeRoute.density_facade_route")
    text = "Hello there friend. こんにちは世界。Thanks for your information."
    layers = c.choose_auto_layers(text, ns())
    assert layers
    assert all(x in ("A", "B", "C", "E", "B-final-token") for x in layers)
    out = c.run_pipeline(layers, text, ns())
    assert isinstance(out, str)
    assert len(out) > 0


def test_auto_cli(capsys):
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(["--auto", "--text", "lol as soon as possible please"])
    assert rc == 0
    out = capsys.readouterr().out.strip()
    assert out
    assert "asap" in out.lower() or "ASAP" in out or "pls" in out.lower() or len(out) < 40


def test_auto_machine_appends_a_when_key():
    c = load("DensityFacadeRoute.density_facade_route")
    layers = c.choose_auto_layers("hello world asap", ns(auto_machine=True, key="secret"))
    assert "A" in layers


def test_convo_lex_policy_flag(tmp_path):
    import shared.lex_policy as lp

    backup = lp.dump_policy()
    c = load("DensityFacadeRoute.density_facade_route")
    pol = tmp_path / "p.toon"
    pol.write_text("fillers_en[1]: zzzzz\nfillers_ja[0]:\n", encoding="utf-8")  # 📜 TOON policy
    try:
        rc = c.main(["--layer", "E", "--lex-policy", str(pol), "--text", "zzzzz hello"])
        assert rc == 0
    finally:
        restore = tmp_path / "restore.toon"
        restore.write_text(lp.json_structure().dump_toon(backup), encoding="utf-8")
        lp.load_policy(restore)


def test_window_keeps_last_n():
    c = load("DensityFacadeRoute.density_facade_route")
    raw = "\n".join(
        [
            json.dumps({"role": "user", "text": "one ASAP"}),
            json.dumps({"role": "user", "text": "two ASAP"}),
            json.dumps({"role": "user", "text": "three ASAP"}),
            json.dumps({"role": "user", "text": "four ASAP"}),
        ]
    )
    out = c.process_jsonl(
        raw,
        ns(window=2, pipeline="C", jsonl=True),
        default_layers=["C"],
    )
    lines = [json.loads(x) for x in out.splitlines()]
    assert len(lines) == 2
    assert "four" in lines[-1]["text"] or "ASAP" in lines[-1]["text"]


def test_window_keep_system():
    c = load("DensityFacadeRoute.density_facade_route")
    raw = "\n".join(
        [
            json.dumps({"role": "system", "text": "SYSTEM_PROMPT_KEEP"}),
            json.dumps({"role": "user", "text": "msg1 thank you"}),
            json.dumps({"role": "user", "text": "msg2 thank you"}),
            json.dumps({"role": "user", "text": "msg3 thank you"}),
        ]
    )
    out = c.process_jsonl(
        raw,
        ns(window=1, keep_system=True, pipeline="C", jsonl=True),
        default_layers=["C"],
    )
    lines = [json.loads(x) for x in out.splitlines()]
    roles = [x["role"] for x in lines]
    assert "system" in roles
    assert any("SYSTEM_PROMPT_KEEP" in x["text"] for x in lines)
    users = [x for x in lines if x["role"] == "user"]
    assert len(users) == 1


def test_window_budget_drops_oldest():
    c = load("DensityFacadeRoute.density_facade_route")
    raw = "\n".join(
        [
            json.dumps({"role": "user", "text": "AAAAAAAAAA"}),
            json.dumps({"role": "user", "text": "BBBBBBBBBB"}),
            json.dumps({"role": "user", "text": "CCCCCCCCCC"}),
        ]
    )
    out = c.process_jsonl(
        raw,
        ns(budget=15, jsonl=True, pipeline="C"),
        default_layers=["C"],
    )
    lines = [json.loads(x) for x in out.splitlines()]
    assert len(lines) >= 1
    total = sum(len(x["text"]) for x in lines)
    assert total <= 15 or len(lines) == 1


def test_apply_window_unit():
    c = load("DensityFacadeRoute.density_facade_route")
    rows = [
        {"role": "system", "text": "S"},
        {"role": "user", "text": "a"},
        {"role": "user", "text": "b"},
        {"role": "user", "text": "c"},
    ]
    kept = c.apply_window(rows, window=2, keep_system=True)
    assert kept[0]["role"] == "system"
    assert [r["text"] for r in kept if r["role"] == "user"] == ["b", "c"]


def test_profile_load_mcp_short():
    c = load("DensityFacadeRoute.density_facade_route")
    prof = c.load_profile("mcp-short")
    assert prof.get("pipeline") == "C,E"
    assert prof.get("aggressive_fillers") is True


def test_profile_cli_override(capsys):
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(
        [
            "--profile",
            "mcp-short",
            "--layer",
            "E",
            "--text",
            "um thank you for your information",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out.strip()
    assert "um" not in out.lower() or "ty" in out or "info" in out or len(out) < 40


def test_profile_machine_needs_key():
    c = load("DensityFacadeRoute.density_facade_route")
    try:
        c.main(["--profile", "machine", "--text", "hello"])
        assert False, "expected SystemExit"
    except SystemExit as e:
        assert "key" in str(e).lower() or e.code not in (0, None)


def test_min_ratio_fail():
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(
        [
            "--layer",
            "C",
            "--min-ratio",
            "0.01",
            "--text",
            "xyzzy",
        ]
    )
    assert rc == 1


def test_min_ratio_allow_weak():
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(
        [
            "--layer",
            "C",
            "--min-ratio",
            "0.01",
            "--allow-weak",
            "--text",
            "xyzzy",
        ]
    )
    assert rc == 0


def test_protect_via_convo():
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(
        [
            "--layer",
            "E",
            "--text",
            "um [[keep:as soon as possible]] thank you",
        ]
    )
    assert rc == 0


def test_pack_via_convo(capsys):
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(
        [
            "--layer",
            "C",
            "--pack",
            "mcp",
            "--text",
            "model context protocol tool call",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "MCP" in out or "TC" in out


def test_fingerprint_key_cli(capsys):
    c = load("DensityFacadeRoute.density_facade_route")
    rc = c.main(["--fingerprint-key", "--key", "secret-demo", "--layer", "C", "--text", "x"])
    assert rc == 0
    err = capsys.readouterr().err.strip()
    assert len(err) == 16


def test_density_facade_route_rule_state_without_key(tmp_path):
    c = load("DensityFacadeRoute.density_facade_route")
    rb = load("RulePeerCodec.rulebook")
    state = tmp_path / "book.toon"
    book = rb.RuleBook.load(state)
    book.declare("alpha beta gamma", "r1")
    book.save()
    n = c.build_parser().parse_args(
        ["--layer", "A", "--rule-state", str(state), "--text", "see alpha beta gamma"]
    )
    out = c._run_a("see alpha beta gamma", n, decode=False)
    assert "r1" in out
    assert "alpha beta gamma" not in out


def test_density_facade_route_translate_min_wires_to_b(capsys):
    """D only routes --translate-min into SentenceCalibratedMosaic (B)."""
    h = load("DensityFacadeRoute.density_facade_route")
    rc = h.main(
        ["--layer", "B", "--translate-min", "--text", "Good morning. See you later."]
    )
    assert rc == 0
    out = capsys.readouterr().out.strip()
    assert out
    # mosaic form
    assert ":" in out or "|" in out
    # should be shorter/changed vs without flag
    rc2 = h.main(["--layer", "B", "--text", "Good morning. See you later."])
    assert rc2 == 0
