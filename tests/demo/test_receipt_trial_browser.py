"""Use the runner's Chrome if available. No network, model or real receipt needed."""

from base64 import b64encode
from html import escape
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from evaluator.receipt_review import trial, trial_report

CHROME = shutil.which("google-chrome") or shutil.which("chromium")
# An iframe controls the viewport even when headless Chrome enforces a minimum window size.
PROBE = """
<script>
function check(frame) {
  const doc = frame.contentDocument;
  const get = id => doc.getElementById(id);
  const assert = (condition, message) => { if (!condition) throw Error(message); };
  function fits() {
    assert(doc.documentElement.scrollWidth <= frame.clientWidth, "horizontal overflow");
  }
  try {
    fits();
    /* actions */
    document.body.textContent = "PASS";
  } catch (e) {
    document.body.textContent = String(e);
  }
}
</script>
"""


ENTRY = """
    get("start").click();
    assert(get("aid").hidden, "manual trial revealed assistance");
    fits();
    get("zoom").click();
    assert(get("zoomed").open, "enlargement did not open");
    get("close").click();
    get("total").value = "3.456";
    get("save").click();
    assert(get("error").textContent.length > 0, "accepted fractional cent");
    get("total").value = "3.45";
    get("save").click();
    assert(!get("aid").hidden && get("proposal").textContent === "7.60", "missing proposal");
    fits();
    get("accept").click();
    get("reject").click();
    assert(get("accept").hidden, "approved missing proposal");
    for (let i=3; i<12; i++) get("reject").click();
    assert(!get("finish").hidden && get("summary").textContent.startsWith("2 totals"), "bad totals");
    fits();
"""

REPORT = """
    const select = key => {
      get("filter").value = key;
      get("filter").onchange();
      fits();
    };
    assert(get("case").textContent === "Receipt 02", "did not open first OCR error");
    assert(get("timing").hidden, "scripted timing exposed");
    assert(get("paired").textContent.includes("assistance: 2"), "incorrect paired changes");
    assert(get("fills").textContent.includes("2 exact · 1 wrong · 1 unverified"), "bad fill counts");
    select("fill");
    assert(get("position").textContent === "1 of 4", "missing fill");
    assert(get("reference").textContent === "Unknown", "invented reference");
    get("next").click();
    assert(get("reference").textContent === "91.40", "wrong receipt");
    assert(get("note").textContent.includes("wrong amount"), "missed wrong fill");
    get("cropLabel").click();
    assert(get("crops").children.length === 1, "missing evidence");
    fits();
    select("wrong");
    assert(get("position").textContent === "1 of 2", "unknown entry counted wrong");
    get("next").click();
    assert(get("case").textContent === "Receipt 09" && get("next").disabled, "bad boundary");
    get("prev").click();
    assert(get("prev").disabled, "bad reverse boundary");
    get("matrix").querySelector("button").click();
    assert(get("filter").value === "all" && get("case").textContent === "Receipt 01", "tile mismatch");
    fits();
"""


@unittest.skipUnless(CHROME, "Chrome is needed for the offline UI check")
class ReceiptTrialBrowserTests(unittest.TestCase):
    def image(self):
        buffer = BytesIO()
        with Image.new("RGB", (720, 396), "white") as image:
            image.save(buffer, format="PNG")
        return "data:image/png;base64," + b64encode(buffer.getvalue()).decode("ascii")

    def test_enter_correct_accept_and_abstain(self):
        png = self.image()
        rows = [dict(token=str(i), image=png, crops=[png], proposal=760 if i == 1 else None)
                for i in range(12)]
        self.check_viewports(trial.render(rows, "A"), ENTRY)

    def test_organizer_compares_matched_receipts(self):
        png = self.image()
        proposals = [2150, 3100, None, 106800, None, None, None, None, 16000, 4899, 201035, None]
        rows = [
            dict(token=case["id"], image=png, crops=[png], proposal=value,
                 reference=case["reference_cents"], source_sha256="a" * 64, evidence_sha256="b" * 64)
            for case, value in zip(trial.plan()["cases"], proposals, strict=True)
        ]
        report = trial_report.summarize(rows, trial_report.example_exports(rows))
        self.check_viewports(trial_report.render(report), REPORT)

    def check_viewports(self, page_html, actions):
        html = escape(page_html, quote=True)
        for width in (390, 1280):
            with self.subTest(width=width), tempfile.TemporaryDirectory() as folder:
                page = Path(folder) / "probe.html"
                page.write_text(
                    '<!doctype html><body>' + PROBE.replace('/* actions */', actions)
                    + f'<iframe width="{width}" height="850" onload="check(this)" srcdoc="{html}"></iframe>',
                    encoding="utf-8")
                result = subprocess.run(
                    [CHROME, "--headless", "--disable-gpu", "--no-first-run",
                     "--disable-background-networking", f"--user-data-dir={folder}/profile",
                     "--dump-dom", page.as_uri()],
                    timeout=30, check=True, capture_output=True, text=True)
                self.assertIn("<body>PASS</body>", result.stdout[-300:])


if __name__ == "__main__":
    unittest.main()
