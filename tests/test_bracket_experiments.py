"""括弧表記の opt-in 実験（talklib/bracket_chunk.py / bracket_roles.py）。

- bracket_chunk: Opt-in bracket-chunk experiment (talklib/bracket_chunk.py).
- bracket_roles: Role-differentiated bracket experiment (talklib/bracket_roles.py).
"""

from __future__ import annotations

import unicodedata
import sys
from pathlib import Path

from talklib import bracket_chunk as bc, bracket_roles as br
from talklib import corpus as text_corpus

import pytest

from shared import load_vendored

run_cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py").run_cli


# ──── bracket_chunk ───────────────────────────────────────────────

"""Opt-in bracket-chunk experiment (talklib/bracket_chunk.py)."""


ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests/fixtures/pd_corpus"
CORPUS_ARGS = ["--corpus", str(CORPUS)]


def test_canonical_imports_do_not_register_legacy_names():
    assert br.bc is bc
    result = run_cli(
        "-c",
         "import sys; from talklib import bracket_chunk, bracket_roles; "
         "assert bracket_roles.bc is bracket_chunk; "
         "assert 'bracket_chunk' not in sys.modules; "
         "assert 'bracket_roles' not in sys.modules; "
         "assert 'scripts.bracket_chunk' not in sys.modules; "
         "assert 'scripts.bracket_roles' not in sys.modules",
        python_options=("-S",), cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr


def test_wrap_forms():
    s = "in possession of good fortune, must"
    assert bc.wrap(s, "()") == "in(possession) of(good fortune), must"
    assert bc.wrap(s, "[]", "space") == "in [possession] of [good fortune], must"
    assert bc.wrap("go to the store.", "「」", "keep", True) == "go to「store」."
    assert bc.wrap("go to the store.", "()", "none", True) == "go to store."
    assert bc.wrap("go to the store.", "()") == "go to(the store)."


def test_wrap_rejects_unknown_form():
    with pytest.raises(ValueError):
        bc.wrap("x", "()", "bogus")


def test_chunks_stop_and_skip():
    assert bc.chunks("said to him one day") == []
    assert bc.chunks("for Mrs. Long") == []
    assert bc.chunks("of ça truth") == []
    assert bc.chunks("of fooça") == []
    assert bc.chunks("of a b c d e") == []
    assert [c[3] for c in bc.chunks("of a b c, x")] == ["a b c"]
    assert [c[3] for c in bc.chunks("in want of wife")] == ["want", "wife"]
    assert bc.chunks("of") == [] and bc.chunks("") == []


def test_measure_and_corpus():
    texts = {"x.txt": "go to the store."}
    res = bc.measure(texts, lambda t: t.replace(" the", ""), len)
    rows = res["rows"]
    assert rows["comp:base"]["tokens"] == len("go to store.")
    assert rows["comp:keep()"]["tokens"] == len("go to(store).")
    assert rows["raw:keep「」"]["bytes"] == len("go to「store」.".encode())
    assert res["chunks_comp"] == 1 and res["chunks_raw"] == 1
    assert res["merge"]["()"] == {"extra_tokens": 3, "samples": 3}
    corpus = text_corpus.load_text_corpus(CORPUS)
    assert len(corpus) >= 40


def test_main_runs(capsys):
    pytest.importorskip("tiktoken")
    assert bc.main(CORPUS_ARGS) == 0
    assert "comp:base" in capsys.readouterr().out
    assert bc.main([*CORPUS_ARGS, "--json"]) == 0
    assert '"rows"' in capsys.readouterr().out


@pytest.mark.parametrize(
    "src",
    ["in Zu\u0308rich", "to the cafe\u0301", "of Malmo\u0308 now", "for nin\u0303o", "in Cre\u0300me", "of Sa\u0303o Paulo"],
)
def test_nfd_accents_not_split(src):
    import unicodedata

    nfc = unicodedata.normalize("NFC", src)
    out = bc.wrap(src, "()")
    assert out == bc.wrap(nfc, "()") and unicodedata.is_normalized("NFC", out)
    assert all(not unicodedata.combining(out[e]) for _p, _s, e, _i in bc.chunks(src) if e < len(out))
    assert bc.chunks("in Zu\u0308rich") == [] and bc.chunks("to cafe\u0301") == []
    assert bc.wrap("in Zu\u0308rich", "()") == "in Zürich"
    assert bc.wrap("in Gödel", "()") == "in Gödel" and bc.wrap("in café", "()") == "in café"


def test_chunk_boundaries():
    assert bc.chunks("of a b c d, x") == []
    assert [c[3] for c in bc.chunks("of a b c, x")] == ["a b c"]
    assert [c[3] for c in bc.chunks("for Paris.")] == ["Paris"]
    assert bc.chunks("for Mrs.") == [] and bc.chunks("for Dr.") == []
    assert [c[3] for c in bc.chunks("for paris.")] == ["paris"]
    assert bc.wrap("of a  b", "()") == "of(a)  b"


# ──── bracket_roles ───────────────────────────────────────────────

"""Role-differentiated bracket experiment (talklib/bracket_roles.py)."""


S = "in possession of good fortune, for Paris, must"


@pytest.mark.parametrize(
    ("variant", "out"),
    [
        ("P1", "in(possession) of(good fortune), for(Paris), must"),
        ("P1m", "in possession of(good fortune), for Paris, must"),
        ("P2", "in(possession) of({good fortune}), for(Paris), must"),
        ("P3«»", "in«possession» of«good fortune», for«Paris», must"),
        ("P3‹›", "in‹possession› of‹good fortune›, for‹Paris›, must"),
        ("P3«»m", "in possession of«good fortune», for Paris, must"),
        ("P3‹›m", "in possession of‹good fortune›, for Paris, must"),
    ],
)
def test_variants(variant, out):
    assert br.apply(S, variant) == out


def test_quotes():
    assert br.apply('he said “go now” and "stay"', "Q「」") == "he said 「go now」 and 「stay」"
    assert br.apply("he said “go”", 'Q""') == 'he said "go"'


@pytest.mark.parametrize("variant", ("P9", "Qxx", "P1x", ""))
@pytest.mark.parametrize("src", ("in good fortune", "東京", ""))
def test_unknown_variant_is_rejected_independent_of_chunks(variant, src):
    with pytest.raises(ValueError, match="unknown variant"):
        br.apply(src, variant)


@pytest.mark.parametrize("variant", ("P1", "P1m", "P2", "P3«»", "P3‹›", "P3«»m", "P3‹›m", "Q「」", 'Q""'))
@pytest.mark.parametrize("src, expected", (("", ""), ("東京", "東京"), ("cafe\u0301", "café")))
def test_valid_variant_preserves_text_without_matches(variant, src, expected):
    assert br.apply(src, variant) == expected


def test_nfc_safe():
    src = "in Zu\u0308rich for Paris, now"
    out = br.apply(src, "P1")
    assert out == "in Zürich for(Paris), now" and unicodedata.is_normalized("NFC", out)
    assert br.apply("in cafe\u0301 x", "P3«»") == "in café x"


def test_measure_and_main(capsys):
    rows = br.measure({"x.txt": "go to the store."}, lambda t: t.replace(" the", ""), len)
    assert rows["A"] == {"tokens": len("go to store."), "bytes": len("go to store.")}
    assert rows["P1"]["tokens"] == len("go to(store).")
    assert rows["P3«»"]["bytes"] == len("go to«store».".encode())
    assert rows["P1m"] == rows["A"]
    pytest.importorskip("tiktoken")
    assert br.main(CORPUS_ARGS) == 0 and "P2:" in capsys.readouterr().out
    assert br.main([*CORPUS_ARGS, "--json"]) == 0 and '"A"' in capsys.readouterr().out


def test_noun_and_quote_experiments_share_canonical_morpho():
    from MorphoGrammarMinimal import morpho_grammar_minimal as morpho
    from scripts import noun_case, quote_roundtrip

    assert noun_case.morpho is quote_roundtrip.morpho is morpho
    assert bc.text_corpus is br.text_corpus is noun_case.text_corpus is quote_roundtrip.text_corpus is text_corpus
    assert not hasattr(bc, "load_corpus") and not hasattr(noun_case, "load_corpus")
    result = run_cli(
        "-c",
         "import sys; from scripts import noun_case, quote_roundtrip; "
         "assert noun_case.morpho is quote_roundtrip.morpho; "
         "assert 'morpho_grammar_minimal' not in sys.modules; "
         "assert 'noun_case' not in sys.modules and 'quote_roundtrip' not in sys.modules",
        python_options=("-S",), cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr


def test_explicit_corpus_outside_checkout(tmp_path, monkeypatch):
    corpus = tmp_path / "日本語 corpus"
    corpus.mkdir()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="empty corpus"):
        text_corpus.load_text_corpus(corpus)
    with pytest.raises(FileNotFoundError):
        text_corpus.load_text_corpus(tmp_path / "missing")
    (corpus / "sample.txt").write_text("go to the store.", encoding="utf-8")
    assert text_corpus.load_text_corpus(corpus) == {"sample.txt": "go to the store."}
    assert bc.wrap("go to the store.", "()") == "go to(the store)."
    assert br.apply("in good fortune", "P1") == "in(good fortune)"


def test_corpus_rejects_duplicate_basenames_and_invalid_utf8(tmp_path):
    (tmp_path / "sample.txt").write_text("東京 café", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "sample.txt").write_text("別の文", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate corpus basename"):
        text_corpus.load_text_corpus(tmp_path)
    (nested / "sample.txt").unlink()
    (nested / "invalid.txt").write_bytes(b"\xff")
    with pytest.raises(UnicodeDecodeError):
        text_corpus.load_text_corpus(tmp_path)


def test_old_bracket_entry_files_are_removed():
    assert (ROOT / "talklib/bracket_chunk.py").is_file()
    assert (ROOT / "talklib/bracket_roles.py").is_file()
    for name in ("bracket_chunk.py", "bracket_roles.py"):
        old = ROOT / "scripts" / name
        assert not old.exists() and not old.is_symlink(), old


def _bracket_relocation_cases():
    from shared import load_vendored

    xp = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    plan = xp.relocation_factor_cases(
        ["package", "module", "function", "asset"], seed=42, max_order=4, combination_count=11)
    assert plan["all_candidates_selected"]
    assert plan["candidate_total"] == plan["selected_count"] == 15
    return [
        pytest.param(tuple(case["factors"]), id=case["id"]) for case in plan["cases"]
    ] + [
        pytest.param((), id="root-only"),
        pytest.param(("local",), id="local"),
        pytest.param(("stale-reference",), id="stale-reference"),
    ] + [
        pytest.param(tuple(case["factors"]), id=case["id"])
        for case in xp.relocation_factor_cases(
            ["delete-noun", "delete-quote"], seed=42, max_order=2, combination_count=1)["cases"]
    ] + [
        pytest.param(("delete-asset",), id="delete-asset"),
        pytest.param(("delete-import-bc",), id="delete-import-bc"),
        pytest.param(("delete-import-corpus",), id="delete-import-corpus"),
        pytest.param(("delete-noun", "delete-quote", "delete-import-bc"), id="delete-siblings-and-import"),
    ]


@pytest.fixture(scope="module")
def bracket_relocation_batch(selected_relocation_parameters):
    """Run selected factor cases using one deterministic baseline per source set."""
    from functools import partial
    import os
    from shared import load_vendored

    xp = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    provider = "talklib/bracket_chunk.py"
    consumer = "talklib/bracket_roles.py"
    corpus_provider = "talklib/corpus.py"
    asset = "tests/fixtures/pd_corpus/nasa-apollo-11-transcript.txt"

    def plan(factors):
        files = {provider: provider, consumer: consumer, corpus_provider: corpus_provider, asset: asset}
        options = {}
        removal_targets = {
            "delete-noun": "scripts/noun_case.py",
            "delete-quote": "scripts/quote_roundtrip.py",
            "delete-asset": asset,
        }
        deleted = [removal_targets[factor] for factor in factors if factor in removal_targets]
        if deleted:
            # Both sibling experiments are live elsewhere, not dependencies of
            # this pure bracket measurement. Include them in the baseline and
            # remove only the declared subset from the candidate workspace.
            files.update({path: path for path in removal_targets.values()})
            options["delete_files"] = deleted
        removed_imports = {"delete-import-bc": "bc", "delete-import-corpus": "text_corpus"}
        bindings = [binding for factor, binding in removed_imports.items() if factor in factors]
        if bindings:
            options["python_import_deletions"] = {consumer: bindings}
        if "package" in factors:
            files = {name: name.replace("talklib/", "probe_pkg/") for name in files}
        if "asset" in factors:
            # Preserve the corpus document identity (basename), but relocate its directory.
            files[asset] = "別の corpus/inputs/" + Path(asset).name
        if "module" in factors:
            files[provider] = files[provider].replace("bracket_chunk.py", "probe_chunk.py")
            options["python_renames"] = {consumer: {"bracket_chunk": "probe_chunk"}}
        if "function" in factors or "stale-reference" in factors:
            rules = options.setdefault("python_renames", {})
            rules[provider] = {"chunks": "probe_chunks"}
            if "stale-reference" not in factors:
                rules.setdefault(consumer, {})["chunks"] = "probe_chunks"
        if "local" in factors:
            options["python_renames"] = {consumer: {"multi": "probe_multi"}}
            options["python_rename_scopes"] = {consumer: "_fmt"}
        return files, options, deleted, bindings

    # Resolve only the declared entry and provider, not the original checkout.
    # The relative import inside bracket_roles is exercised without patching it.
    code = """
import importlib, json, pathlib, sys
root, entry, provider, corpus_provider, asset = map(pathlib.Path, sys.argv[1:])
sys.path.insert(0, str(root))
module = ".".join(entry.relative_to(root).with_suffix("").parts)
roles = importlib.import_module(module)
assert pathlib.Path(roles.__file__).resolve() == entry.resolve()
sample = "in possession of good fortune, for Paris, must"
try:
    observed = roles.apply(sample, "P2")
except NameError as exc:
    if exc.name != "bc" or hasattr(roles, "bc"):
        raise
    print("missing-declared-import:bc")
    raise SystemExit(5)
except AttributeError as exc:
    # Only this exact internal stale-reference fault counts as detected.
    # A broken import, timeout, assertion or unrelated AttributeError does not.
    if exc.name != "chunks" or exc.obj is not roles.bc or not hasattr(roles.bc, "probe_chunks"):
        raise
    print("stale-provider-reference:chunks")
    raise SystemExit(3)
assert pathlib.Path(roles.bc.__file__).resolve() == provider.resolve()
assert observed == "in(possession) of({good fortune}), for(Paris), must"
assert roles.apply("in Zu\\u0308rich for Paris, now", "P1") == "in Zürich for(Paris), now"
try:
    corpus = roles.text_corpus.load_text_corpus(asset.parent)
except AttributeError as exc:
    if exc.name != "text_corpus" or exc.obj is not roles:
        raise
    print("missing-declared-import:text_corpus")
    raise SystemExit(5)
except FileNotFoundError as exc:
    if asset.exists() or exc.args != (asset.parent,):
        raise
    print("missing-declared-corpus")
    raise SystemExit(4)
assert pathlib.Path(roles.text_corpus.__file__).resolve() == corpus_provider.resolve()
assert roles.bc.text_corpus is roles.text_corpus
assert corpus == {asset.name: asset.read_text(encoding="utf-8")}
rows = roles.measure(corpus, lambda s: s, len)
print(json.dumps({"rows": rows, "corpus": corpus}, sort_keys=True, ensure_ascii=True))
"""

    def observe(workspace, placements, *, codes, allowed_codes):
        cwd = workspace / "empty"
        cwd.mkdir()
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
        result = cli.run_command_bytes(
            cli.Command((sys.executable, "-I", "-S", "-B", "-c", code,
                         str(workspace), str(placements[consumer]), str(placements[provider]),
                         str(placements[corpus_provider]), str(placements.get(asset, workspace / asset)))),
            cwd=cwd, env=cli.build_env(env, inherit=False), stdin=b"",
            timeout=15, max_output_bytes=64 * 1024,
            allowed_codes=allowed_codes,
        )
        codes.append(result.returncode)
        if result.returncode == 3 and result.stdout != b"stale-provider-reference:chunks\n":
            raise RuntimeError("unexpected stale-reference receipt")
        if result.returncode == 4 and result.stdout != b"missing-declared-corpus\n":
            raise RuntimeError("unexpected corpus-removal receipt")
        if result.returncode == 5 and result.stdout not in (
                b"missing-declared-import:bc\n", b"missing-declared-import:text_corpus\n"):
            raise RuntimeError("unexpected import-removal receipt")
        return result.stdout

    cases = selected_relocation_parameters("test_relocation_bracket_dependency", "factors")
    plans = [plan(factors) for factors in cases]
    before = {name: (ROOT / name).read_bytes() for files, _, _, _ in plans for name in files}
    baseline_codes = []
    candidate_codes = [[] for _ in cases]
    trials = [{"files": files, **options,
               "observe_candidate": partial(observe, codes=codes, allowed_codes=(0, 3, 4, 5))}
              for (files, options, _, _), codes in zip(plans, candidate_codes, strict=True)]
    reports = xp.relocation_probe_batch(
        ROOT, trials, observe=partial(observe, codes=baseline_codes, allowed_codes=(0,)))
    assert len(reports) == len(cases)
    assert baseline_codes == [0] * len({tuple(files) for files, _, _, _ in plans})
    assert sum(not report["baseline_reused"] for report in reports) == len(baseline_codes)
    assert before == {name: (ROOT / name).read_bytes() for name in before}
    return {factors: (plan, report, codes) for factors, plan, report, codes
            in zip(cases, plans, reports, candidate_codes, strict=True)}


@pytest.mark.parametrize("factors", _bracket_relocation_cases())
def test_relocation_bracket_dependency(factors, record_property, bracket_relocation_batch):
    import json

    (_, _, deleted, bindings), report, candidate_codes = bracket_relocation_batch[factors]
    consumer = "talklib/bracket_roles.py"
    record_property("relocation_report", json.dumps(report, sort_keys=True))
    record_property("relocation_factors", json.dumps(list(factors)))
    record_property("relocation_exit_codes", json.dumps(([0] if not report["baseline_reused"] else []) + candidate_codes))
    expected_code = (5 if bindings else 4 if "delete-asset" in factors else
                     3 if "stale-reference" in factors else 0)
    assert candidate_codes == [expected_code], report
    # A package move changes the three module paths. Scoped local renames and
    # the deliberately uncoordinated fault remain isolated from global renames.
    paths = (3 if "package" in factors else int("module" in factors)) + int("asset" in factors)
    contents = (2 if "function" in factors else
                int(bool(bindings) or any(name in factors for name in ("module", "local", "stale-reference"))))
    assert report["baseline_sha256"], report
    assert report["candidate_attempted"] is True, report
    assert report["mutation_plan"] == {
        "workspace_root_changed": True,
        "relative_paths_changed": paths,
        "contents_changed": contents,
        "files_removed": len(deleted),
    }, report
    if deleted or bindings:
        assert report["schema"] == "xprobe-deletion/1", report
        assert report["deleted_files"] == sorted(deleted), report
        assert report["error_type"] is None, report
        if bindings:
            from hashlib import sha256

            assert report["deleted_imports"] == {consumer: sorted(bindings)}, report
            assert report["status"] == "output_changed", report
            receipt = f"missing-declared-import:{bindings[0]}\n".encode("ascii")
            assert report["candidate_sha256"] == sha256(receipt).hexdigest(), report
        elif "delete-asset" in factors:
            from hashlib import sha256

            assert report["status"] == "output_changed", report
            assert report["candidate_sha256"] == sha256(b"missing-declared-corpus\n").hexdigest(), report
        else:
            assert report["status"] == "pass", report
            assert report["candidate_sha256"] == report["baseline_sha256"], report
    elif "stale-reference" in factors:
        from hashlib import sha256

        assert report["status"] == "output_changed", report
        assert report["error_type"] is None, report
        assert report["relocated_sha256"] == sha256(b"stale-provider-reference:chunks\n").hexdigest(), report
    else:
        assert report["status"] == "pass", report
        assert report["baseline_sha256"] == report["relocated_sha256"], report


def test_relocation_rejects_compiler_invalid_real_bracket_local_before_observation():
    """A malformed plan is not a coupling result, even for actual provider code."""
    from shared import load_vendored

    xp = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    source = "talklib/bracket_roles.py"
    before = (ROOT / source).read_bytes()
    observations = []

    def observe(workspace, placements):
        observations.append(workspace)
        return placements[source].read_bytes()

    with pytest.raises(ValueError, match="rename candidate does not compile"):
        xp.relocation_probe(
            ROOT, {source: source}, observe=observe,
            python_renames={source: {"multi": "__debug__"}},
            python_rename_scopes={source: "_fmt"},
        )
    assert not observations
    assert (ROOT / source).read_bytes() == before


def test_relocation_bracket_dependency_rejects_invalid_deletion(tmp_path):
    """The synchronized probe must reject a plan before collecting any CLI evidence."""
    from shared import load_vendored

    xp = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    # Controlled fixture: a string after a single import is not a docstring.
    # Removing the import must not turn it into one.
    source = tmp_path / "entry.py"
    original = b'import os\n"ordinary string"\n'
    source.write_bytes(original)
    observed = []

    def observe(workspace, placements):
        observed.append(workspace)
        return placements["entry.py"].read_bytes()

    with pytest.raises(ValueError, match="deletion changes module docstring"):
        xp.relocation_probe(
            tmp_path, {"entry.py": "entry.py"}, observe=observe,
            python_import_deletions={"entry.py": ["os"]},
        )
    assert observed == []
    assert source.read_bytes() == original



@pytest.fixture(scope="module")
def bracket_cli_relocation_batch(selected_relocation_parameters):
    """Exercise lazy CLI imports using one baseline for the selected cases."""
    from functools import partial
    import os
    from shared import load_vendored

    xp = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    asset = "tests/fixtures/pd_corpus/nasa-apollo-11-transcript.txt"
    paths = (
        "talklib/bracket_chunk.py", "talklib/bracket_roles.py",
        "talklib/corpus.py", "talklib/tokenizer.py",
        "MorphoGrammarMinimal/morpho_grammar_minimal.py", "shared/__init__.py",
        "shared/romance_gate.py", "shared/unicode_boundary.py", "shared/lex_policy.py",
        asset,
    )
    tokenizer_source = "talklib/tokenizer.py"
    code = """
import contextlib, importlib, io, json, pathlib, sys
from unittest.mock import patch
root, package_dir, asset = map(pathlib.Path, sys.argv[1:])
sys.path.insert(0, str(root))
package = package_dir.name
chunk = importlib.import_module(package + ".bracket_chunk")
roles = importlib.import_module(package + ".bracket_roles")
assert pathlib.Path(chunk.__file__).resolve() == package_dir / "bracket_chunk.py"
assert pathlib.Path(roles.__file__).resolve() == package_dir / "bracket_roles.py"
assert roles.bc is chunk
# Unlike the pure-function observer, both real entry points require this
# lazy provider. Absence must be witnessed at main(), not by a setup import.
if not (package_dir / "tokenizer.py").is_file():
    assert package + ".tokenizer" not in sys.modules
    for entry in (chunk, roles):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                entry.main(["--corpus", str(asset.parent), "--json"])
            except ImportError as exc:
                assert exc.name in (package, package + ".tokenizer"), exc
                assert "tokenizer" in str(exc), exc
            else:
                raise AssertionError("missing lazy tokenizer was not detected")
        assert out.getvalue() == ""
        assert package + ".tokenizer" not in sys.modules
    print("missing-declared-cli-tokenizer:bracket_chunk,bracket_roles")
    raise SystemExit(6)
tokenizer = importlib.import_module(package + ".tokenizer")
assert pathlib.Path(tokenizer.__file__).resolve() == package_dir / "tokenizer.py"
outputs = []
# Use an explicit synthetic byte counter: this is a routing/relocation
# regression, not a real tokenizer measurement. No model downloads.
with patch.object(tokenizer, "tiktoken_counter", return_value=lambda s: len(s.encode("utf-8"))) as counter:
    for entry in (chunk, roles):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert entry.main(["--corpus", str(asset.parent), "--json"]) == 0
        outputs.append(json.loads(out.getvalue()))
    assert counter.call_count == 2
    assert all(call.args == ("o200k_base",) and call.kwargs == {"leading_space": False}
               for call in counter.call_args_list)
from MorphoGrammarMinimal import morpho_grammar_minimal as mz
assert pathlib.Path(mz.__file__).resolve() == root / "MorphoGrammarMinimal/morpho_grammar_minimal.py"
assert outputs[0]["rows"]["raw:base"]["bytes"] == len(asset.read_text(encoding="utf-8").encode("utf-8"))
assert outputs[0]["rows"]["comp:base"] == outputs[1]["A"]
if package != "talklib":
    assert not any(name == "talklib" or name.startswith("talklib.") for name in sys.modules)
print(json.dumps(outputs, sort_keys=True, ensure_ascii=True))
"""
    missing_receipt = b"missing-declared-cli-tokenizer:bracket_chunk,bracket_roles\n"

    def observe(workspace, placements, *, codes, observations, allowed_codes):
        cwd = workspace / "empty"
        cwd.mkdir()
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
        result = cli.run_command_bytes(
            cli.Command((sys.executable, "-I", "-S", "-B", "-c", code, str(workspace),
                         str(placements["talklib/bracket_chunk.py"].parent), str(placements[asset]))),
            cwd=cwd, env=cli.build_env(env, inherit=False), stdin=b"",
            timeout=30, max_output_bytes=64 * 1024,
            allowed_codes=allowed_codes,
        )
        codes.append(result.returncode)
        if result.returncode == 6 and result.stdout != missing_receipt:
            raise RuntimeError("unexpected lazy-provider removal receipt")
        observations.append(result.stdout)
        return result.stdout

    cases = selected_relocation_parameters("test_relocation_bracket_dependency_cli", "delete_tokenizer")
    baseline_outputs, baseline_codes = [], []
    candidate_outputs = [[] for _ in cases]
    candidate_codes = [[] for _ in cases]
    trials = [
        {"files": {path: path if delete else path.replace("talklib/", "probe_pkg/")
                   for path in paths},
         **({"delete_files": [tokenizer_source]} if delete else {}),
         "observe_candidate": partial(observe, codes=codes, observations=outputs, allowed_codes=(0, 6))}
        for delete, codes, outputs in zip(cases, candidate_codes, candidate_outputs, strict=True)
    ]
    before = {name: (ROOT / name).read_bytes() for name in paths}
    reports = xp.relocation_probe_batch(
        ROOT, trials,
        observe=partial(observe, codes=baseline_codes, observations=baseline_outputs, allowed_codes=(0,)))
    assert baseline_codes == [0] and len(baseline_outputs) == 1
    assert [report["baseline_reused"] for report in reports] == [False] + [True] * (len(cases) - 1)
    assert before == {name: (ROOT / name).read_bytes() for name in paths}
    return {delete: (report, codes, baseline_outputs + outputs)
            for delete, report, codes, outputs in zip(cases, reports, candidate_codes, candidate_outputs, strict=True)}


@pytest.mark.parametrize("delete_tokenizer", [False, True], ids=["package", "delete-tokenizer"])
def test_relocation_bracket_dependency_cli(delete_tokenizer, record_property, bracket_cli_relocation_batch):
    import json

    report, codes, observations = bracket_cli_relocation_batch[delete_tokenizer]
    tokenizer_source = "talklib/tokenizer.py"
    missing_receipt = b"missing-declared-cli-tokenizer:bracket_chunk,bracket_roles\n"
    record_property("relocation_report", json.dumps(report, sort_keys=True))
    record_property("measurement_policy", "synthetic UTF-8 byte counter, not measured tokens")
    record_property("relocation_exit_codes", json.dumps(([0] if not report["baseline_reused"] else []) + codes))
    assert codes == [6 if delete_tokenizer else 0], report
    assert report["candidate_attempted"] is True, report
    assert report["error_type"] is None, report
    assert report["mutation_plan"] == {
        "workspace_root_changed": True, "relative_paths_changed": 0 if delete_tokenizer else 4,
        "contents_changed": 0, "files_removed": int(delete_tokenizer),
    }, report
    assert len(observations) == 2
    if delete_tokenizer:
        from hashlib import sha256

        assert report["schema"] == "xprobe-deletion/1", report
        assert report["deleted_files"] == [tokenizer_source], report
        assert report["status"] == "output_changed", report
        assert observations[1] == missing_receipt
        assert report["candidate_sha256"] == sha256(missing_receipt).hexdigest(), report
        assert report["baseline_sha256"] != report["candidate_sha256"], report
    else:
        assert report["schema"] == "xprobe-relocation/1", report
        assert report["status"] == "pass", report
        assert observations[0] == observations[1]
        assert report["baseline_sha256"] == report["relocated_sha256"], report
