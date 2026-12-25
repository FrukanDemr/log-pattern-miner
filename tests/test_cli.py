import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"


class CliTests(unittest.TestCase):
    def _env(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
        return env

    def test_jsonl_file_input_masks_values_and_prints_summary(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "tiny.log"
            log_path.write_text(
                "2026-12-26T10:15:00Z nginx client=192.0.2.10 request_id=abc12345 status=200\n"
                "2026-12-26T10:15:01Z nginx client=192.0.2.11 request_id=def67890 status=200\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, "-m", "log_pattern_miner", str(log_path), "--summary"],
                cwd=PROJECT_ROOT,
                env=self._env(),
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        events = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["template_id"], events[1]["template_id"])
        self.assertIn("<IP>", events[0]["template"])
        self.assertNotIn("192.0.2.", result.stdout)
        self.assertIn("summary: lines=2 templates=1", result.stderr)

    def test_stdin_input(self):
        result = subprocess.run(
            [sys.executable, "-m", "log_pattern_miner", "-", "--format", "jsonl"],
            cwd=PROJECT_ROOT,
            env=self._env(),
            input="app ready\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        event = json.loads(result.stdout.strip())
        self.assertEqual(event["source"], "<stdin>")
        self.assertEqual(event["template"], "app ready")


if __name__ == "__main__":
    unittest.main()
