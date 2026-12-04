#!/usr/bin/env python3
"""Rebuild the major or low-resource multilingual corpus from pinned archives.

    python scripts/fetch_multilingual_corpus.py major
    python scripts/fetch_multilingual_corpus.py lowres --sample 20 --out tests/fixtures/corpus

Both profiles retain their original record IDs, source attribution and joiners.
"""
from __future__ import annotations

import argparse, gzip, hashlib, io, json, re, sys, tarfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOWNLOADS = ROOT / ".cache" / "corpus" / "downloads"
PROFILES = {
    "major": ("en", "zh", "es", "hi", "ar", "pt", "fr", "ru", "ja", "de"),
    "lowres": ("ko", "vi", "th", "id", "tr", "he", "fa", "sw", "bn", "ta"),
}

TATOEBA_URL = "https://object.pouta.csc.fi/OPUS-Tatoeba/v2023-04-12/mono/{code}.txt.gz"
# ISO 639-1 -> (OPUS ファイル名, .txt.gz の sha256)
TATOEBA = {
    "en": ("en", "a32c5500cd76b9479859764fb78537a4b9b53fab8fa3bdc0fc04dd70f28bf29b"),
    "zh": ("cmn", "7d8c04289d38802096685c567d81d7aba4f22c704a9483f475eff87997a5e8dc"),
    "es": ("es", "755ee3bdccfb8465ba8250a6626ee7b32faeb2d1f62eb7f185c34ba118073aa0"),
    "hi": ("hi", "6de9ff2cca108d04a41d9a3e09f1afebd4f8ada29a9c7178f05eb57ad7dd96c3"),
    "ar": ("ar", "7060d6d2b0b2313e9a9e4449ad976203f741e7729ab20a702051ed6d0ff6ed5d"),
    "pt": ("pt", "d47a3c64769a29cad793d98cf035974b5b13230657e151ef8151109d54be4bf1"),
    "fr": ("fr", "79a452df4bb738269822dad847ea5db44b8eb5d362d8d9ef7b66305f38098b5d"),
    "ru": ("ru", "c4128c01ad0746fd83699545f166c3645afa4593233a6335f7dbb5d296579c79"),
    "ja": ("ja", "61ef5f80aa418354c3b879088cc51d90c20970c921404bce7b17531b0059a4c9"),
    "de": ("de", "9a0c846db1a9847a6ded516ff107f0da09fb30dd4dda33c8dcfd6ec9fccc35d4"),
    "ko": ("ko", "72e21497f261ba7d174dfa4f191410e95fb3ec0b9f219c643672eace6df5f310"),
    "vi": ("vi", "3c4188d7d83870d9b684ed7d67c2c4381a2332e52021b05f3c11915f58e1f590"),
    "th": ("th", "874e4df516f2b14f6614b5aabff197778b0838f93ac5733d35b49565bdb2b174"),
    "id": ("id", "3e4f08eb043e95648cbe56d595a0ead3a4f351eb1414262bb0ccd07b073aca83"),
    "tr": ("tr", "61b2b4bb62f442f4af13111b1a897e6cd14bf20c713bf0692adfe5ea92ed96a2"),
    "he": ("he", "1934d66e4450358cad385ecb5a0583113120b14cd89e97348875dd7aa5713083"),
    "fa": ("pes", "f0159d67e05802efde95ffe3c4f1ec6c8b7fe6816dab2fc9a3a589d92561f052"),
    "sw": ("swh", "a922ba70a73015b68c5f2447f609040ea8b7492e05bc6e0337391b580ec87bda"),
    "bn": ("bn", "816f6d8d4d8f55304135385f0a23bf3494ee6972e80e34f76712bd236be60c95"),
    "ta": ("ta", "9bea4291a732f89c1cb0c4269da590d4c5764ec7dd36f20583042c953b94cb5d"),
}
FLORES_URL = "https://dl.fbaipublicfiles.com/nllb/flores200_dataset.tar.gz"
FLORES_SHA256 = "b8b0b76783024b85797e5cc75064eb83fc5288b41e9654dabc7be6ae944011f6"
FLORES = {
    "en": "eng_Latn", "zh": "zho_Hans", "es": "spa_Latn", "hi": "hin_Deva",
    "ar": "arb_Arab", "pt": "por_Latn", "fr": "fra_Latn", "ru": "rus_Cyrl",
    "ja": "jpn_Jpan", "de": "deu_Latn",
    "ko": "kor_Hang", "vi": "vie_Latn", "th": "tha_Thai", "id": "ind_Latn",
    "tr": "tur_Latn", "he": "heb_Hebr", "fa": "pes_Arab", "sw": "swh_Latn",
    "bn": "ben_Beng", "ta": "tam_Taml",
}
# long の文連結: 分かち書きしない言語は空文字、それ以外は半角スペース
JOINER = {"ja": "", "zh": ""}
SHORT_MAX_CHARS = 60
SHORT_LIMIT = 500
MEDIUM_LIMIT = 500


def fetch(url: str, sha256: str, cache: Path) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError("invalid sha256")
    path = cache / sha256
    if path.is_file():
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=300) as r:  # noqa: S310 固定 https
            data = r.read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha256:
        raise SystemExit(f"sha256 mismatch for {url}: expected {sha256}, got {got}")
    if not path.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return data


def tatoeba_source(lang: str) -> str:
    suffix = f", {TATOEBA[lang][0]}" if lang in PROFILES["lowres"] else ""
    return f"Tatoeba (OPUS-Tatoeba v2023-04-12 mono{suffix})"


def _id_prefix(lang: str) -> str:
    return "lowres-" if lang in PROFILES["lowres"] else ""


def build_short(lang: str, cache: Path) -> list[dict]:
    code, sha = TATOEBA[lang]
    seen: set[str] = set()
    out: list[dict] = []
    for line in gzip.decompress(fetch(TATOEBA_URL.format(code=code), sha, cache)).decode("utf-8").splitlines():
        t = line.strip()
        if not t or len(t) > SHORT_MAX_CHARS or t in seen:
            continue
        seen.add(t)
        out.append({"id": f"{_id_prefix(lang)}tatoeba-{lang}-{len(out):04d}", "text": t, "lang": lang, "tier": "short",
                    "source": tatoeba_source(lang), "license": "CC BY 2.0 FR",
                    "author": "Tatoeba contributors",
                    "url": "https://opus.nlpl.eu/datasets/Tatoeba" if lang in PROFILES["lowres"] else "https://tatoeba.org/"})
        if len(out) >= SHORT_LIMIT:
            break
    return out


def flores_members(cache: Path) -> dict[str, bytes]:
    data = fetch(FLORES_URL, FLORES_SHA256, cache)
    out: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for m in tar.getmembers():
            f = tar.extractfile(m) if m.isfile() else None
            if f is not None:
                out[m.name.removeprefix("./")] = f.read()
    return out


def build_flores(lang: str, members: dict[str, bytes]) -> tuple[list[dict], list[dict]]:
    code = FLORES[lang]
    base = {"lang": lang, "source": "FLORES-200 (dev+devtest)", "license": "CC BY-SA 4.0",
            "author": "FLORES-200 (NLLB Team, Meta AI)"}
    medium: list[dict] = []
    long: list[dict] = []
    for split in ("dev", "devtest"):
        sents = members[f"flores200_dataset/{split}/{code}.{split}"].decode("utf-8").splitlines()
        urls = [r.split("\t", 1)[0] for r in
                members[f"flores200_dataset/metadata_{split}.tsv"].decode("utf-8").splitlines()[1:]]
        if len(urls) != len(sents):
            raise SystemExit(f"FLORES {split}/{code}: {len(sents)} sentences vs {len(urls)} metadata rows")
        doc: list[str] = []
        for i, (url, s) in enumerate(zip(urls, sents)):
            medium.append({**base, "tier": "medium", "text": s.strip(), "url": url})
            doc.append(s.strip())
            if i + 1 == len(urls) or urls[i + 1] != url:
                long.append({**base, "tier": "long", "text": JOINER.get(lang, " ").join(doc), "url": url})
                doc = []
    medium = medium[:MEDIUM_LIMIT]
    for n, r in enumerate(medium):
        r["id"] = f"{_id_prefix(lang)}flores200-{lang}-m{n:04d}"
    for n, r in enumerate(long):
        r["id"] = f"{_id_prefix(lang)}flores200-{lang}-l{n:04d}"
    return medium, long


KEYS = ("id", "text", "lang", "tier", "source", "license", "author", "url")


def write(path: Path, rows: list[dict]) -> None:
    if path.is_file() and path.parent.name == "tatoeba":
        existing = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if any(r.get("acquisition_source") for r in existing):
            raise ValueError("統合済み Tatoeba の取得経路を上書きできません。--out で別ディレクトリに生成し、重複検査後に統合してください")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({k: r[k] for k in KEYS}, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("profile", choices=tuple(PROFILES))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--cache", type=Path, default=DOWNLOADS)
    ap.add_argument("--sample", type=int, default=0, help="tier ごと先頭 N 件だけ書く（0 で全件）")
    a = ap.parse_args(argv)
    if a.sample < 0:
        ap.error("--sample must be nonnegative")
    out = a.out if a.out is not None else ROOT / ".cache" / "corpus" / a.profile
    members = flores_members(a.cache)
    cut = (lambda rows: rows[: a.sample]) if a.sample else (lambda rows: rows)
    for lang in PROFILES[a.profile]:
        short = build_short(lang, a.cache)
        medium, long = build_flores(lang, members)
        write(out / "tatoeba" / f"{lang}.jsonl", cut(short))
        write(out / "flores200" / f"{lang}.jsonl", cut(medium) + cut(long))
        print(f"{lang}: short={len(short)} medium={len(medium)} long={len(long)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
