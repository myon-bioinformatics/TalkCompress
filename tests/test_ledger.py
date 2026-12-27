"""ShorthandSessionEdge (C) の合意台帳 shared/ledger.py と lex_policy: 読み込み、適用、リテラル置換、語境界、ASCII 畳み込み。

- ledger: ShorthandSessionEdge (C) agreed-convention ledger: load + C-applied lex.
- ledger_literal_replace: shared.ledger: 規約の置換先はリテラル、that is 判定は ASCII のみの大小無視。
- lex_ascii_casefold: ASCII lexicon rows must not case-fold onto Turkish ı/İ or the Kelvin sign (U+212A).
- nonascii_latin_boundary: Non-ASCII Latin ledger/etymon sources must not fire inside a longer word.
"""

from __future__ import annotations

from pathlib import Path
from shared import ledger as G
from shared import lex_policy as L
from importlib import import_module as _load
import re
import sys
import unicodedata

import pytest


# ──── ledger ──────────────────────────────────────────────────────

"""ShorthandSessionEdge (C) agreed-convention ledger: load + C-applied lex."""


ROOT = Path(__file__).resolve().parents[1]


if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_ledger_file_exists_and_loads():
    from shared.ledger import convention_ids, default_ledger_path, list_conventions, load_ledger

    path = default_ledger_path()
    assert path.is_file()
    assert path == ROOT / "ShorthandSessionEdge" / "ledger" / "conventions.toon"
    assert "ShorthandSessionEdge" in str(path)
    assert "ConvoHub" not in str(path)
    assert "DensityFacadeRoute" not in str(path)
    data = load_ledger()
    assert path.read_text(encoding="utf-8") == G.json_structure().dump_toon(data)  # 📜 TOON original, as the writers leave it
    assert data["version"] >= 2
    assert "meta" in data
    assert data["meta"]["base_mix"] == ["en", "zh", "ja"]
    # 🕸️ what the columns are to a knowledge graph is written once here (ONTO's table_graph reads it): real columns, one id per row
    graph, rows = data["graph"], data["conventions"]
    assert {row["table"] for part in graph.values() for row in part} == {"conventions"}
    assert all(any(edge["column"] in row for row in rows) for edge in graph["edges"])
    assert len({row["id"] for row in rows}) == len(rows)
    ids = convention_ids()
    assert "spatial-under" in ids
    assert "uneven-凹凸" in ids
    assert "policy-base-mix" in ids
    lex = list_conventions(kind="lex", apply_layer="C")
    assert any(c["id"] == "spatial-under" for c in lex)
    # E MorphoGrammarMinimal closed-POS registrations live as apply_layer=E (metrics/inventory;
    # rewrite ownership stays on E; C apply_ledger_lex does not consume them).
    e_lex = list_conventions(kind="lex", apply_layer="E")
    assert any(c["id"] == "prep-from" for c in e_lex)
    assert any(c["id"] == "particle-kara" for c in e_lex)
    assert all(c.get("to") != "fr" for c in e_lex)
    all_lex = list_conventions(kind="lex")
    # zero-bit-delta rows pruned; ~100 base + abbrev/emoji/symbol + finite prep/legal
    assert 14 <= len(all_lex) <= 680  # soft raise: cmd/unix-shell tranche (user-asked)
    policy = list_conventions(kind="policy")
    assert len(policy) >= 1
    assert policy[0]["payload"]["prefer_short_alphabet_cognates"] is True


def test_context_gate_uses_the_declared_regex(tmp_path):
    path = tmp_path / "ledger.toon"
    path.write_text(G.json_structure().dump_toon({"conventions": [{
        "id": "example", "kind": "lex", "apply_layer": "C",
        "from": ["example phrase"], "to": "EP", "skip_if_re": r"\bblocked\b",
    }]}), encoding="utf-8")
    assert G.apply_ledger_lex("example phrase", path) == "EP"
    assert G.apply_ledger_lex("BLOCKED example phrase", path) == "BLOCKED example phrase"


def test_ledger_reloads_the_same_path_after_edits(tmp_path):
    path = tmp_path / "ledger.toon"
    for short in ("甲", "乙"):
        path.write_text(G.json_structure().dump_toon({"conventions": [{
            "kind": "lex", "apply_layer": "C", "from": ["sample"], "to": short,
        }]}), encoding="utf-8")
        assert G.apply_ledger_lex("sample", path) == short
    path.write_text("version: 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing conventions"):
        G.apply_ledger_lex("sample", path)


def test_ledger_lex_under_below_and_凹凸():
    from shared.ledger import apply_ledger_lex

    assert "下" in apply_ledger_lex("under the table")
    assert "under" not in apply_ledger_lex("under the table").lower()
    assert "下" in apply_ledger_lex("below average")
    assert "below" not in apply_ledger_lex("below average").lower()
    assert "上" in apply_ledger_lex("above zero")
    assert "上下" == apply_ledger_lex("up and down")
    assert "上下" == apply_ledger_lex("above and below")
    assert "凹凸" in apply_ledger_lex("デコボコな道")
    assert "凹凸" not in apply_ledger_lex("bumpy road")  # 凹凸 token loser vs EN
    assert "凹凸" not in apply_ledger_lex("uneven surface")
    # do not mangle understand
    assert "understand" in apply_ledger_lex("I understand now").lower()


def test_shorthand_applies_ledger_under_and_凹凸():
    s = _load("ShorthandSessionEdge.shorthand_session_edge")
    out = s.compress("put it under the table")
    assert "下" in out
    assert "under" not in out.lower()

    out2 = s.compress("below average results")
    assert "下" in out2
    assert "below" not in out2.lower()

    out3 = s.compress("この道はデコボコだ")
    assert "凹凸" in out3
    assert "デコボコ" not in out3

    out4 = s.compress("bumpy path")
    assert "凹凸" not in out4  # token loser vs EN

    # opt-out
    kept = s.compress("under the table", ledger=False)
    assert "under" in kept.lower()


def test_morpho_does_not_apply_ledger_under():
    """E alone should leave under/凹凸 alone (C owns ledger lex)."""
    m = _load("MorphoGrammarMinimal.morpho_grammar_minimal")
    out = m.compress("put it under the table", unique=False, etymon=False, counters=False)
    assert "under" in out.lower()
    assert "下" not in out

    out3 = m.compress("この道はデコボコだ", unique=False, etymon=False, counters=False)
    assert "デコボコ" in out3
    assert "凹凸" not in out3


def test_furniture_table_removed_no_token_saving():
    """furniture-table (tables→机) was dropped: o200k-calibrated " tables" = 1 < " 机" = 2."""
    from shared.ledger import apply_ledger_lex, list_conventions

    assert "table" in apply_ledger_lex("put it on the table").lower()
    assert "机" not in apply_ledger_lex("put it on the table")


@pytest.mark.parametrize("cid", ["legal-therein", "c-na", "path-doc", "music-dim7", "furniture-table"])
def test_non_saving_lex_removed(cid):
    from shared.ledger import list_conventions

    assert cid not in {c["id"] for c in list_conventions()}


def test_ambiguity_gate_moreover_also():
    """Clear moreover→also; collision / prefer_precision keep moreover."""
    from shared.ledger import apply_ledger_lex

    clear = apply_ledger_lex("moreover we continue")
    assert "also" in clear.lower()
    assert "moreover" not in clear.lower()

    # short form already present → keep moreover
    collide = apply_ledger_lex("moreover we also need time")
    assert "moreover" in collide.lower()
    assert collide.lower().count("also") == 1

    # prefer_precision → keep original even without collision
    precise = apply_ledger_lex("moreover we continue", prefer_precision=True)
    assert "moreover" in precise.lower()
    assert "also" not in precise.lower()

    # therefore→so clear vs precision
    assert "so" in apply_ledger_lex("therefore we stop").lower()
    assert "therefore" in apply_ledger_lex("therefore we stop", prefer_precision=True).lower()


def test_shorthand_prefer_precision_flag():
    s = _load("ShorthandSessionEdge.shorthand_session_edge")
    short = s.compress("moreover we continue")
    assert "also" in short.lower()
    long = s.compress("moreover we continue", prefer_precision=True)
    assert "moreover" in long.lower()


def test_lex_dual_metrics_schema_and_samples():
    """kind=lex must carry token + bit; sample under/moreover/table."""
    from shared.ledger import (
        compute_lex_metrics,
        list_conventions,
        load_ledger,
        validate_ledger_metrics,
        validate_lex_metrics,
    )

    assert validate_ledger_metrics(strict=True) == []

    by_id = {c["id"]: c for c in list_conventions(kind="lex")}
    for cid in ("spatial-under", "conj-moreover"):
        c = by_id[cid]
        assert "metrics" in c
        m = c["metrics"]
        assert isinstance(m["token"]["before"], int)
        assert isinstance(m["token"]["after"], int)
        assert isinstance(m["bit"]["before"], int)
        assert isinstance(m["bit"]["after"], int)
        assert m["bit"]["model"] in ("utf8", "inventory")
        assert "utf8" in m["bit"]
        assert "TokenCostHeuristic" in m["token"]["via"]
        assert "MorphoGrammarMinimal" in m["bit"]["via"]
        # Short form should not increase both views for these samples
        assert m["token"]["after"] <= m["token"]["before"]
        assert m["bit"]["utf8"]["after"] <= m["bit"]["utf8"]["before"]

    under = by_id["spatial-under"]["metrics"]
    assert under["token"]["sample_from"] == "under"
    assert under["token"]["before"] == 1 and under["token"]["after"] == 1  # o200k tie, utf8 shrinks
    assert under["bit"]["model"] == "utf8"
    assert under["bit"]["before"] == 40 and under["bit"]["after"] == 24

    moreover = by_id["conj-moreover"]["metrics"]
    assert moreover["token"]["sample_from"] == "moreover"
    assert moreover["token"]["before"] == 1 and moreover["token"]["after"] == 1  # o200k tie


    # policy may omit / null metrics
    policy = list_conventions(kind="policy")[0]
    assert policy.get("metrics") in (None, {}) or "token" not in (policy.get("metrics") or {})

    # compute helper matches ledger for under→下
    computed = compute_lex_metrics("under", "下")
    assert computed["token"] == under["token"]
    assert computed["bit"]["before"] == under["bit"]["before"]
    assert computed["bit"]["after"] == under["bit"]["after"]

    # reject incomplete lex metrics
    bad = {"id": "x", "kind": "lex", "from": ["foo"], "to": "bar"}
    issues = validate_lex_metrics(bad, strict=True)
    assert any("missing metrics" in i for i in issues)

    data = load_ledger()
    assert data["version"] >= 2
    note_blob = " ".join(data["meta"].get("notes") or [])
    assert "estimate_tokens" in note_blob
    assert "utf8_bits" in note_blob or "closed_inventory" in note_blob


def test_compute_lex_metrics_inventory_model():
    """Optional inventory_name switches bit.model to inventory (E closed bits)."""
    from shared.ledger import compute_lex_metrics

    m = compute_lex_metrics("and", "&", inventory_name="conjunction")
    assert m["bit"]["model"] == "inventory"
    assert m["bit"]["inventory"]["name"] == "conjunction"
    assert m["bit"]["inventory"]["bits_per"] == m["bit"]["before"] == m["bit"]["after"]
    assert "utf8" in m["bit"]
    assert m["token"]["via"].startswith("TokenCostHeuristic ")


def test_ledger_pos_registrations_dual_metrics():
    """Pronoun/particle/prep/aux E rows + C etc. carry dual metrics; fr not canonical."""
    from shared.ledger import list_conventions, validate_ledger_metrics

    assert validate_ledger_metrics(strict=True) == []
    by_id = {c["id"]: c for c in list_conventions(kind="lex")}
    for cid in (
        "pronoun-yo",
        "pronoun-私たち",
        "particle-to",
        "particle-kara",
        "prep-from",
        "prep2-without",
        "aux-can",
        "e-conj-because",
        "compare-ge",
        "conj-etc",
    ):
        assert cid in by_id, cid
        m = by_id[cid]["metrics"]
        assert isinstance(m["token"]["before"], int)
        assert isinstance(m["bit"]["before"], int)
        assert m["bit"]["model"] in ("utf8", "inventory")
        assert "utf8" in m["bit"]

    assert by_id["prep-from"]["to"] == "←"
    assert by_id["prep-from"]["apply_layer"] == "E"
    assert by_id["prep-from"]["inventory"] == "preposition"
    assert "fr" not in by_id["prep-from"]["from"]  # fr→← tie, no byte saving
    assert by_id["particle-kara"]["to"] == "←"
    assert by_id["particle-kara"].get("extended") is True
    assert by_id["particle-kara"]["metrics"]["bit"]["inventory"]["extended"] is True
    # C still owns spatial / furniture apply
    assert by_id["spatial-under"]["apply_layer"] == "C"
    assert by_id["conj-etc"]["apply_layer"] == "C"
    # deferred-at-100 batch (restored after zero-bit prune)
    assert "c-brb" in by_id and by_id["c-brb"]["to"] == "brb"
    assert "c-afaik" in by_id and by_id["c-afaik"]["to"] == "AFAIK"
    # finite prep compounds + legal shorts (this tranche)
    assert by_id["prep-throughout"]["to"] == "通"
    assert by_id["prep-toward"]["to"] == "to"  # → token loser
    assert by_id["legal-hereinafter"]["to"] == "∴↓"
    assert by_id["c-as-follows"]["to"] == "↓"
    # prep / prep-like adv finite set
    assert by_id["prep-among"]["to"] == "中"
    assert by_id["prep-through"]["to"] == "通"
    assert by_id["adv-together"]["to"] == "共"
    # prep / prep-like adv follow-up tranche
    assert by_id["prep-according-to"]["to"] == "依"
    assert by_id["prep-owing-due"]["to"] == "因"
    assert "due to" in by_id["prep-owing-due"]["from"]
    assert by_id["prep-in-spite-of"]["to"] == "despite"  # 雖 token loser
    assert by_id["prep-far-from"]["to"] == "遠"
    assert by_id["prep-out-of"]["to"] == "外"
    assert by_id["prep-into"]["to"] == "入"
    # cycle2
    assert by_id["prep-in-favor-of"]["to"] == "pro"
    assert by_id["prep-on-behalf-of"]["to"] == "代表"
    assert by_id["prep-by-means-of"]["to"] == "手段"
    assert by_id["prep-in-accordance-with"]["to"] == "準"
    assert "pursuant to" not in by_id["prep-in-accordance-with"]["from"]  # token loser removed
    assert by_id["prep-up-to"]["to"] == "≤"
    assert by_id["prep-in-light-of"]["to"] == "鑑"
    assert by_id["prep-for-sake-of"]["to"] == "為"
    assert by_id["prep-regardless"]["to"] == "不問"
    assert by_id["prep-following"]["to"] == "次"
    # cycle3
    assert by_id["prep-by-virtue-of"]["to"] == "力"
    assert by_id["prep-by-way-of"]["to"] == "経"
    assert by_id["prep-on-account-of"]["to"] == "因"
    assert "by reason of" in by_id["prep-on-account-of"]["from"]
    assert by_id["prep-in-exchange-for"]["to"] == "⇔"
    assert by_id["prep-on-top-of"]["to"] == "且"
    assert by_id["prep-at-expense-of"]["to"] == "犠牲"
    assert by_id["prep-in-middle-of"]["to"] == "最中"
    assert by_id["prep-as-result-of"]["to"] == 'due to'  # ∴ token loser
    assert by_id["prep-courtesy-of"]["to"] == "経"
    # cycle4
    assert by_id["prep-for-purpose-of"]["to"] == "目的"
    assert by_id["prep-for-benefit-of"]["to"] == "益"
    assert by_id["prep-in-interest-of"]["to"] == "利"
    assert by_id["prep-to-detriment-of"]["to"] == "害"
    assert by_id["prep-in-support-of"]["to"] == "援"
    assert by_id["prep-in-charge-of"]["to"] == "責"
    assert by_id["prep-in-control-of"]["to"] == "制"
    assert by_id["prep-in-search-of"]["to"] == "求"
    assert by_id["prep-in-need-of"]["to"] == "要"
    assert by_id["prep-in-hope-of"]["to"] == "希"
    assert by_id["prep-in-wake-of"]["to"] == "跡"
    assert by_id["prep-in-name-of"]["to"] == "名"
    assert by_id["prep-at-hands-of"]["to"] == "手"
    assert by_id["prep-at-mercy-of"]["to"] == "弄"
    assert by_id["prep-ahead-of"]["to"] == 'before'  # 先 token loser
    assert "in advance of" in by_id["prep-ahead-of"]["from"]
    assert by_id["prep-in-association-with"]["to"] == "連携"
    assert by_id["prep-in-comparison"]["to"] == "比"
    assert by_id["prep-in-common-with"]["to"] == "共通"
    assert by_id["prep-subject-to"]["to"] == "条件"
    assert by_id["prep-adjacent-to"]["to"] == "隣"
    assert by_id["prep-in-defiance-of"]["to"] == "反"
    assert by_id["prep-by-order-of"]["to"] == "命"
    assert by_id["prep-under-cover-of"]["to"] == "覆"
    assert by_id["prep-at-odds-with"]["to"] == "対立"
    assert by_id["prep-with-a-view-to"]["to"] == "狙"
    assert by_id["prep-on-basis-of"]["to"] == "基"
    assert by_id["prep-in-presence-of"]["to"] == "在"
    assert by_id["prep-at-price-of"]["to"] == "代価"
    assert by_id["prep-under-auspices"]["to"] == "傘"
    assert by_id["prep-in-parallel-with"]["to"] == 'alongside'  # ∥ token loser
    # cycle5
    assert by_id["prep-in-response-to"]["to"] == "応"
    assert by_id["prep-in-answer-to"]["to"] == "答"
    assert "prep-in-line-with" not in by_id  # 沿 token loser removed
    assert by_id["prep-in-agreement-with"]["to"] == "合"
    assert by_id["prep-depending-on"]["to"] == "依"
    assert by_id["conj-as-well-as"]["to"] == "+"
    assert by_id["conj-let-alone"]["to"] == "況"
    assert by_id["prep-pertaining-to"]["to"] == "関"
    assert by_id["prep-independent-of"]["to"] == 'independent of'  # 独立 token loser
    assert by_id["prep-akin-to"]["to"] == "≒"
    assert by_id["prep-equivalent-to"]["to"] == "≡"
    assert by_id["prep-limited-to"]["to"] == "限"
    assert by_id["prep-attributable-to"]["to"] == "帰"
    assert by_id["adv-for-time-being"]["to"] == "暫"
    assert by_id["adv-at-once"]["to"] == "即"
    assert by_id["adv-all-of-a-sudden"]["to"] == "突"
    assert by_id["adv-from-time-to-time"]["to"] == "偶"
    assert by_id["adv-at-last"]["to"] == "遂"
    assert by_id["adv-at-first"]["to"] == "初"
    assert by_id["adv-in-short"]["to"] == "略"
    assert by_id["adv-in-fact"]["to"] == "実"
    assert by_id["adv-in-theory"]["to"] == "理"
    assert by_id["adv-in-general"]["to"] == "一般"
    assert by_id["adv-in-vain"]["to"] == "徒"
    assert by_id["adv-at-present"]["to"] == "今"
    assert by_id["adv-ahead-of-time"]["to"] == "早"
    # cycle6
    assert by_id["prep-contrary-to"]["to"] == "逆"
    assert by_id["prep-proportional-to"]["to"] == "比例"
    assert by_id["prep-in-pursuit-of"]["to"] == "追"
    assert by_id["adv-above-all"]["to"] == "最"
    assert by_id["adv-all-in-all"]["to"] == "総"
    assert by_id["adv-all-the-same"]["to"] == "猶"
    assert by_id["adv-by-and-large"]["to"] == "概"
    assert by_id["adv-by-far"]["to"] == "遥"
    assert by_id["adv-for-sure"]["to"] == 'for sure'  # 確 token loser
    assert by_id["adv-in-any-case"]["to"] == "何れ"
    assert by_id["adv-in-the-end"]["to"] == "最終"
    assert by_id["adv-in-long-run"]["to"] == "長期"
    assert by_id["adv-on-the-contrary"]["to"] == "反対"
    assert by_id["adv-on-other-hand"]["to"] == "他方"
    assert by_id["adv-to-some-extent"]["to"] == "或程"
    assert by_id["adv-as-usual"]["to"] == "常"
    assert by_id["adv-more-or-less"]["to"] == "殆"
    assert by_id["adv-little-by-little"]["to"] == "徐"
    assert by_id["adv-step-by-step"]["to"] == "逐"
    assert by_id["adv-one-by-one"]["to"] == "逐一"
    assert by_id["adv-side-by-side"]["to"] == "並列"
    assert by_id["adv-again-and-again"]["to"] == "繰"
    assert by_id["adv-as-a-result"]["to"] == "結果"
    assert by_id["adv-in-advance"]["to"] == "予"
    assert by_id["adv-by-all-means"]["to"] == "是非"
    assert by_id["adv-in-essence"]["to"] == "本質"
    assert by_id["adv-in-detail"]["to"] == "詳"
    assert by_id["adv-in-retrospect"]["to"] == 'in retrospect'  # 回顧 token loser
    assert by_id["adv-without-fail"]["to"] == "必ず"
    # cycle7
    assert by_id["prep-north-of"]["to"] == "北"
    assert by_id["prep-south-of"]["to"] == "南"
    assert by_id["prep-east-of"]["to"] == "東"
    assert by_id["prep-west-of"]["to"] == "西"
    assert by_id["prep-to-the-left-of"]["to"] == "左"
    assert by_id["prep-to-the-right-of"]["to"] == "右"
    assert by_id["prep-on-the-part-of"]["to"] == "側"
    assert by_id["prep-in-disregard-of"]["to"] == "無視"
    assert by_id["prep-out-of-control"]["to"] == "暴走"
    assert by_id["prep-out-of-date"]["to"] == "廃"
    assert by_id["prep-out-of-order"]["to"] == "故障"
    assert by_id["prep-under-pressure"]["to"] == "圧"
    assert by_id["prep-under-control"]["to"] == "制御"
    assert by_id["prep-liable-to"]["to"] == "負"
    assert by_id["prep-resistant-to"]["to"] == "耐"
    assert by_id["prep-sensitive-to"]["to"] == "敏"
    assert by_id["prep-inferior-to"]["to"] == "劣"
    assert by_id["prep-superior-to"]["to"] == "優"
    assert by_id["adv-no-longer"]["to"] == "最早"
    assert by_id["adv-as-yet"]["to"] == "未"
    assert by_id["adv-on-one-hand"]["to"] == "一方"
    assert by_id["adv-in-short-run"]["to"] == "短期"
    assert by_id["adv-to-large-extent"]["to"] == "大程"
    assert by_id["adv-day-by-day"]["to"] == "日々"
    assert by_id["adv-year-by-year"]["to"] == "年々"
    assert by_id["adv-face-to-face"]["to"] == "対面"
    # cycle8
    assert by_id["prep-upstream-of"]["to"] == "上流"
    assert by_id["prep-downstream-of"]["to"] == "下流"
    assert by_id["prep-out-of-place"]["to"] == "不所"
    assert by_id["prep-out-of-reach"]["to"] == "届外"
    assert by_id["prep-under-fire"]["to"] == 'under fire'  # 被弾 token loser
    assert by_id["prep-preparatory-to"]["to"] == 'preparatory to'  # 準備 token loser
    assert by_id["prep-in-praise-of"]["to"] == "賛"
    assert by_id["prep-such-as"]["to"] == "如"
    assert by_id["adv-for-real"]["to"] == "真"
    assert by_id["adv-in-turn"]["to"] == "順"
    assert by_id["adv-in-full"]["to"] == "全"
    assert by_id["adv-hand-in-hand"]["to"] == "携"
    assert by_id["adv-head-to-head"]["to"] == "直接"
    assert by_id["adv-long-since"]["to"] == "久"
    assert by_id["adv-en-route"]["to"] == "途中"
    assert by_id["adv-by-no-means"]["to"] == "決して"
    assert by_id["adv-in-some-way"]["to"] == "或様"
    assert by_id["adv-in-many-ways"]["to"] == "多様"
    assert by_id["adv-at-times"]["to"] == "時々"
    assert by_id["adv-at-all-times"]["to"] == "常時"
    assert by_id["adv-at-random"]["to"] == "乱"
    assert "out of nowhere" in by_id["adv-all-of-a-sudden"]["from"]
    assert by_id["prep-upstream-of"]["breakdown"] == "前"
    assert by_id["adv-at-random"]["breakdown"] == "副"
    # cycle9
    assert by_id["prep-abreast-of"]["to"] == "並"
    assert by_id["prep-cognizant-of"]["to"] == "知"
    assert by_id["prep-mindful-of"]["to"] == "念"
    assert by_id["prep-fond-of"]["to"] == "好"
    assert by_id["prep-proud-of"]["to"] == "誇"
    assert by_id["prep-capable-of"]["to"] == "能"
    assert by_id["prep-incapable-of"]["to"] == "不能"
    assert by_id["prep-worthy-of"]["to"] == "値"
    assert by_id["prep-indicative-of"]["to"] == "示"
    assert by_id["prep-suggestive-of"]["to"] == "示唆"
    assert by_id["prep-characteristic-of"]["to"] == "特質"
    assert by_id["prep-rid-of"]["to"] == "撤"
    assert by_id["prep-full-of"]["to"] == 'full of'  # 満 token loser
    assert by_id["prep-for-the-duration-of"]["to"] == "期間"
    assert by_id["adv-simultaneously"]["to"] == 'simultaneously'  # 同時 token loser
    assert by_id["adv-similarly"]["to"] == 'similarly'  # 同様 token loser
    assert by_id["adv-in-particular"]["to"] == "特"
    assert by_id["adv-as-such"]["to"] == "斯"
    assert by_id["adv-once-and-for-all"]["to"] == "断"
    assert by_id["adv-currently"]["to"] == 'currently'  # 現 token loser
    assert by_id["adv-ever-since"]["to"] == "以来"
    assert "bereft of" in by_id["prep-for-lack-of"]["from"]
    assert "afraid of" in by_id["prep-for-fear-of"]["from"]
    assert "conversely" in by_id["prep-contrary-to"]["from"]
    assert by_id["prep-abreast-of"]["breakdown"] == "前"
    assert by_id["adv-currently"]["breakdown"] == "副"
    # cycle10
    assert by_id["prep-weary-of"]["to"] == "厭"
    assert by_id["prep-ashamed-of"]["to"] == "恥"
    assert by_id["prep-jealous-of"]["to"] == 'jealous of'  # 嫉 token loser
    assert by_id["prep-empty-of"]["to"] == "空"
    assert by_id["prep-made-of"]["to"] == "製"
    assert by_id["adv-ashore"]["to"] == "岸"
    assert by_id["adv-nationwide"]["to"] == "全国"
    assert by_id["adv-worldwide"]["to"] == "世界"
    assert by_id["adv-clockwise"]["to"] == "時計"
    assert by_id["adv-counterclockwise"]["to"] == "反時計"
    assert by_id["adv-sideways"]["to"] == "横"
    assert by_id["adv-en-masse"]["to"] == 'en masse'  # 一斉 token loser
    assert by_id["adv-all-along"]["to"] == "当初"
    assert by_id["adv-for-keeps"]["to"] == "永久"
    assert by_id["adv-off-and-on"]["to"] == "断続"
    assert by_id["adv-through-and-through"]["to"] == "徹底"
    assert by_id["adv-more-often-than-not"]["to"] == "大抵"
    assert by_id["adv-at-a-glance"]["to"] == "一見"
    assert by_id["adv-at-stake"]["to"] == "賭"
    assert by_id["adv-in-earnest"]["to"] == "本気"
    assert by_id["adv-out-of-stock"]["to"] == "品切"
    # cycle11 spaced deferred
    assert by_id["prep-as-of"]["to"] == "起"
    assert by_id["adv-for-once"]["to"] == "一度"
    assert by_id["adv-hitherto"]["to"] == "従来"
    assert by_id["adv-thus-far"]["to"] == 'thus far'  # 今迄 token loser
    assert "to date" not in by_id["adv-thus-far"]["from"]  # token loser removed
    assert by_id["adv-under-age"]["to"] == "年少"
    assert "adv-one-on-one" not in by_id  # 1:1 token loser removed
    assert by_id["adv-by-and-by"]["to"] == "稍後"
    assert by_id["adv-ceteris-paribus"]["to"] == "他同"
    assert by_id["adv-pari-passu"]["to"] == "同率"
    assert by_id["adv-prima-facie"]["to"] == "一応"
    assert by_id["adv-ipso-facto"]["to"] == "当然"
    assert by_id["adv-ad-hoc"]["to"] == "adhoc"
    assert "somehow" not in by_id["adv-in-some-way"]["from"]  # token loser removed
    # relative / 関代
    assert by_id["rel-which"]["to"] == "that"
    assert by_id["rel-whom"]["to"] == "who"
    assert by_id["rel-que"]["to"] == "que"
    assert "which" in by_id["rel-which"]["from"]
    assert "whom" in by_id["rel-whom"]["from"]
    assert "lequel" in by_id["rel-que"]["from"]
    assert by_id["rel-which"]["breakdown"] == "関代"
    assert by_id["rel-whom"]["breakdown"] == "関代"
    assert by_id["rel-que"]["breakdown"] == "関代"

    # objective gap-fill closed thin
    assert by_id["quant-several"]["to"] == "数"
    assert by_id["quant-numerous"]["to"] == "多"
    assert "a lot of" in by_id["quant-numerous"]["from"]
    assert by_id["quant-a-few"]["to"] == "few"
    assert by_id["quant-a-little"]["to"] == "少"
    assert by_id["quant-numerous"]["breakdown"] == "限"
    assert by_id["conj-whether"]["to"] == "if"
    assert by_id["conj-so-that"]["to"] == "so"
    assert by_id["conj-in-order-to"]["to"] == "to"
    assert by_id["pronoun-each-other"]["to"] == "互"
    assert "one another" in by_id["pronoun-each-other"]["from"]
    assert by_id["adv-maybe"]["to"] == "或"
    assert by_id["adv-also"]["to"] == "+"
    assert by_id["adv-still"]["to"] == "尚"
    assert "roughly" in by_id["adv-approx"]["from"]
    assert "usually" in by_id["adv-as-usual"]["from"]
    assert by_id["adv-a-while"]["to"] == "awhile"
    assert by_id["aux-wanna"]["to"] == "wanna"
    assert by_id["aux-kinda"]["to"] == "kinda"
    assert by_id["aux-sorta"]["to"] == "sorta"
    assert by_id["aux-kinda"]["breakdown"] == "俗"
    assert by_id["prep-as-of"]["breakdown"] == "前"
    assert "vis-a-vis" in by_id["prep-as-opposed-to"]["from"]
    assert "as of yet" in by_id["adv-as-yet"]["from"]
    assert "first and foremost" in by_id["adv-above-all"]["from"]
    assert "in a nutshell" in by_id["adv-in-short"]["from"]
    assert by_id["prep-weary-of"]["breakdown"] == "前"
    assert by_id["adv-at-stake"]["breakdown"] == "副"
    assert "every now and then" in by_id["adv-from-time-to-time"]["from"]
    assert by_id["prep-north-of"]["breakdown"] == "前"
    assert by_id["adv-no-longer"]["breakdown"] == "副"
    assert "with regard to" in by_id["prep-in-regard-to"]["from"]
    assert "right now" in by_id["adv-at-present"]["from"]
    assert by_id["prep-contrary-to"]["breakdown"] == "前"
    assert "based on" in by_id["prep-on-basis-of"]["from"]
    assert "from now on" in by_id["legal-henceforth"]["from"]
    assert "in compliance with" in by_id["prep-in-accordance-with"]["from"]
    assert by_id["prep-in-response-to"]["breakdown"] == "前"
    assert by_id["adv-for-time-being"]["breakdown"] == "副"
    assert "by dint of" in by_id["prep-by-virtue-of"]["from"]
    assert "on the brink of" in by_id["prep-on-verge-of"]["from"]
    assert "as per" not in by_id["prep-in-accordance-with"]["from"]  # token loser removed
    assert "free of" in by_id["prep2-without"]["from"]
    assert by_id["prep-for-purpose-of"]["breakdown"] == "前"
    assert by_id["prep-by-virtue-of"]["breakdown"] == "前"
    assert by_id["prep-in-favor-of"]["breakdown"] == "前"
    assert by_id["prep-according-to"]["breakdown"] == "前"
    assert "underneath" in by_id["spatial-under"]["from"]
    # no lex emits fr
    assert all(c.get("to") != "fr" for c in by_id.values())


def test_formal_legal_connectives_dual_metrics():
    """Finite formal/legal + connective gaps. Meaning gate before cheapest.

    Skips ids already registered (hereinafter/thereof/therewith/whereby/…)
    and forms that lose the dual-metric or sense gate (hereof, thereby, hereto).
    """
    from shared.ledger import (
        BREAKDOWN_ALLOWED,
        apply_ledger_lex,
        list_conventions,
        select_cheapest_form,
        validate_ledger_metrics,
    )

    assert validate_ledger_metrics(strict=True) == []
    by_id = {c["id"]: c for c in list_conventions(kind="lex")}
    skipped = {
        "legal-hereinafter",
        "legal-hereinafter-aka",
        "legal-hereafter",
        "prep-throughout",
        "prep-toward",
        "c-as-follows",
    }
    for cid in skipped:
        assert cid in by_id

    # hereof / thereby are not revived
    assert all(
        "hereof" not in [str(x).lower() for x in (c.get("from") or [])]
        and c.get("to") != "hereof"
        for c in by_id.values()
    )
    assert "legal-thereby" not in by_id
    assert apply_ledger_lex("agreed thereby") == "agreed thereby"

    expected = {
        "conj-insofar": "insofar",
        "c-pursuant": "per",
        "conj-provided": "if",
        "conj-in-lieu": "vs",
        "c-namely": "viz",
        "conj-albeit": "tho",
        "c-foregoing": "supra",
        "c-aforementioned": "said",
        "c-tnc": "T&C",
        "c-et-al": "etal",
        "conj-given-that": "cuz",
        "legal-null-void": "void",
    }
    for cid, dst in expected.items():
        c = by_id[cid]
        assert c["to"] == dst, cid
        assert c["breakdown"] in BREAKDOWN_ALLOWED
        m = c["metrics"]
        assert m["token"]["delta"] < 0 or (m["token"]["delta"] == 0 and m["bit"]["utf8"]["delta"] < 0), cid
        assert m["bit"]["utf8"]["delta"] < 0, cid
        assert m["token"]["sample_from"] == c["from"][0]

    # meaning gate: prepositional notwithstanding ≠ tho; despite's terminal is 雖
    assert select_cheapest_form(
        ["雖", "despite"], reference="notwithstanding"
    )["chosen"] == "despite"  # o200k: " despite" = 1 < " 雖" = 2
    assert select_cheapest_form(
        ["supra", "above"], reference="the foregoing"
    )["chosen"] == "supra"
    assert select_cheapest_form(
        ["∈it", "∈there", "in it"], reference="therein"
    )["chosen"] == "in it"  # o200k: " in it" = 2 < " ∈it" = 3
    assert select_cheapest_form(
        ["∴", "so"], reference="hence"
    )["chosen"] == "so"  # o200k: " so" = 1 < " ∴" = 2
    assert select_cheapest_form(
        ["⇄", "vv"], reference="vice versa"
    )["chosen"] == "vv"  # o200k: " vv" = 1 < " ⇄" = 2
    assert select_cheapest_form(
        ["viz", "viz.", "i.e."], reference="namely"
    )["chosen"] == "viz"

    assert apply_ledger_lex("notwithstanding section 5") == "notwithstanding section 5"  # pruned (o200k)
    assert apply_ledger_lex("insofar as possible") == "insofar possible"
    assert "to the extent of" in apply_ledger_lex("to the extent of 5")
    assert apply_ledger_lex("pursuant to section 2") == "per section 2"
    assert "pursuant to" in apply_ledger_lex(
        "pursuant to section 2", prefer_precision=True
    )
    # per already in text → keep the long form
    kept = apply_ledger_lex("pursuant to the rule per annex")
    assert "pursuant to" in kept
    assert apply_ledger_lex("provided that we pay") == "if we pay"
    assert "provided that" in apply_ledger_lex(
        "provided that we pay", prefer_precision=True
    )
    assert apply_ledger_lex("now therefore the parties") == "now so the parties"  # ∴ pruned (o200k); therefore→so kept
    assert apply_ledger_lex("hence we stop") == "hence we stop"  # pruned (o200k)
    assert apply_ledger_lex("null and void") == "void"
    assert apply_ledger_lex("terms and conditions") == "T&C"
    assert apply_ledger_lex("smith and others") == "smith etal"
    assert apply_ledger_lex("the foregoing terms") == "supra terms"
    assert apply_ledger_lex("the aforementioned company") == "the said company"
    # verb said blocks the legal determiner
    blocked = apply_ledger_lex("she said the aforementioned company")
    assert "aforementioned" in blocked
    assert apply_ledger_lex("vice versa") == "⇄"  # o200k tie 2=2, utf8 fewer
    assert apply_ledger_lex("even though late") == "tho late"
    assert apply_ledger_lex("given that we signed") == "cuz we signed"
    assert apply_ledger_lex("instead of cash") == "vs cash"
    # E-owned legal anaphora is not applied by C
    assert "therein" in apply_ledger_lex("parties therein")
    assert "hereof" in apply_ledger_lex("terms hereof")


def test_abbrev_family_contractions_synced():
    """c-ill-style EN contractions are C family=abbrev; code is rewrite source."""
    from shared.ledger import apply_ledger_lex, list_conventions, validate_ledger_metrics
    from shared.lex_policy import EN_CONTRACTION_SPEC, apply_en_contractions, en_contraction_ledger_rows

    assert validate_ledger_metrics(strict=True) == []
    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    # Every live SPEC row with utf8 shrink is registered
    for row in en_contraction_ledger_rows():
        cid = row["id"]
        assert cid in by_id, cid
        c = by_id[cid]
        assert c["apply_layer"] == "C"
        assert c["family"] == "abbrev"
        assert c["abbrev_kind"] == "contraction"
        assert c.get("ledger_apply") is False
        assert c.get("rewrite_via") == "apply_en_contractions"
        assert c["to"] == row["to"]
        m = c["metrics"]
        assert m["bit"]["utf8"]["delta"] < 0, cid

    # Spec ↔ apply path
    assert ("ill", "I will", "I'll") in EN_CONTRACTION_SPEC
    assert apply_en_contractions("I will go") == "I'll go"
    assert apply_en_contractions("do not go") == "don't go"
    assert apply_en_contractions("cannot go") == "can't go"

    # Registration-only: ledger apply must NOT emit I'll from I will
    assert "I'll" not in apply_ledger_lex("I will go")
    # latin abbrevs still apply via ledger
    assert "e.g." not in apply_ledger_lex("for example we try")  # pruned (o200k 2→4)
    assert by_id["conj-etc"]["family"] == "abbrev"
    assert by_id["c-asap"]["family"] == "abbrev"
    assert by_id["c-asap"]["abbrev_kind"] == "acronym"


    # E rows for polarity remain E; no duplicate I'll ownership


def test_that_is_latin_owns_not_contraction():
    """``that is`` stays English (i.e. is an o200k token loser) (conj-that-is); no dual c-thats claim.

    Chosen behavior: latin gloss wins. ``that's`` contraction dropped from
    EN_CONTRACTION_SPEC / ledger so C contractions no longer shadow or race
    ``i.e.`` on the same surface. Soft lex fix/skip (no bulk add).
    """
    from shared.ledger import apply_ledger_lex, list_conventions
    from shared.lex_policy import EN_CONTRACTION_SPEC, apply_en_contractions
    from ShorthandSessionEdge.shorthand_session_edge import compress as c_compress
    from MorphoGrammarMinimal import morpho_grammar_minimal as m

    by_id = {c["id"]: c for c in list_conventions(kind="lex")}
    assert "c-thats" not in by_id
    assert "conj-that-is" in by_id
    assert "that is" in [f.lower() for f in by_id["conj-that-is"]["from"]]
    assert by_id["conj-that-is"]["to"] == "that is"  # i.e. token loser
    assert not any(sid == "thats" for sid, _src, _dst in EN_CONTRACTION_SPEC)

    # contractions must not rewrite bare that is
    assert apply_en_contractions("that is the plan") == "that is the plan"
    # clause "that is the plan" is not a gloss (meaning change); appositive is
    assert "i.e." not in apply_ledger_lex("that is the plan")
    assert "i.e." not in apply_ledger_lex("a car, that is, a vehicle")
    assert "i.e." not in c_compress("a car, that is, a vehicle")  # i.e. token loser
    assert "i.e." not in m.compress("ok, that is, fine", unique=False, etymon=False, counters=False)
    # longer discursive form collapses to plain "that is"
    assert "i.e." not in apply_ledger_lex("that is to say yes")


def test_emoji_family_synced():
    """C owns emoji conversion through approved pivot rows in the ledger."""
    from shared.ledger import (
        apply_ledger_lex,
        convention_ids,
        list_conventions,
        validate_ledger_metrics,
    )
    from shared.lex_policy import EMOJI_SPEC, emoji_ledger_rows

    assert validate_ledger_metrics(strict=True) == []
    ids = convention_ids()
    assert "policy-emoji-pivot" in ids
    assert "policy-short-form-priority" in ids
    pols = {c["id"]: c for c in list_conventions(kind="policy")}
    assert pols["policy-emoji-pivot"]["payload"]["path"] == [
        "ml_aliases",
        "pivot",
        "emoji",
    ]
    assert pols["policy-short-form-priority"]["payload"]["order"][0] == "ml_math_symbol_inventory"
    assert pols["policy-short-form-priority"]["payload"]["prefer_math_symbol_when_both"]
    assert not pols["policy-short-form-priority"]["payload"]["prefer_emoji_over_new_math"]
    assert "policy-cross-lang-cheapest" in ids
    assert pols["policy-cross-lang-cheapest"]["payload"]["helper"].endswith(
        "select_cheapest_form"
    )

    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    # o200k adoption: only emoji strictly cheaper than the EN pivot (thumbs up→👍)
    assert len(EMOJI_SPEC) == 15  # thumbs up (strict) + 14 token-tie/fewer-bytes
    for row in emoji_ledger_rows():
        cid = row["id"]
        assert cid in by_id, cid
        c = by_id[cid]
        assert c["apply_layer"] == "C"
        assert c["family"] == "emoji"
        assert c.get("ledger_apply") is not False
        assert c["to"] == row["to"]
        assert c.get("pivot") == row["pivot"], cid
        assert c.get("pivot_lang") in ("en", "ja"), cid
        assert c["pivot"] in c["from"], cid
        assert c["metrics"]["bit"]["utf8"]["delta"] < 0, cid

    assert by_id["emoji-thumbs-up"]["to"] == "👍"
    assert by_id["emoji-thumbs-up"]["metrics"]["token"]["delta"] < 0
    for tie in ("emoji-fire", "emoji-heart", "emoji-check", "emoji-cross", "emoji-star", "emoji-laugh"):
        assert by_id[tie]["metrics"]["token"]["delta"] <= 0, tie  # tie or better
        assert by_id[tie]["metrics"]["bit"]["utf8"]["delta"] < 0, tie  # fewer bytes
    assert apply_ledger_lex("on fire") == "🔥"
    assert apply_ledger_lex("red heart") == "♡"

    assert apply_ledger_lex("thumbs up") == "👍"
    assert apply_ledger_lex("いいね") == "👍"
    assert "🔥" not in apply_ledger_lex("ファイア")
    assert "♡" not in apply_ledger_lex("heart")
    assert "❤" not in apply_ledger_lex("heart")
    assert apply_ledger_lex("check mark") == "✓"
    assert apply_ledger_lex("cross mark") == "✕"

    assert "emoji-information" not in by_id  # pruned (o200k)
    assert "\u2139" not in apply_ledger_lex("information")
    assert "\u2139" not in apply_ledger_lex("インフォメーション")
    assert "\u2139" not in apply_ledger_lex("información")

    s = _load("ShorthandSessionEdge.shorthand_session_edge")
    assert "♡" not in s.compress("heart")
    assert "🔥" not in s.compress("ファイア")
    assert "🔥" not in s.compress("fire")
    text = "thumbs up / いいね / on fire / red heart"
    assert s.compress(text) == "👍 / 👍 / 🔥 / ♡"
    assert s.compress(text, ledger=False) == text
    assert "\u2139" not in s.compress("send the information please")
    # The existing FYI phrase still wins.
    assert "FYI" in s.compress("for your information please")
    assert "\u2139" not in s.compress("for your information please")


def test_select_cheapest_form_and_symbol_family():
    """Cross-lang cheapest helper + family=symbol math rows; check uses ✓."""
    from shared.ledger import (
        apply_ledger_lex,
        convention_ids,
        list_conventions,
        select_cheapest_form,
        validate_ledger_metrics,
    )
    from shared.lex_policy import LEDGER_PRUNED_O200K, SYMBOL_SPEC

    assert validate_ledger_metrics(strict=True) == []
    ids = convention_ids()
    assert "policy-cross-lang-cheapest" in ids
    assert "symbol-neq" in ids  # o200k tie 2=2, utf8 fewer
    assert "symbol-much-less-than" in ids
    assert "symbol-not-exists" in ids
    assert "symbol-infinity" not in ids  # pruned (o200k)

    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    for sid, _forms, dst, _r in SYMBOL_SPEC:
        cid = f"symbol-{sid}"
        if cid in LEDGER_PRUNED_O200K:
            assert cid not in by_id, cid
            continue
        assert cid in by_id, cid
        c = by_id[cid]
        assert c["family"] == "symbol"
        assert c["apply_layer"] == "C"
        assert c["to"] == dst
        assert c["metrics"]["bit"]["utf8"]["delta"] < 0, cid
        assert c["metrics"]["token"]["delta"] <= 0, cid  # tokens first, then bytes

    assert "≠" in apply_ledger_lex("not equal")
    assert apply_ledger_lex("x is much less than y") == "x is ≪ y"
    assert apply_ledger_lex("there is no time") == "∄ time"
    assert "∞" not in apply_ledger_lex("infinity")  # pruned (o200k)
    assert "±" in apply_ledger_lex("plus or minus")
    assert "%" in apply_ledger_lex("パーセント")
    assert "⇒" in apply_ledger_lex("implies that")

    # cheapest among meaning-preserving candidates: o200k " tables" = 1 < " 机" = 2
    pick = select_cheapest_form(["tables", "机", "桌"], reference="tables")
    assert pick["chosen"] == "tables"

    # ✓ beats longer emoji peer on clarity policy; same or better cost
    pick2 = select_cheapest_form(["✅", "✓"], reference="check mark")
    assert pick2["chosen"] in ("✓", "✅")  # same token/utf8; ✓ first-seen or tie-break
    # force order: put ✓ first → chosen ✓; put ✅ first may still pick either equal
    pick3 = select_cheapest_form(["✓", "✅"], reference="check mark")
    assert pick3["chosen"] == "✓"


def test_ever_family_no_matter_to_ever():
    """5W1H concessive multiword → -ever; however gate; dual metrics shrink."""
    from shared.ledger import (
        apply_ledger_lex,
        convention_ids,
        list_conventions,
        validate_ledger_metrics,
    )

    assert validate_ledger_metrics(strict=True) == []
    ids = convention_ids()
    for cid in (
        "ever-however",
        "ever-whatever",
        "ever-whichever",
        "ever-wherever",
        "ever-whenever",
        "ever-whoever",
        "policy-ever-concessive",
    ):
        assert cid in ids, cid
    assert "ever-whyever" not in ids

    by_id = {c["id"]: c for c in list_conventions(kind="lex", apply_layer="C")}
    for cid, dst, sample in (
        ("ever-however", "however", "no matter how"),
        ("ever-whatever", "whatever", "no matter what"),
        ("ever-whichever", "whichever", "no matter which"),
        ("ever-wherever", "wherever", "no matter where"),
        ("ever-whenever", "whenever", "no matter when"),
        ("ever-whoever", "whoever", "no matter who"),
    ):
        c = by_id[cid]
        assert c["family"] == "ever"
        assert c["to"] == dst
        assert sample in [str(x).lower() for x in c["from"]]
        m = c["metrics"]
        assert m["token"]["delta"] < 0 or (m["token"]["delta"] == 0 and m["bit"]["utf8"]["delta"] < 0), cid
        assert m["bit"]["utf8"]["delta"] < 0, cid
        assert m["token"]["sample_from"] == sample

    how = by_id["ever-however"]
    assert how.get("ambiguity_sensitive") is True
    assert "regardless of how" in [str(x).lower() for x in how["from"]]
    note = (how.get("note") or "") + (how.get("rationale") or "")
    assert "contrast" in note.lower() or "逆接" in note or "しかし" in note

    # phrase compress drops tokens (estimate via shorter surface)
    assert apply_ledger_lex("no matter how hard") == "however hard"
    assert apply_ledger_lex("No matter what you say") == "whatever you say"
    assert apply_ledger_lex("regardless of how difficult") == "however difficult"
    assert apply_ledger_lex("no matter which option") == "whichever option"
    assert apply_ledger_lex("no matter where you are") == "wherever you are"
    assert apply_ledger_lex("no matter when you arrive") == "whenever you arrive"
    assert apply_ledger_lex("no matter who comes") == "whoever comes"

    # meaning gate: prefer_precision / collision keep multiword; bare However untouched
    assert "no matter how" in apply_ledger_lex(
        "no matter how hard", prefer_precision=True
    ).lower()
    collide = apply_ledger_lex("no matter how, however we try")
    assert "no matter how" in collide.lower()
    bare = apply_ledger_lex("However, we disagree.")
    assert bare.startswith("However")

    s = _load("ShorthandSessionEdge.shorthand_session_edge")
    out = s.compress("No matter how hard it is, I will go.")
    assert "however" in out.lower()
    assert "no matter how" not in out.lower()
    assert "I'll" in out or "i'll" in out.lower()


def test_ever_family_staged_before_final_token_keeps_asap():
    """C then B-final-token: -ever applies; ASAP stays preferred over 尽快."""
    from tests._helpers import ns

    s = _load("ShorthandSessionEdge.shorthand_session_edge")
    t = _load("SentenceCalibratedMosaic.sentence_calibrated_mosaic")
    from TokenCostHeuristic import token_cost_heuristic as TCH
    d = _load("DensityFacadeRoute.density_facade_route")

    src = (
        "No matter how hard it is, I will go to the train station "
        "as soon as possible."
    )
    before = TCH.estimate_tokens(src)
    c_out = s.compress(src)
    assert "however" in c_out.lower()
    assert "no matter how" not in c_out.lower()
    assert "ASAP" in c_out
    assert "尽快" not in c_out
    mid = TCH.estimate_tokens(c_out)
    assert mid < before

    final = t.final_token_pass(c_out)
    after = TCH.estimate_tokens(final)
    assert after <= mid
    assert "however" in final.lower()
    assert "ASAP" in final  # not rewritten to 尽快 after C
    assert "尽快" not in final
    assert "Bahnhof" in final or "iré" in final

    trace: list = []
    args = ns(final_token=True, no_final_token=False, translate_engine="fixture")
    pipe = d.run_pipeline(["C", "B-final-token"], src, args, trace=trace)
    assert "however" in pipe.lower()
    assert "ASAP" in pipe
    assert "尽快" not in pipe
    assert trace[-1]["layer"] == "B-final-token"


def test_however_hard_not_tho_after_ce():
    """Concessive/degree however (from no matter how or bare) must not become tho via E."""
    c = _load("ShorthandSessionEdge.shorthand_session_edge")
    e = _load("MorphoGrammarMinimal.morpho_grammar_minimal")
    # C: no matter how → however
    after_c = c.compress("No matter how hard it is, I will go.")
    assert "however hard" in after_c.lower()
    assert "tho hard" not in after_c.lower()
    after_e = e.compress(after_c)
    assert "however hard" in after_e.lower()
    assert "tho hard" not in after_e.lower()
    # Bare degree
    bare = e.compress("however hard it looks")
    assert "however hard" in bare.lower()
    assert "tho hard" not in bare.lower()
    # Contrastive however still → tho
    contrast = e.compress("I tried; however, I failed.")
    assert "tho" in contrast.lower()


def test_lex_breakdown_flat_pos_or_tag():
    """lex rows carry compact breakdown: short POS (代/示/…) or short tag (連/頭/…)."""
    from shared.ledger import (
        BREAKDOWN_ALLOWED,
        BREAKDOWN_POS,
        infer_breakdown,
        list_conventions,
        validate_ledger_metrics,
    )

    assert validate_ledger_metrics(strict=True) == []
    lex = list_conventions(kind="lex")
    assert lex
    for c in lex:
        bd = c.get("breakdown")
        assert isinstance(bd, str) and bd in BREAKDOWN_ALLOWED, c.get("id")
    by_id = {c["id"]: c for c in lex}
    assert by_id["deixis-this"]["breakdown"] == "示"
    assert by_id["c-asap"]["breakdown"] in ("頭", "連", "略")
    assert by_id["ever-however"]["breakdown"] == "連"
    # infer prefers inventory POS
    assert infer_breakdown({"kind": "lex", "inventory": "pronoun", "from": ["I"], "to": "I"}) == "代"
    assert infer_breakdown({"kind": "lex", "family": "ever", "from": ["no matter how"], "to": "however"}) == "連"
    assert "代" in BREAKDOWN_POS
    assert "関代" in BREAKDOWN_POS
    assert infer_breakdown({"kind": "lex", "family": "relative", "from": ["which"], "to": "that"}) == "関代"
    from shared.ledger import compact_breakdown
    assert compact_breakdown("relative") == "関代"
    assert compact_breakdown("関係代名詞") == "関代"
    assert compact_breakdown("collocation") == "連"
    assert compact_breakdown("acronym") == "頭"
    assert compact_breakdown("pronoun") == "代"


def test_eng_dev_qed_abbrev_tranche():
    """Engineer/programmer + QED-style acronyms: dual-metric WIN, C family=abbrev."""
    from shared.ledger import apply_ledger_lex, list_conventions, validate_ledger_metrics

    assert validate_ledger_metrics(strict=True) == []
    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    expected = {
        "c-qed": "QED",
        "c-lgtm": "LGTM",
        "c-sgtm": "SGTM",
        "c-ptal": "PTAL",
        "c-wdyt": "WDYT",
        "c-wfm": "WFM",
        "c-iirc": "IIRC",
        "c-tbd": "TBD",
        "c-tba": "TBA",
        "c-eta": "ETA",
        "c-faq": "FAQ",
        "c-rtfm": "RTFM",
        "c-dry": "DRY",
        "c-yagni": "YAGNI",
        "c-kiss": "KISS",
        "c-poc": "PoC",
        "c-mvp": "MVP",
        "c-eof": "EOF",
        "c-eol": "EOL",
        "c-nan": "NaN",
        "c-oom": "OOM",
        "c-npe": "NPE",
        "c-segfault": "segfault",
        "c-pr": "PR",
        "c-mr": "MR",
        "c-ci": "CI",
        "c-cd": "CD",
        "c-cicd": "CI/CD",
        "c-e2e": "E2E",
        "c-tdd": "TDD",
        "c-semver": "semver",
    }
    for cid, dst in expected.items():
        c = by_id[cid]
        assert c["to"] == dst, cid
        assert c["apply_layer"] == "C"
        assert c["family"] == "abbrev"
        assert c["abbrev_kind"] == "acronym"
        assert c["breakdown"] == "頭"
        m = c["metrics"]
        assert m["token"]["delta"] < 0 or (m["token"]["delta"] == 0 and m["bit"]["utf8"]["delta"] < 0), cid
        assert m["bit"]["utf8"]["delta"] < 0, cid
        assert m["token"]["sample_from"] == c["from"][0]

    # apply path (ledger)
    assert apply_ledger_lex("looks good to me") == "LGTM"
    assert apply_ledger_lex("proof of concept") == "PoC"
    assert apply_ledger_lex("quod erat demonstrandum") == "QED"
    assert apply_ledger_lex("pull request") == "PR"
    assert apply_ledger_lex("end of file") == "EOF"
    assert apply_ledger_lex("estimated time of arrival") == "ETA"
    # et al. path untouched by ETA (full phrase only)
    assert "etal" in apply_ledger_lex("smith and others")
    # iff still math-preferred via symbol-iff
    assert "⇔" in apply_ledger_lex("if and only if")
    assert apply_ledger_lex("iff") == "iff"  # bare iff ties (1→1): not a form

    # DEFAULT_MAP / Session compress
    s = _load("ShorthandSessionEdge.shorthand_session_edge")
    assert "LGTM" in s.compress("looks good to me")
    assert "PoC" in s.compress("proof of concept")
    assert "QED" in s.compress("quod erat demonstrandum")
    assert "DRY" in s.compress("do not repeat yourself")
    assert "YAGNI" in s.compress("you aren't gonna need it")
    assert "YAGNI" in s.compress("you are not going to need it")  # via u r alias after contraction
    assert "CI/CD" in s.compress("continuous integration and continuous delivery")
    assert "perconvo" in s.compress("per our conversation")
    assert "PoC" not in s.compress("per our conversation")


def test_path_unix_short_tranche():
    """Unix/path classic shorts (family=path): dual-metric WIN + meaning gates."""
    from shared.ledger import (
        BREAKDOWN_ALLOWED,
        apply_ledger_lex,
        list_conventions,
        validate_ledger_metrics,
    )

    assert validate_ledger_metrics(strict=True) == []
    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    expected = {
        "path-src": "src",
        "path-docs": "docs",
        "path-tmp": "tmp",
        "path-lib": "lib",
        "path-bin": "bin",
        "path-dist": "dist",
        "path-pkg": "pkg",
        "path-cfg": "cfg",
        "path-util": "util",
        "path-bak": "bak",
        "path-incl": "incl",
        "path-impl": "impl",
        "path-misc": "misc",
        "path-log": "log",
        "path-logs": "logs",
        "path-fmt": "fmt",
        "path-arg": "arg",
        "path-args": "args",
        "path-argv": "argv",
        "path-diff": "diff",
        "path-recv": "recv",
        "path-snd": "snd",
        "path-cc": "cc",
        "path-bcc": "bcc",
    }
    for cid, dst in expected.items():
        c = by_id[cid]
        assert c["to"] == dst, cid
        assert c["apply_layer"] == "C"
        assert c["family"] == "path"
        assert c["breakdown"] in BREAKDOWN_ALLOWED
        m = c["metrics"]
        assert m["token"]["delta"] < 0 or (m["token"]["delta"] == 0 and m["bit"]["utf8"]["delta"] < 0), cid
        assert m["bit"]["utf8"]["delta"] < 0, cid
        assert m["token"]["sample_from"] == c["from"][0]

    # etc. already folded
    assert "conj-etc" in by_id
    assert by_id["conj-etc"]["to"] == "etc."

    # apply + gates
    assert apply_ledger_lex("source directory") == "src"
    assert "source of truth" in apply_ledger_lex("source of truth")
    assert apply_ledger_lex("library directory") == "lib"
    assert "library of Congress" in apply_ledger_lex("library of Congress")
    assert apply_ledger_lex("temporary directory") == "tmp"
    assert "temporary measure" in apply_ledger_lex("temporary measure")
    assert apply_ledger_lex("documentation") == "documentation"  # pruned (o200k tie, no utf8 win? see LEDGER_PRUNED_O200K)
    assert apply_ledger_lex("documents") == "docs"
    assert apply_ledger_lex("configuration") == "cfg"
    assert apply_ledger_lex("format string") == "fmt"
    assert "format of" in apply_ledger_lex("format of the essay")
    assert apply_ledger_lex("argument") == "arg"
    assert apply_ledger_lex("arguments") == "args"
    assert apply_ledger_lex("command line arguments") == "argv"
    assert apply_ledger_lex("argument list") == "argv"
    assert "argument for peace" in apply_ledger_lex("argument for peace")
    assert apply_ledger_lex("difference file") == "diff"
    assert "make a difference" in apply_ledger_lex("make a difference")
    assert "different from" in apply_ledger_lex("different from X")
    assert apply_ledger_lex("receive buffer") == "recv"
    assert "receive an award" in apply_ledger_lex("receive an award")
    assert apply_ledger_lex("sending") == "snd"
    assert apply_ledger_lex("carbon copy") == "cc"
    assert apply_ledger_lex("blind carbon copy") == "bcc"

    # conf/utils/bare send not emitted as canonical to
    assert all(c.get("to") != "conf" for c in by_id.values() if str(c.get("id","")).startswith("path-"))
    assert by_id["path-util"]["to"] == "util"
    assert "send" not in [str(x).lower() for x in by_id["path-snd"]["from"]]


def test_music_term_abbrev_tranche():
    """Music chord/dynamics/score shorts (family=music): dual-metric WIN + gates."""
    from shared.ledger import (
        BREAKDOWN_ALLOWED,
        apply_ledger_lex,
        list_conventions,
        validate_ledger_metrics,
    )

    assert validate_ledger_metrics(strict=True) == []
    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    expected = {
        "music-aug": "aug",
        "music-dim": "dim",
        "music-sus": "sus",
        "music-sus4": "sus4",
        "music-sus2": "sus2",
        "music-add9": "add9",
        "music-maj": "maj",
        "music-maj7": "maj7",
        "music-min": "min",
        "music-min7": "min7",
        "music-ff": "ff",
        "music-pp": "pp",
        "music-mf": "mf",
        "music-mp": "mp",
        "music-sfz": "sfz",
        "music-cresc": "cresc",
        "music-rit": "rit",
        "music-pizz": "pizz",
        "music-arp": "arp",
    }
    for cid, dst in expected.items():
        c = by_id[cid]
        assert c["to"] == dst, cid
        assert c["apply_layer"] == "C"
        assert c["family"] == "music"
        assert c["breakdown"] in BREAKDOWN_ALLOWED
        m = c["metrics"]
        assert m["token"]["delta"] < 0 or (m["token"]["delta"] == 0 and m["bit"]["utf8"]["delta"] < 0), cid
        assert m["bit"]["utf8"]["delta"] < 0, cid
        assert m["token"]["sample_from"] == c["from"][0]

    # apply positives
    assert apply_ledger_lex("augmented triad") == "aug"
    assert apply_ledger_lex("diminished chord") == "dim"
    assert apply_ledger_lex("suspended chord") == "sus"
    assert apply_ledger_lex("suspended fourth") == "sus4"
    assert apply_ledger_lex("suspended second") == "sus2"
    assert apply_ledger_lex("added ninth") == "add9"
    assert apply_ledger_lex("major triad") == "maj"
    assert apply_ledger_lex("major seventh") == "maj7"
    assert apply_ledger_lex("minor chord") == "min"
    assert apply_ledger_lex("minor seventh") == "min7"
    assert apply_ledger_lex("fortissimo") == "ff"
    assert apply_ledger_lex("pianissimo") == "pp"
    assert apply_ledger_lex("mezzo forte") == "mf"
    assert apply_ledger_lex("mezzo piano") == "mp"
    assert apply_ledger_lex("sforzando") == "sfz"
    assert apply_ledger_lex("crescendo") == "cresc"
    assert apply_ledger_lex("ritardando") == "rit"
    assert apply_ledger_lex("pizzicato") == "pizz"
    assert apply_ledger_lex("arpeggio") == "arp"

    # everyday / non-music senses gated or never registered as from[]
    assert "augmented reality" in apply_ledger_lex("augmented reality headset")
    assert "diminished returns" in apply_ledger_lex("diminished returns on capital")
    assert "suspended sentence" in apply_ledger_lex("suspended sentence for theft")
    assert "suspicious" in apply_ledger_lex("that looks suspicious")
    assert "add a column" in apply_ledger_lex("add a column to the sheet")
    assert "added a new" in apply_ledger_lex("added a new feature")
    assert "major problem" in apply_ledger_lex("major problem ahead")
    assert "minor issue" in apply_ledger_lex("minor issue only")

    # collision / skip policy: diminuendo not folded to dim; no bare add emit
    assert "diminuendo" in apply_ledger_lex("play diminuendo here")
    assert all(c.get("to") != "add" for c in by_id.values() if str(c.get("id", "")).startswith("music-"))
    assert "music-accel" not in by_id and "music-gliss" not in by_id


def test_cmd_unix_shell_abbrev_tranche():
    """Unix/shell command shorts (family=cmd): dual-metric WIN + meaning gates."""
    from shared.ledger import (
        BREAKDOWN_ALLOWED,
        apply_ledger_lex,
        list_conventions,
        validate_ledger_metrics,
    )

    assert validate_ledger_metrics(strict=True) == []
    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    expected = {
        "cmd-mkdir": "mkdir",
        "cmd-rmdir": "rmdir",
        "cmd-rm": "rm",
        "cmd-ls": "ls",
        "cmd-cp": "cp",
        "cmd-mv": "mv",
        "cmd-cd": "cd",
        "cmd-pwd": "pwd",
        "cmd-cat": "cat",
        "cmd-touch": "touch",
        "cmd-ln": "ln",
        "cmd-symlink": "symlink",
        "cmd-chmod": "chmod",
        "cmd-chown": "chown",
        "cmd-grep": "grep",
        "cmd-ps": "ps",
        "cmd-kill": "kill",
        "cmd-df": "df",
        "cmd-du": "du",
        "cmd-man": "man",
        "cmd-ssh": "ssh",
        "cmd-sudo": "sudo",
    }
    for cid, dst in expected.items():
        c = by_id[cid]
        assert c["to"] == dst, cid
        assert c["apply_layer"] == "C"
        assert c["family"] == "cmd"
        assert c["breakdown"] in BREAKDOWN_ALLOWED
        m = c["metrics"]
        assert m["token"]["delta"] < 0 or (m["token"]["delta"] == 0 and m["bit"]["utf8"]["delta"] < 0), cid
        assert m["bit"]["utf8"]["delta"] < 0, cid
        assert m["token"]["sample_from"] == c["from"][0]

    # apply positives
    assert apply_ledger_lex("make directory") == "mkdir"
    assert apply_ledger_lex("make a directory") == "mkdir"
    assert apply_ledger_lex("remove directory") == "rmdir"
    assert apply_ledger_lex("remove file") == "rm"
    assert apply_ledger_lex("delete files") == "rm"
    assert apply_ledger_lex("list files") == "ls"
    assert apply_ledger_lex("list directory") == "ls"
    assert apply_ledger_lex("copy file") == "cp"
    assert apply_ledger_lex("move file") == "mv"
    assert apply_ledger_lex("rename file") == "mv"
    assert apply_ledger_lex("change directory") == "cd"
    assert apply_ledger_lex("print working directory") == "pwd"
    assert apply_ledger_lex("concatenate files") == "cat"
    assert apply_ledger_lex("create empty file") == "touch"
    assert apply_ledger_lex("hard link") == "ln"
    assert apply_ledger_lex("symbolic link") == "symlink"
    assert apply_ledger_lex("change permissions") == "chmod"
    assert apply_ledger_lex("change owner") == "chown"
    assert apply_ledger_lex("search in files") == "grep"
    assert apply_ledger_lex("process status") == "ps"
    assert apply_ledger_lex("kill process") == "kill"
    assert apply_ledger_lex("terminate process") == "kill"
    assert apply_ledger_lex("disk free") == "df"
    assert apply_ledger_lex("disk usage") == "du"
    assert apply_ledger_lex("manual page") == "man"
    assert apply_ledger_lex("man page") == "man"
    assert apply_ledger_lex("read the man page") == "read the man"
    assert apply_ledger_lex("secure shell") == "ssh"
    assert apply_ledger_lex("superuser do") == "sudo"
    assert apply_ledger_lex("run as root") == "sudo"

    # everyday / non-shell senses gated or never registered as from[]
    assert "remove from the list" in apply_ledger_lex("remove from the list")
    assert "delete the account" in apply_ledger_lex("delete the account")
    assert "list of reasons" in apply_ledger_lex("list of reasons")
    assert "to-do list" in apply_ledger_lex("to-do list")
    assert "waitlist" in apply_ledger_lex("waitlist")
    assert "copyright" in apply_ledger_lex("copyright notice")
    assert "copy of" in apply_ledger_lex("copy of the book")
    assert "on the move" in apply_ledger_lex("on the move again")
    assert "make a move" in apply_ledger_lex("make a move now")
    assert "change of mind" in apply_ledger_lex("change of mind")
    assert "get in touch" in apply_ledger_lex("get in touch soon")
    assert "due process" in apply_ledger_lex("due process clause")
    assert "kill someone" in apply_ledger_lex("kill someone")
    assert "manual labor" in apply_ledger_lex("manual labor")
    assert "a man walked" in apply_ledger_lex("a man walked by")

    # collision / skip policy: continuous delivery stays CD; no bare cat/which/find
    assert apply_ledger_lex("continuous delivery") == "CD"
    assert all(c.get("to") != "which" for c in by_id.values() if str(c.get("id", "")).startswith("cmd-"))
    assert "cmd-which" not in by_id and "cmd-find" not in by_id
    assert "cmd-whoami" not in by_id
    assert "cat" not in [str(x).lower() for x in by_id["cmd-cat"]["from"]]
    assert "soft link" in [str(x).lower() for x in by_id["cmd-symlink"]["from"]]  # alias ok


def test_light_review_kiss_nan_e2e_aka():
    """Light review: tighten over-broad acronyms; aka add; DEFAULT_MAP synced."""
    from shared.ledger import apply_ledger_lex, list_conventions

    by_id = {c["id"]: c for c in list_conventions(kind="lex")}

    kiss = by_id["c-kiss"]
    assert kiss["to"] == "KISS"
    assert "keep it simple, stupid" in kiss["from"]
    assert all(str(x).lower() != "keep it simple" for x in kiss["from"])
    assert apply_ledger_lex("keep it simple, stupid") == "KISS"
    assert apply_ledger_lex("keep it simple when teaching") == "keep it simple when teaching"

    nan = by_id["c-nan"]
    assert nan["to"] == "NaN"
    assert nan.get("skip_if_re")
    assert apply_ledger_lex("not a number") == "NaN"
    assert "NaN" not in apply_ledger_lex("not a number of people came")

    e2e = by_id["c-e2e"]
    assert e2e["to"] == "E2E"
    assert e2e.get("skip_if_re")
    assert apply_ledger_lex("end to end tests") == "E2E tests"
    assert "E2E" not in apply_ledger_lex("the end to end of the story")

    aka = by_id["c-aka"]
    assert aka["to"] == "aka"
    assert aka["family"] == "abbrev"
    assert aka["metrics"]["token"]["delta"] < 0
    assert apply_ledger_lex("also known as Bob") == "aka Bob"

    s = _load("ShorthandSessionEdge.shorthand_session_edge")
    assert "keep it simple" not in s.DEFAULT_MAP
    assert "not a number" not in s.DEFAULT_MAP
    assert "end to end" not in s.DEFAULT_MAP
    assert s.DEFAULT_MAP.get("also known as") == "aka"
    assert "KISS" in s.compress("keep it simple, stupid")
    assert "KISS" not in s.compress("keep it simple when teaching")
    assert "E2E" in s.compress("end to end tests")
    assert "E2E" not in s.compress("the end to end of the story")
    assert "aka" in s.compress("also known as Bob")


# ──── ledger_literal_replace ──────────────────────────────────────

"""shared.ledger: 規約の置換先はリテラル、that is 判定は ASCII のみの大小無視。"""


sys.path.insert(0, str(ROOT))


def _book(tmp_path: Path, src: str, to: str) -> Path:
    p = tmp_path / "conv.toon"
    p.write_text(
        G.json_structure().dump_toon(
            {"version": 1, "conventions": [
                {"id": "t", "kind": "lex", "apply_layer": "C", "from": [src], "to": to}
            ]}
        ),
        encoding="utf-8",
    )
    return p


@pytest.mark.parametrize("to", [r"C:\new\1x", r"\g<0>!", r"a\tb", "\\"])
def test_replace_src_literal(to: str) -> None:
    assert G._replace_src("see my path now", "my path", to) == f"see {to} now"


@pytest.mark.parametrize("to", [r"i\.e\.", r"\g<0>!"])
def test_appositive_that_is_literal(tmp_path: Path, to: str) -> None:
    out = G.apply_ledger_lex("the plan, that is, ours", _book(tmp_path, "that is", to))
    assert out == f"the plan, {to}, ours"


def test_appositive_ascii_only_case(tmp_path: Path) -> None:
    book = _book(tmp_path, "that is", "ie")
    assert G.apply_ledger_lex("the plan, THAT IS, ours", book) == "the plan, ie, ours"
    assert G.apply_ledger_lex("the plan, that ıs, ours", book) == "the plan, that ıs, ours"
    assert G.apply_ledger_lex("the plan, that iſ, ours", book) == "the plan, that iſ, ours"


# ──── lex_ascii_casefold ──────────────────────────────────────────

"""ASCII lexicon rows must not case-fold onto Turkish ı/İ or the Kelvin sign (U+212A)."""


def test_contractions():
    assert L.apply_en_contractions("İ wıll") == "İ wıll"
    assert L.apply_en_contractions("I WILL") != "I WILL"


def test_spelled_numbers():
    assert L.apply_spelled_numbers("fıve") == "fıve"
    assert L.apply_spelled_numbers("FIVE") == "5"


def test_fillers():
    assert L.strip_fillers("Kınd of, ok") == "Kınd of, ok"
    assert L.strip_fillers("Kind of, ok") == "ok"


def test_unique_readings_and_compact():
    kelvin_make = "ma\u212ae"
    assert L.apply_unique_readings(kelvin_make, compact=False) == kelvin_make
    assert L.apply_unique_compact("obtaın") == "obtaın"
    assert L.apply_unique_compact("OBTAIN") == "obt"


def test_etymon_align():
    assert L.apply_etymon_align("communıcatıon") == "communıcatıon"
    assert L.apply_etymon_align("COMMUNICATION") == "comm"


def test_ledger_word_present_and_replace():
    assert G._word_present("in my opınıon", "in my opinion") is False
    assert G._word_present("IN MY OPINION", "in my opinion") is True
    assert G._replace_src("in my opınıon", "in my opinion", "IMO") == "in my opınıon"
    assert G._replace_src("In My Opinion", "in my opinion", "IMO") == "IMO"


def test_ascii_case_pattern_keeps_unicode_folding_for_non_ascii_words():
    import re
    from shared.unicode_boundary import ascii_case_pattern

    assert re.fullmatch(ascii_case_pattern("été"), "ÉTÉ", re.I)
    assert not re.fullmatch(ascii_case_pattern("it"), "ıt", re.I)


# ──── nonascii_latin_boundary ─────────────────────────────────────

"""Non-ASCII Latin ledger/etymon sources must not fire inside a longer word."""


def _e(t: str) -> str:
    return G.apply_ledger_lex(t, apply_layer="E")


def test_ledger_nonascii_latin_src_word_edges():
    assert _e("für dich") == "for dich"
    assert _e("él come") == "he come"
    assert _e("tú y yo") == "U & I"
    # mid-word: dafür / draußen / aquél / virtú stay intact
    for t in ("Danke dafür", "wofür ist das", "wir sind draußen", "aquél día", "virtú", "fürs"):
        assert _e(t) == t
    # NFD trailing combining mark after the source (é = e + U+0301) is mid-word
    nfd = "für" + "\u0301"
    assert _e(nfd) == nfd
    # CJK sources keep plain-substring semantics
    assert _e("彼の本") == "he本"
    assert _e("外です") == "外です"


def test_nonascii_word_pattern_edges():
    from shared.unicode_boundary import nonascii_word_pattern as p
    assert p("彼の") == "彼の"
    assert p("für").startswith("(?<!") and "(?!" in p("für")
    assert p("°") == "°"


def test_ledger_word_present_and_collision():
    assert G._word_present("ok für dich", "für")
    assert not G._word_present("Danke dafür", "für")
    conv = {"ambiguity_sensitive": True}
    # dst still present as a whole word after removing src → keep original
    assert G._ambiguity_skip("für x for", "für", "for", conv, prefer_precision=False) is True
    assert G._ambiguity_skip("dafür x", "für", "for", conv, prefer_precision=False) is False
    # mid-word src (dafür) must not be stripped when probing the collision
    assert G._ambiguity_skip("dafür x", "für", "da", conv, prefer_precision=False) is False
    assert G._replace_src("dafür für", "für", "for") == "dafür for"


def test_etymon_nonascii_word_edges():
    assert L.apply_etymon_align("l'insécurité du réseau") == "l'insécurité du net"
    assert L.apply_etymon_align("les réseaux") == "les réseaux"
    assert L.apply_etymon_align("subversión") == "subversión"
    assert L.apply_etymon_align("la versión") == "la ver"
    assert L.apply_etymon_align("Sécurité ok") == "sec ok"
    assert L.apply_etymon_align("base de données") == "db"
    nfd_tail = "réseau" + "\u0301"
    assert L.apply_etymon_align(nfd_tail) == nfd_tail


@pytest.mark.parametrize("mark", ["\u0301", "\u1ab0", "\u1dc0", "\u20d0", "\ufe20", "\u093e", "\u20dd", "\U0001d165"])
def test_all_mark_categories_block_latin_edges(mark):
    assert unicodedata.category(mark).startswith("M")
    from shared.unicode_boundary import nonascii_word_pattern

    for text in ("für" + mark, mark + "für"):
        assert re.search(nonascii_word_pattern("für"), text) is None
    assert re.search(nonascii_word_pattern("für"), "「für」")
    assert re.search(nonascii_word_pattern("彼の"), "彼の本")
    assert re.search(nonascii_word_pattern("外"), "在外面")
    assert _e("für" + mark) == "für" + mark
    assert G._replace_src("für" + mark, "für", "for") == "für" + mark
    assert not G._word_present("für" + mark, "für")
    assert L.apply_etymon_align("réseau" + mark) == "réseau" + mark


def test_mark_pattern_matches_exactly_unicode_mark_categories():
    from shared.unicode_boundary import mark_pattern

    characters = "".join(map(chr, range(sys.maxunicode + 1)))
    expected = [c for c in characters if unicodedata.category(c).startswith("M")]
    assert re.findall(mark_pattern(), characters) == expected
