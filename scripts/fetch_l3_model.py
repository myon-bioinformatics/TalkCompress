#!/usr/bin/env python3
"""Pinned weights for the SVG L3 workflow. Stdlib only.

``--list`` prints the model keys as a GitHub Actions matrix.
``MODEL DEST`` downloads the pinned file if DEST is missing, then verifies size and
SHA-256 (also for cache hits) and writes ``DEST.provenance.json``.
"""
from __future__ import annotations

import argparse, hashlib, json, sys, tempfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "shared/l3_models.json"


def load() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def file_sha(path: Path) -> str:
    """Hash files incrementally, including multi-gigabyte model weights."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def ensure_model_file(url: str, dest: Path, *, size: int, sha256: str, label: str) -> None:
    """Verify cache hits; publish new model bytes only after size and digest checks."""
    error = f"{label}: size or SHA-256 mismatch (including cached bytes)"
    if dest.is_file():
        if dest.stat().st_size == size and file_sha(dest) == sha256:
            return
        dest.unlink()
        raise SystemExit(error)

    dest.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    total = 0
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=dest.name + ".",
                                     suffix=".part", delete=False) as out:
        part = Path(out.name)
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                while chunk := response.read(1 << 20):
                    total += len(chunk)
                    if total > size:
                        raise SystemExit(error)
                    digest.update(chunk)
                    out.write(chunk)
            if total != size or digest.hexdigest() != sha256:
                raise SystemExit(error)
            out.close()
            part.replace(dest)
        finally:
            out.close()
            part.unlink(missing_ok=True)


def prepare(key: str, dest: Path) -> dict:
    model = load()[key]
    receipt_path = dest.with_name(dest.name + ".provenance.json")
    receipt_path.unlink(missing_ok=True)
    ensure_model_file(model["url"], dest, size=model["bytes"],
                      sha256=model["sha256"], label=key)
    template = model["template"]
    receipt = {
        **model,
        "model_id": key,
        "sha256_verified": True,
        "template_sha256": file_sha(ROOT / template) if template else None,
        "reasoning": "off",
    }
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", nargs="?", help="model key from shared/l3_models.json")
    parser.add_argument("dest", nargs="?", type=Path)
    parser.add_argument("--list", action="store_true", help="print the matrix for all models")
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args(argv)
    if args.list:
        choice = args.model or "all"
        if choice != "all" and choice not in load():
            parser.error(f"unknown model {choice!r}; choose all or one of {', '.join(load())}")
        keys = list(load()) if choice == "all" else [choice]
        matrix = json.dumps({"model": keys}, separators=(",", ":"))
        if args.github_output:
            with args.github_output.open("a", encoding="utf-8") as stream:
                stream.write(f"matrix={matrix}\n")
        print(matrix)
        return 0
    if not (args.model and args.dest):
        parser.error("MODEL and DEST are required unless --list is given")
    receipt = prepare(args.model, args.dest)
    print(json.dumps({"model_id": receipt["model_id"], "bytes": receipt["bytes"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
