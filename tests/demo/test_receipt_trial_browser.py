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

from evaluator.receipt_review import trial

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
    document.body.textContent = "PASS";
  } catch (e) {
    document.body.textContent = String(e);
  }
}
</script>
"""


@unittest.skipUnless(CHROME, "Chrome is needed for the offline UI check")
class ReceiptTrialBrowserTests(unittest.TestCase):
    def test_enter_correct_accept_and_abstain(self):
        buffer = BytesIO()
        with Image.new("RGB", (720, 396), "white") as image:
            image.save(buffer, format="PNG")
        png = "data:image/png;base64," + b64encode(buffer.getvalue()).decode("ascii")
        rows = [dict(token=str(i), image=png, crops=[png], proposal=760 if i == 1 else None)
                for i in range(12)]
        html = escape(trial.render(rows, "A"), quote=True)
        for width in (390, 1280):
            with self.subTest(width=width), tempfile.TemporaryDirectory() as folder:
                page = Path(folder) / "probe.html"
                page.write_text(
                    '<!doctype html><body>' + PROBE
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
