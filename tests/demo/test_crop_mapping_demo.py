"""Run the public no-dependency crop mapping example as a user would."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]


class CropDemoTests(unittest.TestCase):
    def test_two_separate_crops_bind_to_original_pages(self):
        result = subprocess.run(
            [sys.executable, "scripts/demo_crop_mapping.py"], cwd=ROOT,
            capture_output=True, text=True, timeout=10, check=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["execution_mode"], "authored_coordinate_simulation")
        self.assertFalse(report["fresh_model_inference"])
        self.assertFalse(report["admission_ready_evidence"])
        self.assertEqual(report["benchmark_trials"], 0)
        self.assertEqual([r["page_id"] for r in report["mappings"]], ["SYN-CROP-p0", "SYN-CROP-p1"])
        for row in report["mappings"]:
            self.assertEqual(row["converted_page_number"], 1)
            self.assertEqual(row["polygon"], [[80, 120], [120, 120], [120, 160], [80, 160]])
