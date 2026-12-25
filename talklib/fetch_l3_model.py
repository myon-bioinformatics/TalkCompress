#!/usr/bin/env python3
"""Pinned weights for the SVG L3 workflow. Stdlib only.

``--list`` prints the model keys as a GitHub Actions matrix.
``MODEL DEST`` downloads the pinned file if DEST is missing, then verifies size and
SHA-256 (also for cache hits) and writes ``DEST.provenance.json``.
"""
from __future__ import annotations

import argparse, hashlib, json, runpy, sys
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "shared/l3_models.toon"


def load() -> dict:
    """📜 The model catalog's TOON original, read with Ironmate's pinned reader."""
    load_vendored = runpy.run_path(str(ROOT / "shared/__init__.py"))["load_vendored"]
    reader = load_vendored("talkcompress_json_structure", "vendor/ironmate/ironlib/json_structure.py")
    return reader.parse_toon(CATALOG.read_text(encoding="utf-8"))


def file_sha(path: Path) -> str:
    """Hash files incrementally, including multi-gigabyte model weights."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _provider(module):
    # Direct -I -S execution and package imports share the same pinned loader.
    load_vendored = runpy.run_path(str(ROOT / "shared/__init__.py"))["load_vendored"]
    package = load_vendored("talkcompress_makimonolib", "vendor/makimonolib/__init__.py")
    return import_module(module, package=package.__name__)


def model_runtime():
    return _provider(".model_runtime")


def ensure_model_file(url: str, dest: Path, *, size: int, sha256: str, label: str) -> None:
    """Verify cache hits; publish new model bytes only after size and digest checks."""
    error = f"{label}: size or SHA-256 mismatch (including cached bytes)"
    models = _provider(".model_prepare")
    try:
        models.prepare_model_file(url, dest, sha256=sha256, size=size,
                                  max_bytes=size, retries=1)
    except models.IntegrityError as exc:
        # Corrupt cache entries must not be uploaded by actions/cache.
        dest.unlink(missing_ok=True)
        raise SystemExit(error) from exc
    except RuntimeError as exc:
        if isinstance(exc.__cause__, OSError):
            raise exc.__cause__ from None
        raise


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
    parser.add_argument("model", nargs="?", help="model key from shared/l3_models.toon")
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
