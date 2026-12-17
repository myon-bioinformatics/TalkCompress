"""Canonical real-tokenizer providers, pins, counts and provenance.

Optional native packages are imported only when requested. The measurement
library never imports experiment reports, language banks or selection scripts.
Exact wire and mid-sentence scoring are distinct policies; no heuristic fallback.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import urllib.request

CACHE = Path.home() / ".cache/talkcompress/tokenizers"

# Pinned public tokenizer.json revisions (no auth needed).
HF_TOKENIZERS = {
    "qwen2.5": ("Qwen/Qwen2.5-0.5B", "060db6499f32faf8b98477b0a26969ef7d8b9987"),
    "qwen3": ("Qwen/Qwen3-0.6B", "c1899de289a04d12100db370d81485cdf75e47ca"),
    "llama3.2": ("unsloth/Llama-3.2-1B", "9535bd9b1d1dea6acafbdc4813b728796aeb28da"),
    "mistral-v0.3": ("unsloth/mistral-7b-v0.3", "9ea1b83f5ced5663c5fa89c300fe59f9bdcd2b10"),
    "deepseek-v3": ("deepseek-ai/DeepSeek-V3", "e815299b0bcbac849fa540c768ef21845365c9eb"),
}
TIKTOKEN = ("o200k_base", "cl100k_base")


def _hf_encoder(name: str, *, leading_space: bool):
    repo, rev = HF_TOKENIZERS[name]
    from tokenizers import Tokenizer

    p = CACHE / name / rev / "tokenizer.json"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{repo}/resolve/{rev}/tokenizer.json"
        with urllib.request.urlopen(url, timeout=60) as r:
            p.write_bytes(r.read())
    tk = Tokenizer.from_file(str(p))
    # v1 separates editable configuration from inference. Compile once,
    # before counting any request, while the current locked 0.x backend
    # remains the CI reference.
    compile_tokenizer = getattr(tk, "compile", None)
    if compile_tokenizer is not None:
        tk = compile_tokenizer()
    return lambda s: tk.encode((" " if leading_space else "") + s, add_special_tokens=False).ids


def hf_counter(name: str, *, leading_space: bool = True):
    encode = _hf_encoder(name, leading_space=leading_space)
    return lambda s: len(encode(s))


@lru_cache(maxsize=4)
def _tiktoken_encoder(name: str, *, leading_space: bool):
    import tiktoken

    enc = tiktoken.get_encoding(name)
    if not leading_space:
        return lambda s: enc.encode_ordinary(s)
    return lambda s: enc.encode(" " + s)


@lru_cache(maxsize=4)
def tiktoken_counter(name: str, *, leading_space: bool = True):
    encode = _tiktoken_encoder(name, leading_space=leading_space)
    return lambda s: len(encode(s))


def exact_wire_encoder(name: str, *, cache: bool = False):
    """Return immutable real token IDs, without templates or added special tokens.

    Cache optionally retains at most two exact request strings and their IDs.
    Missing assets or backends raise; never substitute estimated token IDs.
    """
    if name not in HF_TOKENIZERS and name not in TIKTOKEN:
        raise ValueError("unknown exact-wire tokenizer: " + name)
    loader = _hf_encoder if name in HF_TOKENIZERS else _tiktoken_encoder
    encode = loader(name, leading_space=False)
    def ids(text):
        return tuple(encode(text))

    return lru_cache(maxsize=2)(ids) if cache else ids


def load_counter(name: str, *, exact_wire: bool = False):
    """Load only the selected real tokenizer; keep its pinned source and exact wire policy.

    No heuristic fallback: unavailable tokenizers produce null measurements.
    """
    if name == "none":
        return None, "tokenizer not requested"
    try:
        loader = hf_counter if name in HF_TOKENIZERS else tiktoken_counter
        counter = loader(name, leading_space=False) if exact_wire else loader(name)
        warmup = counter("warmup")
        if type(warmup) is not int or warmup < 0:
            raise ValueError("tokenizer returned invalid token count")
    except Exception as exc:  # optional backend initialization, including native tokenizer errors
        return None, f"{type(exc).__name__}: {exc}"

    def checked(value: str) -> int:
        result = counter(value)
        if type(result) is not int or result < 0:
            raise ValueError("tokenizer returned invalid token count")
        return result

    if exact_wire:
        # Avoid retaining all large framed prompts.
        return lru_cache(maxsize=2)(checked), None
    cache: dict[str, int] = {"": 0}

    def measured(value: str) -> int:
        if value not in cache:
            cache[value] = checked(value)
        return cache[value]

    return measured, None


def tokenizer_provenance(name):
    """Identify the actual optional tokenizer implementation and its pinned source."""
    from importlib import metadata

    if name in HF_TOKENIZERS:
        repo, revision = HF_TOKENIZERS[name]
        return {"tokenizers": metadata.version("tokenizers"), "repo": repo, "revision": revision}
    return {"tiktoken": metadata.version("tiktoken")}
