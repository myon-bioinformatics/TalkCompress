"""Read-only mapping ontology graph (docs/ontology/mapping-ontology.md)."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

from scripts import mapping_graph as mg  # noqa: E402
from scripts import roundtrip as rt  # noqa: E402


from shared import load_vendored


@pytest.fixture(scope="module")
def g():
    return mg.build()


def test_settings_read_without_import():
    s = mg.read_settings()
    assert s["ROUNDTRIP_ENFORCED_LANGS"] == frozenset({"nl"})
    assert ("pt", "foi") in s["ROUNDTRIP_REVERSED"]
    # virá re-enabled by the 3bot in-context round-trip (docs/reaudit_a_3bot_roundtrip_20261110.md)
    assert ("pt", "virá") not in s["ROUNDTRIP_REVERSED"]
    assert "i took" in s["ROUNDTRIP_REVERSED_SOURCES"]
    assert s["ROUNDTRIP_REVERSED_ANY_CANDIDATE_LANGS"] == frozenset({"it"})
    assert s["ROUNDTRIP_REVERSED_DROP_CANDIDATE_LANGS"] == frozenset({"es"})


def test_strategies_per_language(g):
    assert g.nodes["lang:it"]["reversal_strategy"] == "any_candidate_empties_cell"
    assert g.nodes["lang:es"]["reversal_strategy"] == "drop_candidate_before_ranking"
    assert g.nodes["lang:pt"]["reversal_strategy"] == "adopted_winner_only"
    assert g.nodes["lang:nl"]["roundtrip_enforced"] is True


def test_ids_are_stable_and_typed(g):
    assert g.nodes["form:pt:foi"]["type"] == "Form"
    assert mg.form_id("pt", "foi") == "form:" + rt.key("pt", "foi")
    for s, _, o in g.edges:
        assert s in g.nodes and o in g.nodes


def test_status_matches_roundtrip_and_no_record_is_untested(g):
    data = rt.load()
    for f in mg.adopted_forms(g).values():
        if f["status"] in ("untested", "not_applicable"):
            assert rt.key(f["lang"], f["form"]) not in data["records"]
        else:
            assert f["status"] == rt.status(data, f["lang"], f["form"])
    # no record is never counted as failed
    assert all(f["status"] != "never" for f in mg.adopted_forms(g).values() if f["lang"] == "de")


def test_summary_counts_cover_every_adopted_form(g):
    summary = mg.status_summary(g)
    assert sum(sum(c.values()) for c in summary.values()) == len(mg.adopted_forms(g))
    # 210 → 211: pt acharei passed the 2026-11-10 designed-context round-trip (9/9).
    # 211 → 210: ``this virá`` (follower of reversed ``virá``) is no longer adopted (#178).
    # 210 → 212: + que acha / que vem (que≡that re-score).
    # 212 → 213: this virá adopted again (its base virá re-enabled by #181).
    assert summary["pt"]["pass"] == 213


def test_reversal_is_linked_to_its_records(g):
    rev = g.nodes["rev:pt:foi"]
    assert rev["strategy"] == "adopted_winner_only"
    assert g.out("rev:pt:foi", "basedOn")
    assert all(g.nodes[r]["type"] == "RoundtripRecord" for r in g.out("rev:pt:foi", "basedOn"))
    assert "en:i took" in g.out("revsrc:i took", "keepsEnglish")


def test_no_reversed_form_is_still_adopted():
    assert mg.check(mg.build())["reversed_still_adopted"] == []


def test_parity_followers_of_reversed_base(g):
    rows = mg.parity_reversed(g)
    assert rows and all(g.nodes[r["id"]]["base_reversed"] for r in rows)
    # ``this virá`` was the only adopted one; its base virá is no longer reversed
    assert set() == {r["follower_form"] for r in rows if r["cell_status"] == "adopt"}
    assert "this virá" not in {r["follower_form"] for r in rows}


def test_source_query_lists_all_languages(g):
    rows = mg.by_source(g, "I will take")
    langs = {(r["role"], r["lang"], r["form"]) for r in rows}
    # #164 で tomaré の lang ラベルを es に直し、往復 0/9 の πάρω (el) を外した。
    assert ("adopted", "es", "tomaré") in langs and ("candidate", "pt", "tomarei") in langs
    assert ("not_registered", "el", "πάρω") in langs
    assert all(r["status"] in mg.STATUSES for r in rows)


def test_collisions_report(g):
    col = mg.collisions(g)
    assert set(col) == {"cross_language", "lang_label_mismatch", "multi_meaning", "tense_merge"}
    ids = {r["id"] for r in col["lang_label_mismatch"]}
    assert "adopt:el:tomaré:i will take" not in ids  # #164 で es に修正済み
    # vou sair (leave-fut-goingto-1s) is Portuguese: label fixed to pt, no mismatch left.
    assert "adopt:es:vou sair:i am going to leave" not in ids
    assert col["lang_label_mismatch"] == []
    # fiz no longer spans do-it:past (unregistered); do:past / do:perf is a tense merge.
    assert col["multi_meaning"] == []
    assert {"id": "form:pt:fiz", "meanings": ["do:past", "do:perf"]} in col["tense_merge"]


def test_cli_check_is_read_only(record_property):
    """Observe the actual mapping CLI without the provider's unrelated CLI entry."""
    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    entry = "scripts/mapping_graph.py"
    provider = "vendor/onto.py"
    files = (
        entry, "scripts/roundtrip.py", "scripts/tense_matrix.py",
        "shared/__init__.py", "vendor/cli_args.py", provider,
        "docs/tense_matrix_report.toon",
        "vendor/ironmate/ironlib/json_structure.py",
        *(p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "vendor/ironmate/toon_format").glob("*.py"))),
        *(f"SentenceCalibratedMosaic/fixtures/{name}.json"
          for name in (*mg.BANKS, "roundtrip")),
    )

    def snapshot(paths):
        return {name: (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
                for name, path in paths.items()}

    originals = {name: ROOT / name for name in files}
    before = snapshot(originals)

    def observe(workspace, paths):
        cwd = workspace / "別 作業"
        cwd.mkdir()
        staged = snapshot(paths)
        base = {k: v for k, v in os.environ.items()
                if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP"}}
        env = cli.build_env({"HOME": str(cwd), "USERPROFILE": str(cwd),
                             "XDG_CACHE_HOME": str(cwd / "cache")}, base=base)
        out = cli.run_command(
            cli.Command((sys.executable, "-I", "-S", "-B", "-X", "utf8",
                         str(paths[entry]), "--check", "--json")),
            cwd=cwd, env=env, timeout=60, max_output_bytes=1_000_000, check=True)
        assert out.executed and not out.timed_out and not out.output_limited
        res = json.loads(out.stdout)
        assert res["enforced_langs"] == ["nl"]
        assert res["edges"] > 0 and res["nodes"]
        assert snapshot(paths) == staged
        assert set(p for p in workspace.rglob("*") if p.is_file()) == set(paths.values())
        return json.dumps(res, sort_keys=True, ensure_ascii=False).encode("utf-8")

    # Change only the CLI main definition in the temporary copy; the public
    # CLI remains part of the canonical provider and must not be removed there.
    report = probe.relocation_probe(ROOT, {name: name for name in files},
                                    observe=observe, python_deletions={provider: ["main"]})
    record_property("onto_cli_removal", json.dumps(report, sort_keys=True))
    assert report["schema"] == "xprobe-deletion/1"
    assert report["candidate_attempted"] and report["status"] == "pass", report
    assert report["mutation_plan"]["contents_changed"] == 1
    assert report["baseline_sha256"] == report["candidate_sha256"]
    assert snapshot(originals) == before


def test_parity_order_puts_bases_first(g):
    order = mg.parity_order(g)
    pos = {n: i for i, n in enumerate(order)}
    for p in g.of_type("ParityFollow"):
        for base in g.out(p["id"], "followsVerbOf"):
            assert pos[base] < pos[p["id"]]
        for derived in g.out(p["id"], "derivesForm"):
            assert pos[p["id"]] < pos[derived]


def test_parity_cycle_is_a_graph_error():
    h = mg.Graph()
    h.add("form:pt:x", "Form")
    h.add("parity:a", "ParityFollow")
    h.link("parity:a", "followsVerbOf", "form:pt:x")
    h.link("parity:a", "derivesForm", "form:pt:x")
    with pytest.raises(mg.GraphError, match="cycle"):
        mg.parity_order(h)
