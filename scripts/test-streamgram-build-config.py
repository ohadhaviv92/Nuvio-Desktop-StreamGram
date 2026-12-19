#!/usr/bin/env python3
"""Verify credential opt-in, stale-value removal and runtime environment handoff."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("config", ROOT / "scripts/streamgram-build-config.py")
config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config)
SYNTHETIC = {"TELEGRAM_API_ID": "12345", "TELEGRAM_API_HASH": "a" * 32,
             "TMDB_BEARER_TOKEN": "synthetic-token-not-a-real-secret"}


class BuildConfigurationTest(unittest.TestCase):
    def test_default_ignores_file_and_environment_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "streamgram.env.local").write_text("invalid file ignored when opted out")
            result = config.build_config(SYNTHETIC, root)
            self.assertEqual(result["STREAMGRAM_EMBEDDED"], "1")
            self.assertTrue(all(result[key] == "" for key in SYNTHETIC))

    def test_opt_in_file_and_environment_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "credentials.env"
            file.write_text("# test\n" + "\n".join(f'{key}="{value}"' for key, value in SYNTHETIC.items())
                            + "\nSTREAMGRAM_EMBEDDED_SHOW_ENV_CREDENTIALS=1\n")
            result = config.build_config({"STREAMGRAM_BUNDLE_CREDENTIALS": "1", "STREAMGRAM_ENV_FILE": str(file),
                                          "TMDB_BEARER_TOKEN": "environment-override"})
            self.assertEqual(result["TELEGRAM_API_HASH"], SYNTHETIC["TELEGRAM_API_HASH"])
            self.assertEqual(result["TMDB_BEARER_TOKEN"], "environment-override")
            self.assertEqual(result[config.VISIBILITY], "1")

    def test_missing_invalid_and_unknown_values_fail_without_exposing_values(self):
        for changes in ({"TMDB_BEARER_TOKEN": ""}, {"TELEGRAM_API_ID": "not-a-number"},
                        {"TELEGRAM_API_HASH": "secret-invalid-hash"}, {config.VISIBILITY: "true"}):
            with self.subTest(changes=list(changes)):
                with self.assertRaises(ValueError) as raised:
                    config.build_config({**SYNTHETIC, "STREAMGRAM_BUNDLE_CREDENTIALS": "1", **changes}, Path('/nonexistent'))
                self.assertNotIn("secret-invalid-hash", str(raised.exception))
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "streamgram.env.local"
            file.write_text("SESSION_STRING=never-bundle\n")
            with self.assertRaisesRegex(ValueError, "Unsupported entry"):
                config.build_config({"STREAMGRAM_BUNDLE_CREDENTIALS": "1"}, Path(directory))

    def test_runtime_handoff_clears_credentials_when_switching_to_clean_build(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "build-environment.json"
            module = str(ROOT / "streamgram/build-environment.cjs")
            for enabled in ("1", "0"):
                values = config.build_config({**SYNTHETIC, "STREAMGRAM_BUNDLE_CREDENTIALS": enabled}, Path(directory))
                file.write_text(json.dumps(values))
                script = "const apply = require(process.argv[1]).applyBuildEnvironment; const env = {TELEGRAM_API_ID:'stale',TELEGRAM_API_HASH:'stale',TMDB_BEARER_TOKEN:'stale'}; apply(process.argv[2], env); console.log(JSON.stringify(env));"
                actual = json.loads(subprocess.check_output(["node", "-e", script, module, directory], text=True))
                self.assertEqual(actual, values)


if __name__ == "__main__":
    unittest.main()
