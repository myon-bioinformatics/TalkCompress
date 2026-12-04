"""Shared multilingual archive fetcher and both frozen corpus profiles."""

from __future__ import annotations

from pathlib import Path
from scripts import corpus_manifest as cm
from scripts import fetch_multilingual_corpus as corpus
import hashlib
import io
import json
import re

import pytest


# ──── corpus_lowres ───────────────────────────────────────────────

"""Script-specific checks for the low-resource profile.

File/manifest consistency (sha256, counts, bytes, o200k, licences, sizes) is
covered by tests/test_corpus_manifest.py; this file only checks what that
generic validator cannot see.
"""


ROOT = Path(__file__).resolve().parents[1]


LICENSES = ROOT / "tests" / "fixtures" / "corpus" / "LICENSES-lowres.md"


def _license_table() -> dict[str, str]:
    """Parse the 取得元 table of LICENSES-lowres.md into {url: sha256}."""
    rows = {}
    for line in LICENSES.read_text(encoding="utf-8").splitlines():
        m = re.fullmatch(r"\| [^|]+ \| (https://\S+) \| `([0-9a-f]{64})` \|", line)
        if m:
            rows[m.group(1)] = m.group(2)
    return rows


def test_license_table_matches_script_pins_exactly():
    expected = {corpus.FLORES_URL: corpus.FLORES_SHA256}
    expected.update({corpus.TATOEBA_URL.format(code=corpus.TATOEBA[lang][0]): corpus.TATOEBA[lang][1]
                     for lang in corpus.PROFILES['lowres']})
    assert _license_table() == expected
    assert set(corpus.TATOEBA) == set(corpus.FLORES) == set(sum(corpus.PROFILES.values(), ()))


def test_fetch_rejects_sha256_mismatch(tmp_path):
    (tmp_path / ("0" * 64)).write_bytes(b"tampered")
    with pytest.raises(SystemExit, match="sha256 mismatch"):
        corpus.fetch("https://example.invalid/x", "0" * 64, tmp_path)


def test_opus_codes_are_registered_as_iso639_1():
    assert corpus.tatoeba_source("fa").endswith(", pes)")
    assert corpus.tatoeba_source("sw").endswith(", swh)")


def test_long_join_adds_exactly_one_space_per_boundary():
    sents = ["ประโยคแรก ", "ประโยคสอง", "อีกเรื่อง"]
    medium, long = corpus.build_flores("th", _members(corpus.FLORES["th"], sents, ["u1", "u1", "u2"]))
    assert [r["text"] for r in long[:2]] == ["ประโยคแรก ประโยคสอง", "อีกเรื่อง"]
    assert [r["url"] for r in long[:2]] == ["u1", "u2"]
    assert {r["tier"] for r in medium} == {"medium"} and {r["tier"] for r in long} == {"long"}
    assert len({r["id"] for r in medium + long}) == len(medium + long)


def test_metadata_length_mismatch_stops():
    with pytest.raises(SystemExit, match="metadata"):
        corpus.build_flores("ko", _members(corpus.FLORES["ko"], ["a", "b"], ["u1"]))


def test_short_filters_length_and_duplicates(tmp_path, monkeypatch):
    import gzip
    long_line = "x" * (corpus.SHORT_MAX_CHARS + 1)
    blob = gzip.compress(f"안녕\n\n안녕\n{long_line}\n고마워\n".encode())
    monkeypatch.setattr(corpus, "fetch", lambda url, sha, cache: blob)
    rows = corpus.build_short("ko", tmp_path)
    assert [r["text"] for r in rows] == ["안녕", "고마워"]
    assert {r["tier"] for r in rows} == {"short"}
    assert rows[0]["id"] == "lowres-tatoeba-ko-0000" and rows[0]["license"] == "CC BY 2.0 FR"
    target = tmp_path / "rows.jsonl"
    corpus.write(target, rows)
    assert list(json.loads(target.read_text(encoding="utf-8").splitlines()[0])) == list(corpus.KEYS)
    major = corpus.build_short("ja", tmp_path)
    assert major[0]["id"] == "tatoeba-ja-0000"
    assert major[0]["url"] == "https://tatoeba.org/"
    assert rows[0]["url"] == "https://opus.nlpl.eu/datasets/Tatoeba"


# FLORES-200 file codes (ISO 639-3 + ISO 15924), as shipped in flores200_dataset.tar.gz.
EXPECTED_FLORES = {
    "ko": "kor_Hang", "vi": "vie_Latn", "th": "tha_Thai", "id": "ind_Latn", "tr": "tur_Latn",
    "he": "heb_Hebr", "fa": "pes_Arab", "sw": "swh_Latn", "bn": "ben_Beng", "ta": "tam_Taml",
}


def test_flores_code_table_is_exact():
    assert {lang: corpus.FLORES[lang] for lang in corpus.PROFILES['lowres']} == EXPECTED_FLORES
    text = LICENSES.read_text(encoding="utf-8")
    listed = dict(re.findall(r"([a-z]{2})=([a-z]{3}_[A-Z][a-z]{3})", text))
    assert listed == EXPECTED_FLORES


# ──── corpus_major ────────────────────────────────────────────────

"""主要10言語コーパス（#137）の取得スクリプトと同梱サンプルの検査。"""


def _members(lang_code, sents, urls):
    meta = ("URL\tdomain\n" + "".join(u + "\tx\n" for u in urls)).encode()
    body = "\n".join(sents).encode()
    out = {}
    for split in ("dev", "devtest"):
        out[f"flores200_dataset/{split}/{lang_code}.{split}"] = body
        out[f"flores200_dataset/metadata_{split}.tsv"] = meta
    return out


def test_long_joiner_per_language():
    urls = ["u1", "u1", "u2"]
    _, ja = corpus.build_flores("ja", _members("jpn_Jpan", ["あ。", "い。", "う。"], urls))
    _, zh = corpus.build_flores("zh", _members("zho_Hans", ["甲。", "乙。", "丙。"], urls))
    _, en = corpus.build_flores("en", _members("eng_Latn", ["A.", "B.", "C."], urls))
    assert [r["text"] for r in ja[:2]] == ["あ。い。", "う。"]
    assert [r["text"] for r in zh[:2]] == ["甲。乙。", "丙。"]
    assert [r["text"] for r in en[:2]] == ["A. B.", "C."]


def test_repo_long_equals_joined_medium_sentences():
    """同梱サンプルで、medium（1文）を元記事 url ごとに言語別区切りで連結したものが long と一致する。"""
    base = cm.MANIFEST.parent / "flores200"
    for lang in corpus.PROFILES['major']:
        rows = [json.loads(x) for x in (base / f"{lang}.jsonl").read_text(encoding="utf-8").splitlines()]
        medium = [r for r in rows if r["tier"] == "medium"]
        long = [r for r in rows if r["tier"] == "long"]
        groups: list[tuple[str, list[str]]] = []
        for r in medium:
            if groups and groups[-1][0] == r["url"]:
                groups[-1][1].append(r["text"])
            else:
                groups.append((r["url"], [r["text"]]))
        complete = groups[:-1]  # 最後の記事はサンプル末尾で切れている可能性がある
        assert len(complete) >= 2, lang
        sep = "" if lang in ("ja", "zh") else " "
        for k, (url, sents) in enumerate(complete):
            assert long[k]["url"] == url, (lang, k)
            assert long[k]["text"] == sep.join(sents), (lang, k)


def _license_table_corpus_major():
    text = (cm.MANIFEST.parent / "LICENSES-major.md").read_text(encoding="utf-8")
    return set(re.findall(r"^\| [^|]+ \| (https://\S+) \| ([0-9a-f]{64}) \|$", text, re.M))


def test_license_table_matches_fetch_constants():
    want = {(corpus.FLORES_URL, corpus.FLORES_SHA256)}
    want |= {(corpus.TATOEBA_URL.format(code=corpus.TATOEBA[lang][0]), corpus.TATOEBA[lang][1])
             for lang in corpus.PROFILES['major']}
    assert len(want) == 1 + len(corpus.PROFILES['major'])
    assert _license_table_corpus_major() == want

def test_shared_download_cache_verifies_cold_and_warm_bytes(tmp_path, monkeypatch):
    payload = b"pinned archive"
    digest = hashlib.sha256(payload).hexdigest()
    calls = []
    def opener(url, *, timeout):
        calls.append((url, timeout))
        return io.BytesIO(payload)
    monkeypatch.setattr(corpus.urllib.request, "urlopen", opener)
    url = "https://example.invalid/archive"
    assert corpus.fetch(url, digest, tmp_path) == payload
    assert corpus.fetch(url, digest, tmp_path) == payload
    assert calls == [(url, 300)]
    with pytest.raises(SystemExit, match="sha256 mismatch"):
        corpus.fetch(url, "0" * 64, tmp_path)
    assert not (tmp_path / ("0" * 64)).exists()
    with pytest.raises(ValueError, match="invalid sha256"):
        corpus.fetch(url, "../escape", tmp_path)


def test_paragraph_generator_reuses_pinned_downloads():
    from scripts import build_paragraph_sources as paragraph
    assert paragraph.fetch is corpus.fetch
    assert paragraph.DOWNLOADS == corpus.DOWNLOADS
    assert paragraph.FLORES_SHA256 == corpus.FLORES_SHA256


@pytest.mark.parametrize("profile", ["major", "lowres"])
def test_cli_profile_writes_only_its_languages(profile, tmp_path, monkeypatch):
    langs = corpus.PROFILES[profile]
    cache = tmp_path / "downloads"
    out = tmp_path / "out"
    seen = []
    def short(lang, path):
        assert path == cache
        seen.append(lang)
        return [{key: f"{lang}-{n}-{key}" for key in corpus.KEYS} for n in range(2)]
    monkeypatch.setattr(corpus, "flores_members", lambda path: {})
    monkeypatch.setattr(corpus, "build_short", short)
    monkeypatch.setattr(corpus, "build_flores", lambda lang, members: ([], []))
    assert corpus.main([profile, "--out", str(out), "--cache", str(cache), "--sample", "1"]) == 0
    assert seen == list(langs)
    assert {p.stem for p in (out / "tatoeba").glob("*.jsonl")} == set(langs)
    assert all(len(p.read_text(encoding="utf-8").splitlines()) == 1
               for p in (out / "tatoeba").glob("*.jsonl"))
