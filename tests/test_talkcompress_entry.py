"""The public entry routes to actual existing implementations, including sparse byte mode."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import talkcompress
from RulePeerCodec import snapshot_delta

ROOT = Path(__file__).resolve().parents[1]


def test_snapshot_public_api_is_canonical():
    assert talkcompress.make_update is snapshot_delta.make_update
    assert talkcompress.apply_update is snapshot_delta.apply_update
    base = "日本語🧬\r\n" * 200
    target = base.replace("日本語", "日本語・英語", 1)
    assert talkcompress.apply_update(base, talkcompress.make_update(base, target)) == target


def test_grammar_and_frozen_dictionary_via_public_api():
    original = ('{"predicate":"東京","object":"<urn:onto:東京>"}\r\n' * 5)
    # Training JSON must be one document, not JSONL.
    raw = ("[" + ",".join(original.strip().splitlines()) + "]\r\n").encode()
    choices = list(talkcompress.json_dictionary_candidates([raw]))
    assert choices
    for _, entries in choices:
        grammar = {"version": 1, "steps": [{"op": "json.lexicon", "entries": entries}]}
        assert talkcompress.decode_grammar(talkcompress.encode_grammar(raw, grammar), grammar) == raw
    report = talkcompress.measure_snapshot_session(
        [raw.decode(), raw.decode().replace("東京", "大阪", 1)], lexicon=True)
    assert report["results"][0]["session_utf8"]["exact_roundtrip"]
    assert talkcompress.load_counter("none") == (None, "tokenizer not requested")


def test_root_snapshot_cli_two_file_sparse_checkout(tmp_path):
    checkout = tmp_path / "TalkCompress"
    checkout.mkdir()
    (checkout / "RulePeerCodec").mkdir()
    for name in ("talkcompress.py", "RulePeerCodec/snapshot_delta.py"):
        shutil.copyfile(ROOT / name, checkout / name)
    source, base, packet, output = (tmp_path / name for name in ("source", "base", "packet", "output"))
    before = "日本語🧬\r\n" * 200
    after = before.replace("日本語", "東京", 1)
    base.write_bytes(before.encode())
    source.write_bytes(after.encode())
    def run(*args):
        return subprocess.run([sys.executable, "-S", str(checkout / "talkcompress.py"), *args],
                              cwd=tmp_path, capture_output=True, text=True, check=True, timeout=20)
    result = run("snapshot", "--mode", "encode", "--base", str(base),
                 "--input", str(source), "--output", str(packet))
    assert json.loads(result.stdout)["kind"] == "delta"
    run("snapshot", "--mode", "decode", "--base", str(base),
        "--input", str(packet), "--output", str(output))
    assert output.read_bytes() == source.read_bytes()
    assert "snapshot" in run("--help").stdout
    assert "--mode" in run("snapshot", "--help").stdout
    unavailable = subprocess.run(
        [sys.executable, "-S", str(checkout / "talkcompress.py"), "snapshot",
         "--mode", "encode", "--tokenizer", "qwen3", "--input", str(source),
         "--output", str(tmp_path / "not-created")],
        cwd=tmp_path, capture_output=True, text=True, timeout=20)
    assert unavailable.returncode == 2
    assert "full TalkCompress checkout" in unavailable.stderr
    assert not (tmp_path / "not-created").exists()


@pytest.mark.parametrize("command", ["text", "grammar", "compare", "experiment", "session", "pack-json"])
def test_root_delegates_subcommand_help(command):
    result = subprocess.run([sys.executable, "-S", str(ROOT / "talkcompress.py"), command, "--help"],
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout


def test_root_dispatch_does_not_reimplement_text_or_session(monkeypatch):
    from DensityFacadeRoute import density_facade_route
    from scripts import compare_spell_alphabets
    calls = []
    def text_main(argv):
        calls.append(("text", argv))
        return 7
    def session_main(argv):
        calls.append(("evaluation", argv))
        return 9
    monkeypatch.setattr(density_facade_route, "main", text_main)
    monkeypatch.setattr(compare_spell_alphabets, "main", session_main)
    assert talkcompress.main(["text", "--layer", "C"]) == 7
    assert talkcompress.main(["session", "--tokenizer", "none"]) == 9
    assert calls == [("text", ["--layer", "C"]), ("evaluation", ["session", "--tokenizer", "none"])]



def test_existing_parity_workflow_calls_public_entry():
    """The actual automatic version-parity lane exercises the public CLI."""
    assert not (ROOT / ".github/workflows/python-result-parity.yml").exists()
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    workflow = workflow.split("\n  python-result-parity:\n", 1)[1].split("\n  changes:\n", 1)[0]
    assert 'candidate-versions: "3.12"' in workflow
    assert "compare-python-results@88260920e95c9f4a27f98c165a67969b0a67a810" in workflow
    case = json.loads(next(line.strip() for line in workflow.splitlines()
                           if line.lstrip().startswith('{"script":')))
    assert case["script"] == "talkcompress.py"
    assert case["args"][0] == "text"
    assert "workflow_dispatch:" not in workflow
    assert "  pull_request:" in workflow and "  push:" in workflow
    result = subprocess.run([sys.executable, "-S", str(ROOT / case["script"]), *case["args"]],
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip()
