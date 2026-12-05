"""Text corpus loading for compression experiments (not a binary wire codec)."""

from __future__ import annotations

from pathlib import Path


def load_text_corpus(root: Path) -> dict[str, str]:
    """Read UTF-8 .txt documents with stable basename identities.

    Preserve the existing text experiment's universal-newline reading policy.
    Reject absent/empty corpora, invalid UTF-8 and ambiguous document identities
    rather than silently measuring an incomplete or overwritten corpus.
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(root)
    texts: dict[str, str] = {}
    for path in sorted(root.rglob("*.txt")):
        if path.name in texts:
            raise ValueError(f"duplicate corpus basename: {path.name}")
        texts[path.name] = path.read_text(encoding="utf-8")
    if not texts:
        raise ValueError("empty corpus")
    return texts
