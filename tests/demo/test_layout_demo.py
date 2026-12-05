"""End-to-end replay checks; needs only the documented PDF rendering dependencies."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class LayoutDemoTests(unittest.TestCase):
    def demo(self, query, output, hash_seed="1"):
        completed = subprocess.run(
            [sys.executable, "scripts/demo_layout_review.py", "--query", query,
             "--output", str(output)], cwd=ROOT, capture_output=True, text=True,
            timeout=30, check=True,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
        )
        report = json.loads(completed.stdout)
        self.assertEqual(report, json.loads((output / "review.json").read_text()))
        self.assertTrue((output / "probe-digital.png").is_file())
        self.assertEqual(report["execution_mode"], "retained_probe_replay")
        self.assertFalse(report["fresh_model_inference"])
        self.assertEqual(report["benchmark_trials"], 0)
        return report

    def test_retained_table_is_searchable_and_replay_is_repeatable(self):
        with tempfile.TemporaryDirectory() as temp:
            first = self.demo("SYN-PROBE pressure", Path(temp) / "first", "1")
            second = self.demo("SYN-PROBE pressure", Path(temp) / "second", "2")
            self.assertEqual(first, second)
            self.assertEqual(first["status"], "evidence_found")
            self.assertEqual(first["regions_indexed"], 2)
            match = first["matches"][0]
            self.assertEqual(match["kind"], "tables")
            self.assertIn("SYN-PROBE", match["text"])
            self.assertEqual(match["page_id"], "PROBE-p0")
            self.assertEqual(match["converted_page_number"], 1)
            self.assertEqual(len(match["cells"]), 6)

    def test_unmatched_query_returns_no_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            report = self.demo("voltage", Path(temp))
            self.assertEqual(report["status"], "insufficient_evidence")
            self.assertEqual(report["matches"], [])
