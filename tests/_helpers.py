"""Shared loaders for TalkCompress tests (layers + 結合)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def isolated_env(home) -> dict[str, str]:
    """Child environment: only SYSTEMROOT / WINDIR from this process; HOME, USERPROFILE and the temp dirs at ``home``."""
    import os

    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
    env.update({key: str(home) for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR")})
    return env

def ns(**kwargs):
    """Namespace for DensityFacadeRoute transform helpers (結合テスト用)."""
    from DensityFacadeRoute import density_facade_route as c
    defaults = dict(
        key=None,
        key_file=None,
        langs=None,
        state=None,
        stats=False,
        mode="compress",
        aad="",
        lexicon=None,
        export_lexicon=None,
        no_rle=False,
        preserve_newlines=False,
        prefer_ltr=False,
        strip=False,
        no_strip=False,
        no_unique=False,
        no_etymon=False,
        no_counters=False,
        aggressive_fillers=False,
        hex_nums=False,
        hex_bare=False,
        file=None,
        out=None,
        text=None,
        pipeline=None,
        auto_machine=False,
        lex_policy=None,
        trace=False,
        jsonl=False,
        window=None,
        keep_system=False,
        pack=None,
        protect_regex=None,
        min_ratio=None,
        allow_weak=False,
        max_loss_tokens=None,
        strict_loss=False,
        budget=None,
        role_layers=None,
        auto=False,
        layer=None,
        compare=False,
        keep_articles=False,
        spelled_nums=False,
        rule_state=None,
    )
    defaults.update(kwargs)
    return c.argparse.Namespace(**defaults)


def sparse_relocation(files, observe, *, overrides=None):
    """Stage only the declared CLI files and compare observations in isolated layouts."""
    import sys
    from shared import load_vendored

    probe = load_vendored("talkcompress_xprobe", "vendor/xprobe.py")
    cli = load_vendored("talkcompress_cli_args", "vendor/cli_args.py")
    layout = {name: "移設 コード/" + name for name in files}
    layout.update(overrides or {})
    if set(layout) != set(files):
        raise ValueError("overrides must name declared files")

    def observe_layout(workspace, paths):
        cwd = workspace / "別 作業"
        cwd.mkdir()
        env = cli.build_env({"HOME": str(cwd), "USERPROFILE": str(cwd),
                             "XDG_CACHE_HOME": str(cwd / "cache")})
        for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
            env.pop(name, None)

        def run(*args, check=True):
            command = cli.Command((sys.executable, "-E", "-S",
                                   str(paths["talkcompress.py"]), *(str(arg) for arg in args)))
            result = cli.run_command(command, cwd=cwd, env=env, timeout=20,
                                     max_output_bytes=1_000_000, check=check)
            assert result.executed and not result.timed_out and not result.output_limited
            return result

        return observe(cwd, run)

    return probe.relocation_probe(ROOT, layout, observe=observe_layout)
