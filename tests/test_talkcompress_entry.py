"""The public entry routes to actual existing implementations, including sparse byte mode."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

import talkcompress
from RulePeerCodec import snapshot_delta
from tests._helpers import sparse_relocation

ROOT = Path(__file__).resolve().parents[1]


def test_snapshot_public_api_is_canonical():
    assert talkcompress.make_update is snapshot_delta.make_update
    assert talkcompress.apply_update is snapshot_delta.apply_update
    assert talkcompress.replay_updates is snapshot_delta.replay_updates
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


def test_real_tokenizer_provider_is_independent_of_experiment_scripts(record_property):
    from shared import load_vendored

    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    source = "talklib/tokenizer.py"

    def observe(workspace, paths):
        cwd = workspace / "別 作業"
        cwd.mkdir()
        root = paths[source].parent.parent
        program = """import sys
from talklib import tokenizer
assert tokenizer.load_counter('none') == (None, 'tokenizer not requested')
assert tokenizer.HF_TOKENIZERS['qwen3'][0] == 'Qwen/Qwen3-0.6B'
counter, why = tokenizer.load_counter('o200k_base', exact_wire=True)
assert counter is None and 'ModuleNotFoundError' in why
assert not any(n.startswith(('scripts.', 'SentenceCalibratedMosaic')) for n in sys.modules)
print('canonical provider isolated')"""
        env = cli.build_env({"HOME": str(cwd), "USERPROFILE": str(cwd)})
        result = cli.run_command(cli.Command((sys.executable, "-I", "-S", "-c",
                                 "import sys; sys.path.insert(0, " + repr(str(root)) + "); " + program)),
                                 cwd=cwd, env=env, timeout=20, check=True)
        return result.stdout.encode("utf-8")

    report = probe.relocation_probe(ROOT, {source: "移設 コード/" + source}, observe=observe)
    record_property("tokenizer_relocation", json.dumps(report))
    assert report["status"] == "pass", report


def test_root_snapshot_cli_two_file_sparse_checkout(record_property):
    files = ("talkcompress.py", "RulePeerCodec/snapshot_delta.py")

    def observe(cwd, run):
        source, base, packet, output = (cwd / name for name in ("source", "base", "packet", "output"))
        before = "日本語🧬\r\n" * 200
        after = before.replace("日本語", "東京", 1)
        base.write_bytes(before.encode())
        source.write_bytes(after.encode())
        result = run("snapshot", "--mode", "encode", "--base", base,
                     "--input", source, "--output", packet)
        assert json.loads(result.stdout)["kind"] == "delta"
        run("snapshot", "--mode", "decode", "--base", base,
            "--input", packet, "--output", output)
        assert output.read_bytes() == source.read_bytes()
        assert "snapshot" in run("--help").stdout
        assert "--mode" in run("snapshot", "--help").stdout
        unavailable = run("snapshot", "--mode", "encode", "--tokenizer", "qwen3",
                          "--input", source, "--output", cwd / "not-created", check=False)
        assert unavailable.returncode == 2
        assert "full TalkCompress checkout" in unavailable.stderr
        assert not (cwd / "not-created").exists()
        return packet.read_bytes() + b"\\0" + output.read_bytes()

    report = sparse_relocation(files, observe)
    record_property("snapshot_relocation", json.dumps(report))
    assert report["status"] == "pass", report



def test_grammar_and_session_without_experiment_scripts(record_property):
    """Only declared library modules are present; no scripts checkout or alias."""
    files = (
        "talkcompress.py", "talklib/compare_spell_alphabets.py",
        "talklib/snapshot_session.py", "talklib/tokenizer.py",
        "RulePeerCodec/snapshot_delta.py", "RulePeerCodec/json_lexicon.py",
        "RulePeerCodec/session_cost.py", "RulePeerCodec/rulebook.py",
    )

    def observe(cwd, run):
        source, target, wire, restored = (cwd / name for name in
                                           ("source.json", "target.json", "wire.txt", "restored.json"))
        raw = b'[{"predicate":"long repeated value"},{"predicate":"long repeated value"}]'
        source.write_bytes(raw)
        target.write_bytes(raw.replace(b"long repeated value", b"another repeated value", 1))
        spec = cwd / "grammar.json"
        spec.write_text(json.dumps({"version": 1, "steps": [
            {"op": "json.lexicon", "entries": ['"predicate"', '"long repeated value"']}
        ]}), encoding="utf-8")
        run("grammar", "--mode", "encode", "--grammar", spec, "--input", source, "--output", wire)
        run("grammar", "--mode", "decode", "--grammar", spec, "--input", wire, "--output", restored)
        assert restored.read_bytes() == raw
        result = run("session", "--input", source, "--input", target,
                     "--json-lexicon", "--tokenizer", "none")
        report = json.loads(result.stdout)
        assert report["results"][0]["session_utf8"]["exact_roundtrip"]
        assert report["tokenizer"] is None
        return wire.read_bytes() + b"\\0" + result.stdout.encode("utf-8")

    report = sparse_relocation(files, observe)
    record_property("grammar_session_relocation", json.dumps(report))
    assert report["status"] == "pass", report
    assert not (ROOT / "scripts/compare_spell_alphabets.py").exists()
    assert not (ROOT / "scripts/snapshot_session.py").exists()


def test_relocation_detects_missing_declared_import_without_legacy_alias(record_property):
    files = ("talkcompress.py", "RulePeerCodec/snapshot_delta.py")
    observed = []

    def observe(cwd, run):
        result = run("--help", check=False)
        observed.append(result)
        result_code = result.returncode
        if result_code != 0:
            raise RuntimeError("declared entry failed")
        return result.stdout.encode("utf-8")

    report = sparse_relocation(files, observe, overrides={
        "RulePeerCodec/snapshot_delta.py": "移設 コード/talklib/snapshot_delta.py",
    })
    record_property("snapshot_missing_import", json.dumps(report))
    assert report["status"] == "relocated_failed", report
    assert len(observed) == 2 and observed[0].returncode == 0
    assert observed[1].returncode != 0
    assert "ModuleNotFoundError" in observed[1].stderr
    assert "RulePeerCodec" in observed[1].stderr


@pytest.mark.parametrize("command", ["text", "grammar", "compare", "experiment", "session", "pack-json"])
def test_root_delegates_subcommand_help(command):
    result = subprocess.run([sys.executable, "-S", str(ROOT / "talkcompress.py"), command, "--help"],
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout


def test_root_dispatch_does_not_reimplement_text_or_session(monkeypatch):
    from DensityFacadeRoute import density_facade_route
    from talklib import compare_spell_alphabets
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
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    parity = workflow.split('\n  python-result-parity:\n', 1)[1].split('\n  changes:\n', 1)[0]
    assert 'candidate-versions: "3.12"' in parity
    assert not (ROOT / ".github/workflows/python-result-parity.yml").exists()
    case = json.loads(next(line.strip() for line in parity.splitlines()
                           if line.lstrip().startswith('{"script":')))
    assert case["script"] == "talkcompress.py"
    assert case["args"][0] == "text"
    assert "workflow_dispatch:" not in workflow
    assert "  pull_request:" in workflow and "  push:" in workflow
    result = subprocess.run([sys.executable, "-S", str(ROOT / case["script"]), *case["args"]],
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip()
