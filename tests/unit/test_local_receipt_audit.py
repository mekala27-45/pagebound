import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pagebound.identity import canonical, digest, file_digest
from evaluator.receipt_review import local_audit
from evaluator.receipt_review.local_audit import audit, record


class LocalReceiptAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.root = root
        self.source = root / "receipt.png"
        self.source.write_bytes(b"synthetic source bytes")
        self.desk = root / "desk"
        self.desk.mkdir()
        self.db = root / "review.sqlite"
        (self.desk / "crop-1.png").write_bytes(b"synthetic crop bytes")
        (self.desk / "review.html").write_text("synthetic review")
        self.manifest = dict(schema_version=1, source_sha256=file_digest(self.source),
                             size=[10, 10],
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
        with closing(sqlite3.connect(self.db)) as connection, connection:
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
        with closing(sqlite3.connect(self.db)) as connection, connection:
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
                with closing(sqlite3.connect(self.db)) as connection, connection:
                    connection.execute("UPDATE reviews SET body=?",
                                       (canonical({**decision, **changes}).decode(),))
                with self.assertRaisesRegex(ValueError, "Stored decision"):
                    audit(self.desk, self.source, self.db)

    def test_audit_rejects_duplicate_json_fields_even_if_the_last_value_matches(self):
        self.decide()
        with closing(sqlite3.connect(self.db)) as connection, connection:
            body = connection.execute("SELECT body FROM reviews").fetchone()[0]
            connection.execute("UPDATE reviews SET body=?", ('{"accepted_cents":1,' + body[1:],))
        with self.assertRaisesRegex(ValueError, "Stored decision"):
            audit(self.desk, self.source, self.db)

    def test_record_refuses_duplicate_proposal_before_opening_database(self):
        path = self.desk / "evidence.json"
        path.write_bytes(b'{"proposal_cents":1,' + canonical(self.manifest)[1:])
        with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
            self.decide()
        self.assertFalse(self.db.exists())

    def test_audit_rejects_shadowed_crop_paths_but_allows_reformatted_evidence(self):
        decision = self.decide()
        path = self.desk / "evidence.json"
        pretty = json.dumps(self.manifest, indent=2)
        path.write_text(pretty, encoding="utf-8")
        self.assertEqual(audit(self.desk, self.source, self.db)["decision"], decision)
        path.write_text(pretty.replace('"file":', '"file":"other.png","file":'), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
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

    def batch(self, entries):
        path = self.root / "batch.json"
        path.write_text(json.dumps([
            {"source": str(source.relative_to(self.root)),
             "evidence": str(evidence.relative_to(self.root))}
            for evidence, source in entries
        ]), encoding="utf-8")
        return path

    def run_batch_cli(self, path):
        root = Path(__file__).resolve().parents[2]
        return subprocess.run(
            [sys.executable, "-m", "evaluator.receipt_review.local_audit",
             "audit-batch", str(path), str(self.db)],
            cwd=root, env={**os.environ, "PYTHONPATH": str(root / "src")},
            capture_output=True, text=True,
        )

    def second_receipt(self, label):
        source = self.root / f"{label}.png"
        source.write_bytes(label.encode())
        evidence = self.root / label
        evidence.mkdir()
        for name in ("review.html", "crop-1.png"):
            (evidence / name).write_bytes((self.desk / name).read_bytes())
        (evidence / "evidence.json").write_bytes(canonical({
            **self.manifest, "source_sha256": file_digest(source)
        }))
        return evidence, source

    def test_batch_lists_approved_corrected_rejected_and_pending_in_input_order(self):
        approved = self.decide()
        second = self.second_receipt("corrected")
        corrected = record(*second, self.db, "correct", 1250, "fixture", mode="test_assisted")
        third = self.second_receipt("rejected")
        rejected = record(*third, self.db, "reject", None, "fixture", mode="test_assisted")
        fourth = self.second_receipt("pending")
        path = self.batch([fourth, second, (self.desk, self.source), third])
        before = file_digest(self.db)
        result = local_audit.audit_batch(path, self.db)
        self.assertEqual(result["counts"], {"approve": 1, "correct": 1, "reject": 1, "pending": 1})
        self.assertEqual([row["decision"] for row in result["rows"]],
                         [None, corrected, approved, rejected])
        self.assertEqual(result["rows"][0]["evidence_sha256"],
                         digest(json.loads((fourth[0] / "evidence.json").read_text())))
        self.assertEqual(file_digest(self.db), before)
        self.assertEqual(local_audit.audit_batch(path, self.db), result)
        cli = self.run_batch_cli(path)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertEqual(json.loads(cli.stdout), result)

    def test_batch_never_reuses_a_decision_for_updated_evidence(self):
        self.decide()
        self.manifest["proposal_cents"] = 1235
        self.save()
        result = local_audit.audit_batch(self.batch([(self.desk, self.source)]), self.db)
        self.assertEqual(result["counts"]["pending"], 1)
        self.assertIsNone(result["rows"][0]["decision"])

    def test_batch_rejects_two_evidence_versions_for_the_same_source(self):
        self.decide()
        copied = self.second_receipt("another-version")
        copied[1].write_bytes(self.source.read_bytes())
        (copied[0] / "evidence.json").write_bytes(canonical({
            **self.manifest, "proposal_cents": 1235
        }))
        for duplicate in ((self.desk, self.source), copied):
            with self.subTest(duplicate=duplicate), self.assertRaisesRegex(
                    ValueError, "Duplicate receipt source"):
                local_audit.audit_batch(self.batch([(self.desk, self.source), duplicate]), self.db)

    def test_batch_refuses_changed_evidence_or_invalid_decision(self):
        self.decide()
        second = self.second_receipt("second")
        record(*second, self.db, "approve", None, "fixture", mode="test_assisted")
        path = self.batch([(self.desk, self.source), second])
        (second[0] / "crop-1.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Crop no longer"):
            local_audit.audit_batch(path, self.db)
        cli = self.run_batch_cli(path)
        self.assertNotEqual(cli.returncode, 0)
        self.assertIn("ValueError: Crop no longer matches evidence", cli.stderr)
        self.assertEqual(cli.stdout, "")
        (second[0] / "crop-1.png").write_bytes((self.desk / "crop-1.png").read_bytes())
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("UPDATE reviews SET body='{}'")
        with self.assertRaisesRegex(ValueError, "Stored decision"):
            local_audit.audit_batch(path, self.db)

    def test_batch_refuses_shadowed_source_without_exporting_rows(self):
        self.decide()
        path = self.root / "batch.json"
        path.write_text(
            r'[{"sour\u0063e":"other.png","source":"receipt.png","evidence":"desk"}]',
            encoding="utf-8",
        )
        result = self.run_batch_cli(path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Duplicate JSON field", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_invalid_crop_collections_fail_before_recording(self):
        for crops in (None, {}, "x", [None], [1], [[]], [{}]):
            with self.subTest(crops=crops):
                self.manifest["crops"] = crops
                self.save()
                with self.assertRaisesRegex(ValueError, "Invalid crop"):
                    self.decide()
                self.assertFalse(self.db.exists())

    def test_boolean_and_float_schema_versions_cannot_authorize_a_review(self):
        for version in (True, 1.0):
            with self.subTest(version=version):
                self.manifest["schema_version"] = version
                self.save()
                with self.assertRaisesRegex(ValueError, "Unknown evidence schema"):
                    self.decide()
                self.assertFalse(self.db.exists())

    def test_record_rejects_noninteger_or_invalid_raster_dimensions(self):
        for size in (None, [], [0, 10], [10, -1], [True, 10], [10.0, 10],
                     [10, 10, 10], "10,10"):
            with self.subTest(size=size):
                self.manifest["size"] = size
                self.save()
                with self.assertRaisesRegex(ValueError, "Invalid raster dimensions"):
                    self.decide()
                self.assertFalse(self.db.exists())

    def test_record_rejects_crop_bounds_outside_declared_raster(self):
        for bounds in (None, [0, 0, 10], [-1, 0, 10, 10], [0, 0, 11, 10],
                       [0, 0, 10, 11], [5, 0, 5, 10], [0, 6, 10, 5],
                       [False, 0, 10, 10], [0, 0, 9.5, 10]):
            with self.subTest(bounds=bounds):
                self.manifest["crops"][0]["bounds"] = bounds
                self.save()
                with self.assertRaisesRegex(ValueError, "Invalid crop bounds"):
                    self.decide()
                self.assertFalse(self.db.exists())

    def test_batch_refuses_out_of_bounds_pending_receipt_without_exporting(self):
        self.decide()
        second = self.second_receipt("invalid-bounds")
        evidence_path = second[0] / "evidence.json"
        manifest = json.loads(evidence_path.read_text())
        manifest["crops"][0]["bounds"] = [0, 0, 10, 11]
        evidence_path.write_bytes(canonical(manifest))
        path = self.batch([(self.desk, self.source), second])
        result = self.run_batch_cli(path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid crop bounds", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_batch_rejects_invalid_manifest_and_does_not_create_database(self):
        path = self.batch([(self.desk, self.source)])
        with self.assertRaisesRegex(ValueError, "No review database"):
            local_audit.audit_batch(path, self.db)
        self.assertFalse(self.db.exists())
        self.decide()
        for bad in ({}, [], [None], [{"source": "receipt.png"}],
                    [{"source": "", "evidence": "desk"}]):
            path.write_text(json.dumps(bad))
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Batch manifest"):
                local_audit.audit_batch(path, self.db)


if __name__ == "__main__":
    unittest.main()
