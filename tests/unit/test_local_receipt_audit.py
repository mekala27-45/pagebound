import sqlite3
import tempfile
import unittest
from pathlib import Path

from pagebound.identity import canonical, digest, file_digest
from evaluator.receipt_review.local_audit import audit, record


class LocalReceiptAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / "receipt.png"
        self.source.write_bytes(b"synthetic source bytes")
        self.desk = root / "desk"
        self.desk.mkdir()
        self.db = root / "review.sqlite"
        (self.desk / "crop-1.png").write_bytes(b"synthetic crop bytes")
        (self.desk / "review.html").write_text("synthetic review")
        self.manifest = dict(schema_version=1, source_sha256=file_digest(self.source),
                             proposal_cents=1234, plan={"fixture": True},
                             plan_sha256=digest({"fixture": True}), raster_sha256="a" * 64,
                             extraction_sha256="b" * 64, report_sha256=file_digest(self.desk / "review.html"),
                             crops=[dict(file="crop-1.png", bounds=[0, 0, 10, 10],
                                         sha256=file_digest(self.desk / "crop-1.png"))])
        self.save()

    def save(self):
        (self.desk / "evidence.json").write_bytes(canonical(self.manifest))

    def decide(self, action="approve", cents=None):
        return record(self.desk, self.source, self.db, action, cents, "fixture",
                      mode="test_assisted")

    def test_retry_and_reopen_return_original_decision(self):
        first = self.decide()
        self.assertEqual(first, self.decide())
        with sqlite3.connect(self.db) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM reviews").fetchone()[0], 1)
        self.assertEqual(audit(self.desk, self.source, self.db)["decision"], first)
        self.assertEqual(first["accepted_cents"], 1234)
        with self.assertRaisesRegex(ValueError, "different decision"):
            self.decide("correct", 1235)

    def test_audit_rejects_another_receipts_decision_under_the_right_key(self):
        first = self.decide()
        self.source.write_bytes(b"second receipt with the same proposed total")
        self.manifest["source_sha256"] = file_digest(self.source)
        self.save()
        second = self.decide("reject")
        with sqlite3.connect(self.db) as connection:
            connection.execute(
                "UPDATE reviews SET body=(SELECT body FROM reviews WHERE evidence=?) "
                "WHERE evidence=?", (first["evidence_sha256"], second["evidence_sha256"])
            )
        with self.assertRaisesRegex(ValueError, "Stored decision"):
            audit(self.desk, self.source, self.db)

    def test_audit_rechecks_stored_amounts_and_provenance(self):
        decision = self.decide()
        decision.pop("recorded_at")
        for changes in ({"accepted_cents": 1200}, {"proposal_cents": 1200},
                        {"source_sha256": "c" * 64}, {"action": "reject"},
                        {"execution_mode": "unknown"}, {"reviewer": " "}):
            with self.subTest(changes=changes):
                with sqlite3.connect(self.db) as connection:
                    connection.execute("UPDATE reviews SET body=?",
                                       (canonical({**decision, **changes}).decode(),))
                with self.assertRaisesRegex(ValueError, "Stored decision"):
                    audit(self.desk, self.source, self.db)

    def test_audit_rejects_duplicate_json_fields_even_if_the_last_value_matches(self):
        self.decide()
        with sqlite3.connect(self.db) as connection:
            body = connection.execute("SELECT body FROM reviews").fetchone()[0]
            connection.execute("UPDATE reviews SET body=?", ('{"accepted_cents":1,' + body[1:],))
        with self.assertRaisesRegex(ValueError, "Stored decision"):
            audit(self.desk, self.source, self.db)

    def test_audit_round_trips_correction_and_rejection(self):
        corrected = self.decide("correct", 1250)
        self.assertEqual(audit(self.desk, self.source, self.db)["decision"], corrected)
        self.manifest["proposal_cents"] = None
        self.save()
        rejected = self.decide("reject")
        self.assertEqual(audit(self.desk, self.source, self.db)["decision"], rejected)

    def test_changed_source_or_crop_refused(self):
        self.decide()
        self.source.write_bytes(b"changed receipt")
        with self.assertRaisesRegex(ValueError, "Source no longer"):
            self.decide()
        with self.assertRaisesRegex(ValueError, "Source no longer"):
            audit(self.desk, self.source, self.db)
        self.source.write_bytes(b"synthetic source bytes")
        (self.desk / "crop-1.png").write_bytes(b"changed crop")
        with self.assertRaisesRegex(ValueError, "Crop no longer"):
            self.decide()

    def test_changed_plan_rejected(self):
        self.manifest["plan"]["fixture"] = False
        self.save()
        with self.assertRaisesRegex(ValueError, "OCR plan changed"):
            self.decide()

    def test_new_evidence_requires_its_own_decision(self):
        original = self.decide()
        self.manifest["proposal_cents"] = 1235
        self.save()
        with self.assertRaisesRegex(ValueError, "No decision"):
            audit(self.desk, self.source, self.db)
        new = self.decide("correct", 1236)
        self.assertNotEqual(new["evidence_sha256"], original["evidence_sha256"])
        self.assertEqual(new["accepted_cents"], 1236)

    def test_no_proposal_requires_explicit_correction_or_rejection(self):
        self.manifest["proposal_cents"] = None
        self.save()
        with self.assertRaisesRegex(ValueError, "existing proposal"):
            self.decide()
        with self.assertRaises(ValueError):
            self.decide("correct", True)
        with self.assertRaises(ValueError):
            self.decide("reject", 1200)
        self.assertIsNone(self.decide("reject")["accepted_cents"])


if __name__ == "__main__":
    unittest.main()
