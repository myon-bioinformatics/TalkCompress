"""The public entry routes to actual existing implementations, including sparse byte mode."""
import json
from pathlib import Path
import sys

import pytest

from shared import load_vendored

run_cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py").run_cli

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



def test_relocation_snapshot_session_package(record_property):
    """Rename internal package, not the public talkcompress.py entry contract."""
    from shared import load_vendored

    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    files = (
        "talklib/compare_spell_alphabets.py", "talklib/snapshot_session.py",
        "talklib/tokenizer.py", "talklib/compression_xray.py",
        "RulePeerCodec/snapshot_delta.py", "RulePeerCodec/json_lexicon.py",
        "RulePeerCodec/session_cost.py", "RulePeerCodec/rulebook.py",
    )
    entry = files[0]
    layout = {name: name.replace("talklib/", "probe_pkg/") for name in files}
    program = r"""
import contextlib, importlib, io, json, pathlib, sys
from unittest.mock import patch
root, package_dir, cwd = map(pathlib.Path, sys.argv[1:])
sys.path.insert(0, str(root))
package = package_dir.name
bench = importlib.import_module(package + ".compare_spell_alphabets")
tokenizer = importlib.import_module(package + ".tokenizer")
assert bench.tokenizer is tokenizer
assert pathlib.Path(tokenizer.__file__).resolve() == package_dir / "tokenizer.py"
assert package + ".snapshot_session" not in sys.modules
raw = '[{"key":"東京 repeated value"},{"key":"東京 repeated value"}]'
target = raw.replace("東京", "大阪", 1)
first, second = cwd / "before.json", cwd / "after.json"
first.write_bytes(raw.encode("utf-8"))
second.write_bytes(target.encode("utf-8"))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    assert bench.main(["session", "--input", str(first), "--input", str(second),
                       "--json-lexicon", "--tokenizer", "none"]) == 0
session = json.loads(out.getvalue())
assert session["schema"] == "talkcompress-snapshot-session/1"
assert session["tokenizer"] is None
assert session["results"]
assert all(row["session_utf8"]["exact_roundtrip"] and
           row["framed_utf8"]["exact_roundtrip"] for row in session["results"])
snapshot = importlib.import_module(package + ".snapshot_session")
assert pathlib.Path(snapshot.__file__).resolve() == package_dir / "snapshot_session.py"
# Explicitly unavailable counters: exercise the real matrix routing, not
# real token measurements or backend downloads.
with patch.object(tokenizer, "load_counter", return_value=(None, "test unavailable")) as load:
    matrix = snapshot.evaluate_matrix([raw, target], lexicon=True)
assert [call.args for call in load.call_args_list] == [
    ("o200k_base",), ("cl100k_base",), ("qwen3",)]
assert all(call.kwargs == {"exact_wire": True} for call in load.call_args_list)
assert not matrix["complete_tokenizer_measurement"]
assert all(row["tokenizer"] is None for row in matrix["tokenizers"].values())
from RulePeerCodec.snapshot_delta import make_update
xray = importlib.import_module(package + ".compression_xray")
assert xray.token_provider is tokenizer
wire = make_update(raw, target)
restored = xray.compression_xray([target], [wire], bases=[raw])
rejected = xray.compression_xray([raw], [wire], bases=[raw])
assert restored["complete_restoration"] and restored["integrity_wave"] == [0]
assert not rejected["complete_restoration"] and rejected["integrity_wave"] == [1]
if package != "talklib":
    assert not any(n == "talklib" or n.startswith("talklib.") for n in sys.modules)
print(json.dumps([session, matrix, restored, rejected], sort_keys=True, ensure_ascii=True))
"""

    def observe(workspace, placements):
        import os

        cwd = workspace / "empty"
        cwd.mkdir()
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
        result = cli.run_command_bytes(
            cli.Command((sys.executable, "-I", "-S", "-B", "-c", program,
                         str(workspace), str(placements[entry].parent), str(cwd))),
            cwd=cwd, env=cli.build_env(env, inherit=False), stdin=b"",
            timeout=30, max_output_bytes=256 * 1024, allowed_codes=(0,),
        )
        return result.stdout

    before = {name: (ROOT / name).read_bytes() for name in files}
    report = probe.relocation_probe(ROOT, layout, observe=observe)
    record_property("snapshot_package_relocation", json.dumps(report, sort_keys=True))
    record_property("measurement_policy", "unavailable backend; exact UTF-8 only")
    assert report["status"] == "pass", report
    assert report["candidate_attempted"] is True, report
    assert report["mutation_plan"] == {
        "workspace_root_changed": True, "relative_paths_changed": 4,
        "contents_changed": 0, "files_removed": 0,
    }, report
    assert report["baseline_sha256"] == report["relocated_sha256"], report
    assert before == {name: (ROOT / name).read_bytes() for name in files}


def test_relocation_ai_readability_package(record_property):
    """The offline plan must use the relocated real siblings and pinned inputs."""
    import os
    from shared import load_vendored

    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    entry = "talklib/ai_readability.py"
    files = (
        entry, "talklib/paragraph_roundtrip.py", "talklib/route_benchmark.py",
        "talklib/tokenizer.py", "scripts/roundtrip.py", "talklib/fetch_l3_model.py",
        "shared/l3_models.toon", "shared/__init__.py", "vendor/cli_args.py", "vendor/ironmate/ironlib/json_structure.py",
        *(p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "vendor/ironmate/toon_format").glob("*.py"))),
        "SentenceCalibratedMosaic/fixtures/paragraph_judge/sources.json",
        "SentenceCalibratedMosaic/fixtures/paragraph_judge/para20261113_seed1_pack.json",
    )
    layout = {name: name.replace("talklib/", "probe_pkg/") for name in files}
    program = r"""
import importlib, pathlib, sys
root, package_dir = map(pathlib.Path, sys.argv[1:])
sys.path.insert(0, str(root))
package = package_dir.name
ar = importlib.import_module(package + ".ai_readability")
for attr, name in ((ar.pr, "paragraph_roundtrip"), (ar.route_benchmark, "route_benchmark"),
                   (ar.pr.tokenizer, "tokenizer"), (ar.model_files, "fetch_l3_model")):
    assert attr is importlib.import_module(package + "." + name)
    assert pathlib.Path(attr.__file__).resolve() == package_dir / (name + ".py")
from scripts import roundtrip
assert ar.pr.norm is roundtrip.norm
if package != "talklib":
    assert not any(n == "talklib" or n.startswith("talklib.") for n in sys.modules)
assert ar.main(["plan", "--event", "pull_request"]) == 0
"""

    def observe(workspace, placements):
        cwd = workspace / "empty"
        cwd.mkdir()
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
        env = cli.build_env(env, inherit=False)

        def run(*args):
            return cli.run_command_bytes(
                cli.Command((sys.executable, "-I", "-S", "-B", *args)),
                cwd=cwd, env=env, stdin=b"", timeout=30,
                max_output_bytes=256 * 1024, allowed_codes=(0,),
            ).stdout

        module = run("-c", program, str(workspace), str(placements[entry].parent))
        direct = run(str(placements[entry]), "plan", "--event", "pull_request")
        assert module == direct
        plan = json.loads(module)
        assert plan["preset"] == "pr-smoke" and plan["items_per_restorer"] == 39
        assert [x["shard"] for x in json.loads(plan["restore_matrix"])["include"]] == [0, 1, 2, 3]
        assert [x["shard"] for x in json.loads(plan["route_matrix"])["include"]] == ["route"]
        assert len(json.loads(plan["judge_matrix"])["include"]) == 3
        return module

    before = {name: (ROOT / name).read_bytes() for name in files}
    report = probe.relocation_probe(ROOT, layout, observe=observe)
    record_property("ai_readability_package_relocation", json.dumps(report, sort_keys=True))
    record_property("measurement_policy", "offline plan only; no model download or inference")
    assert report["status"] == "pass", report
    assert report["candidate_attempted"] is True, report
    assert report["mutation_plan"] == {
        "workspace_root_changed": True, "relative_paths_changed": 5,
        "contents_changed": 0, "files_removed": 0,
    }, report
    assert report["baseline_sha256"] == report["relocated_sha256"], report
    assert before == {name: (ROOT / name).read_bytes() for name in files}


@pytest.mark.parametrize("mode", ["cwd", "coordinated", "shadow", "missing-template"])
def test_relocation_ai_readability_package_model_fetcher(tmp_path, record_property, mode):
    """Exercise the real model-fetch CLI offline; a cwd shadow is not a provider asset."""
    import os
    from hashlib import sha256
    from shared import load_vendored

    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    entry = "talklib/fetch_l3_model.py"
    catalog = "shared/l3_models.toon"
    template = "shared/l3_templates/probe.jinja"
    weights, authored = b"GOOD", b"canonical template\n"
    model = {"url": "https://example.invalid/never", "bytes": len(weights),
             "sha256": sha256(weights).hexdigest(), "template": template}
    inputs = {entry: (ROOT / entry).read_bytes(),
              catalog: load_vendored("talkcompress_json_structure", "vendor/ironmate/ironlib/json_structure.py")
              .dump_toon({"test": model}).encode("utf-8"), template: authored}
    for name in ("shared/__init__.py", "vendor/cli_args.py", "vendor/ironmate/ironlib/json_structure.py",
                 *(p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "vendor/ironmate/toon_format").glob("*.py"))),
                 "vendor/makimonolib/__init__.py", "vendor/makimonolib/model_runtime.py", "vendor/makimonolib/model_prepare.py", "vendor/makimonolib/_cacherecycle.py"):
        inputs[name] = (ROOT / name).read_bytes()
    root = tmp_path / "declared"
    for name, content in inputs.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    layout = {name: name for name in inputs}
    if mode == "coordinated":
        layout = {name: "移設 コード/" + name for name in inputs}
        layout[entry] = "移設 コード/probe_pkg/model_fetch.py"
    attempts = []

    def observe(workspace, placements):
        candidate = bool(attempts)
        cwd = workspace / "別 作業" if candidate else placements[entry].parent.parent
        cwd.mkdir(exist_ok=True)
        if candidate and mode in ("shadow", "missing-template"):
            for name, data in ((catalog, b"shadow:\n"),
                               (template, b"wrong template\n")):
                path = cwd / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        # A verified cache hit avoids all network access, while a relative
        # destination must still be resolved against the caller's cwd.
        (cwd / "model.gguf").write_bytes(weights)
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update({key: str(cwd) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
        result = cli.run_command_bytes(
            cli.Command((sys.executable, "-I", "-S", "-B", str(placements[entry]), "test", "model.gguf")),
            cwd=cwd, env=cli.build_env(env, inherit=False), stdin=b"", timeout=20,
            max_output_bytes=16384, allowed_codes=(0, 1),
        )
        receipt = cwd / "model.gguf.provenance.json"
        attempts.append((workspace, result.returncode, result.stderr, receipt.is_file()))
        assert (cwd / "model.gguf").read_bytes() == weights
        if result.returncode:
            raise RuntimeError("model-fetch CLI failed")
        assert json.loads(result.stdout) == {"model_id": "test", "bytes": 4}
        observed = json.loads(receipt.read_bytes())
        assert observed == dict(model, model_id="test", sha256_verified=True,
                                template_sha256=sha256(authored).hexdigest(), reasoning="off")
        return json.dumps(observed, sort_keys=True).encode()

    report = probe.relocation_probe(root, layout, observe=observe,
                                    **({"delete_files": [template]} if mode == "missing-template" else {}))
    record_property("model_fetcher_relocation", json.dumps(report, sort_keys=True))
    assert report["candidate_attempted"] is True and len(attempts) == 2, report
    assert attempts[0][1:] == (0, b"", True)
    if mode == "missing-template":
        assert report["status"] == "deletion_failed", report
        assert attempts[1][1] == 1 and b"FileNotFoundError" in attempts[1][2]
        assert attempts[1][3] is False
    else:
        assert report["status"] == "pass", report
        assert attempts[1][1:] == (0, b"", True)
        assert report["baseline_sha256"] == report["relocated_sha256"]
        assert report["mutation_plan"]["relative_paths_changed"] == (len(inputs) if mode == "coordinated" else 0)
    assert all(not workspace.exists() for workspace, *_ in attempts)
    assert inputs == {name: (root / name).read_bytes() for name in inputs}
    assert (ROOT / entry).read_bytes() == inputs[entry]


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
    result = run_cli(ROOT / "talkcompress.py", command, "--help",
                     python_options=("-S",), cwd=ROOT, timeout=20)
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
    case = json.loads(next(line.strip() for line in parity.splitlines()
                           if line.lstrip().startswith('{"script":')))
    assert case["script"] == "talkcompress.py"
    assert case["args"][0] == "text"
    assert "workflow_dispatch:" not in workflow
    assert "  pull_request:" in workflow and "  push:" in workflow
    result = run_cli(ROOT / case["script"], *case["args"],
                     python_options=("-S",), cwd=ROOT, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip()
