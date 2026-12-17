"""Both existing launch paths share MAKIMONO's bounded loopback probe."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from talklib import model_jobs
from talklib import ai_readability as air, fetch_l3_model


class ModelReadiness(unittest.TestCase):
    def test_svg_start_delegates_ownership_and_preserves_timeout(self):
        runtime = fetch_l3_model.model_runtime()
        for healthy in (True, False):
            failure = None if healthy else runtime.ModelRuntimeError("timeout")
            with self.subTest(healthy=healthy), patch.object(runtime, "start_detached_model") as start, patch.object(
                runtime.LocalModelClient, "wait_ready", side_effect=failure
            ) as wait:
                status = model_jobs.cmd_svg_l3_start(
                    model=next(iter(fetch_l3_model.load())), llama_image="fixture", llama_context="64")
                wait.assert_called_once_with(timeout=180)
                self.assertEqual(status, 0 if healthy else 1)
                start.assert_called_once()
                self.assertTrue(start.call_args.kwargs["container"])

    def test_air_fails_fast_on_early_exit_and_cleans_up(self):
        runtime = fetch_l3_model.model_runtime()
        proc = Mock()
        proc.poll.return_value = 1
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "model.gguf").write_bytes(b"fixture")
            log = root / "server.log"
            with patch.object(runtime, "start_detached_model", return_value=proc), patch.object(air, "stop") as stop:
                with self.assertRaisesRegex(runtime.ModelRuntimeError, "exited"):
                    air.serve(next(iter(fetch_l3_model.load())), root, root / "server", log)
            stop.assert_called_once_with(log)
