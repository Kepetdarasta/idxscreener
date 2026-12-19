import unittest
from datetime import datetime, timezone

from src.universe.idx_universe import extract_directory_rows, normalize_directory
from src.universe.snapshot import build_directory_snapshot, serialize_directory_snapshot
from src.universe.pagination import assemble_directory_pages


class IdxUniverseParserTests(unittest.TestCase):
    def test_normalizes_directory_metadata_and_fails_closed_on_security_type(self):
        rows = normalize_directory(
            {"data": [{
                "KodeEmiten": " abcd ",
                "NamaEmiten": "PT Contoh Tbk",
                "TanggalPencatatan": "2020-01-02",
                "JumlahSaham": 1000000,
                "PapanPencatatan": "Utama",
                "EfekEmiten_Saham": True,
                "EfekEmiten_ETF": False,
                "EfekEmiten_EBA": False,
                "EfekEmiten_SPEI": False,
                "EfekEmiten_Obligasi": False,
                "JenisEmiten": None,
            }]},
            retrieved_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        self.assertEqual(rows[0]["stock_code"], "ABCD")
        self.assertEqual(rows[0]["stock_name"], "PT Contoh Tbk")
        self.assertEqual(rows[0]["listing_board"], "Utama")
        self.assertEqual(rows[0]["issuer_security_flags"]["share"], True)
        self.assertEqual(rows[0]["issuer_security_flags"]["etf"], False)
        self.assertIsNone(rows[0]["issuer_type_label"])
        self.assertIsNone(rows[0]["instrument_type"])
        self.assertEqual(rows[0]["instrument_type_status"], "REVIEW_REQUIRED")
        self.assertEqual(rows[0]["listing_status"], "UNVERIFIED")
        self.assertEqual(rows[0]["price_data_status"], "NOT_CHECKED")

    def test_security_flags_are_not_coerced_from_strings(self):
        rows = normalize_directory([{
            "KodeEmiten": "ABCD",
            "NamaEmiten": "PT A",
            "EfekEmiten_Saham": "true",
            "EfekEmiten_ETF": 0,
        }])
        self.assertIsNone(rows[0]["issuer_security_flags"]["share"])
        self.assertIsNone(rows[0]["issuer_security_flags"]["etf"])
        self.assertEqual(rows[0]["instrument_type_status"], "REVIEW_REQUIRED")

    def test_accepts_idx_style_records_total_envelope(self):
        rows = extract_directory_rows({
            "recordsTotal": 1,
            "data": [{"KodeEmiten": "ABCD", "NamaEmiten": "PT A"}],
        })
        self.assertEqual(len(rows), 1)

    def test_accepts_paginated_directory_response(self):
        rows = extract_directory_rows({
            "start": 0,
            "length": 1,
            "recordsTotal": 944,
            "recordsFiltered": 944,
            "data": [{"KodeEmiten": "ABCD", "NamaEmiten": "PT A"}],
        })
        self.assertEqual(len(rows), 1)

    def test_rejects_page_beyond_records_total(self):
        with self.assertRaisesRegex(ValueError, "page exceeds recordsTotal"):
            extract_directory_rows({
                "start": 2,
                "recordsTotal": 2,
                "data": [{"KodeEmiten": "ABCD", "NamaEmiten": "PT A"}],
            })

    def test_rejects_non_integer_pagination_metadata(self):
        with self.assertRaisesRegex(ValueError, "pagination metadata"):
            extract_directory_rows({
                "recordsTotal": "unknown",
                "data": [{"KodeEmiten": "ABCD", "NamaEmiten": "PT A"}],
            })

    def test_assembles_complete_paginated_directory(self):
        pages = [
            {"start": 0, "recordsTotal": 3, "recordsFiltered": 3,
             "data": [{"KodeEmiten": "AAA"}, {"KodeEmiten": "BBB"}]},
            {"start": 2, "recordsTotal": 3, "recordsFiltered": 3,
             "data": [{"KodeEmiten": "CCC"}]},
        ]
        rows = assemble_directory_pages(pages)
        self.assertEqual([row["KodeEmiten"] for row in rows], ["AAA", "BBB", "CCC"])

    def test_rejects_missing_page_in_paginated_directory(self):
        pages = [
            {"start": 0, "recordsTotal": 3, "recordsFiltered": 3,
             "data": [{"KodeEmiten": "AAA"}]},
            {"start": 2, "recordsTotal": 3, "recordsFiltered": 3,
             "data": [{"KodeEmiten": "CCC"}]},
        ]
        with self.assertRaisesRegex(ValueError, "not contiguous"):
            assemble_directory_pages(pages)

    def test_rejects_duplicate_codes_across_pages(self):
        pages = [
            {"start": 0, "recordsTotal": 2, "recordsFiltered": 2,
             "data": [{"KodeEmiten": "AAA"}]},
            {"start": 1, "recordsTotal": 2, "recordsFiltered": 2,
             "data": [{"KodeEmiten": "aaa"}]},
        ]
        with self.assertRaisesRegex(ValueError, "duplicate issuer code"):
            assemble_directory_pages(pages)

    def test_rejects_changed_totals_between_pages(self):
        pages = [
            {"start": 0, "recordsTotal": 2, "recordsFiltered": 2,
             "data": [{"KodeEmiten": "AAA"}]},
            {"start": 1, "recordsTotal": 3, "recordsFiltered": 3,
             "data": [{"KodeEmiten": "BBB"}]},
        ]
        with self.assertRaisesRegex(ValueError, "totals changed"):
            assemble_directory_pages(pages)

    def test_accepts_direct_list(self):
        self.assertEqual(extract_directory_rows([{"Kode": "ABCD"}]), [{"Kode": "ABCD"}])

    def test_rejects_empty_response(self):
        with self.assertRaises(ValueError):
            normalize_directory({"data": []})

    def test_rejects_unknown_response_envelope(self):
        with self.assertRaises(ValueError):
            normalize_directory({"items": [{"Kode": "ABCD"}]})

    def test_rejects_missing_code_or_name(self):
        with self.assertRaises(ValueError):
            normalize_directory([{"KodeEmiten": "ABCD"}])

    def test_rejects_duplicate_issuer_codes(self):
        with self.assertRaises(ValueError):
            normalize_directory([
                {"KodeEmiten": "ABCD", "NamaEmiten": "PT A"},
                {"KodeEmiten": "abcd", "NamaEmiten": "PT A"},
            ])

    def test_rejects_non_object_rows(self):
        with self.assertRaises(ValueError):
            normalize_directory([{"KodeEmiten": "ABCD", "NamaEmiten": "PT A"}, "bad"])


    def test_pipeline_assembles_normalizes_and_builds_snapshot(self):
        from src.universe.pipeline import build_snapshot_from_directory_pages

        retrieved_at = datetime(2026, 12, 13, 11, 0, tzinfo=timezone.utc)
        pages = [
            {"start": 0, "recordsTotal": 2, "recordsFiltered": 2,
             "data": [
                 {"KodeEmiten": "AAA", "NamaEmiten": "PT A", "EfekEmiten_Saham": True},
             ]},
            {"start": 1, "recordsTotal": 2, "recordsFiltered": 2,
             "data": [
                 {"KodeEmiten": "BBB", "NamaEmiten": "PT B", "EfekEmiten_Saham": False},
             ]},
        ]
        snapshot = build_snapshot_from_directory_pages(
            pages,
            source_url="https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham",
            retrieved_at=retrieved_at,
        )
        self.assertEqual(snapshot["record_count"], 2)
        self.assertEqual([r["stock_code"] for r in snapshot["records"]], ["AAA", "BBB"])
        self.assertEqual(snapshot["records"][0]["source_retrieved_at"], retrieved_at.isoformat())
        self.assertTrue(all(r["instrument_type"] is None for r in snapshot["records"]))
        self.assertTrue(all(r["instrument_type_status"] == "REVIEW_REQUIRED" for r in snapshot["records"]))
        self.assertEqual(snapshot["records_sha256"], build_snapshot_from_directory_pages(
            pages,
            source_url="https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham",
            retrieved_at=retrieved_at,
        )["records_sha256"])

    def test_pipeline_rejects_incomplete_pages(self):
        from src.universe.pipeline import build_snapshot_from_directory_pages

        with self.assertRaisesRegex(ValueError, "not contiguous"):
            build_snapshot_from_directory_pages(
                [
                    {"start": 0, "recordsTotal": 2, "recordsFiltered": 2,
                     "data": [{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}]},
                    {"start": 2, "recordsTotal": 2, "recordsFiltered": 2,
                     "data": [{"KodeEmiten": "BBB", "NamaEmiten": "PT B"}]},
                ],
                source_url="https://www.idx.co.id/example",
                retrieved_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
            )


    def test_universe_audit_report_summarizes_without_classifying(self):
        from src.universe.audit_report import build_universe_audit_report

        records = normalize_directory([
            {"KodeEmiten": "AAA", "NamaEmiten": "PT A", "PapanPencatatan": "Utama",
             "EfekEmiten_Saham": True},
            {"KodeEmiten": "BBB", "NamaEmiten": "PT B", "PapanPencatatan": "Pengembangan",
             "EfekEmiten_Saham": False},
        ], retrieved_at=datetime(2026, 12, 13, tzinfo=timezone.utc))
        report = build_universe_audit_report(records)
        self.assertEqual(report["record_count"], 2)
        self.assertEqual(report["review_required_count"], 2)
        self.assertEqual(report["ordinary_share_verified_count"], 0)
        self.assertEqual(report["listing_board_counts"], {"Pengembangan": 1, "Utama": 1})
        self.assertEqual(report["issuer_security_flag_counts"]["share"],
                         {"true": 1, "false": 1, "unknown": 0})
        self.assertIn("does not infer", report["note"])

    def test_universe_audit_report_rejects_empty_or_invalid_records(self):
        from src.universe.audit_report import build_universe_audit_report

        with self.assertRaises(ValueError):
            build_universe_audit_report([])
        with self.assertRaises(ValueError):
            build_universe_audit_report([{"stock_code": "AAA"}, None])


    def test_snapshot_diff_reports_added_removed_and_field_changes(self):
        from src.universe.diff import diff_universe_snapshots

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        previous_records = normalize_directory([
            {"KodeEmiten": "AAA", "NamaEmiten": "PT A", "PapanPencatatan": "Utama"},
            {"KodeEmiten": "BBB", "NamaEmiten": "PT B", "PapanPencatatan": "Pengembangan"},
        ], retrieved_at=stamp)
        current_records = normalize_directory([
            {"KodeEmiten": "AAA", "NamaEmiten": "PT A Baru", "PapanPencatatan": "Akselerasi"},
            {"KodeEmiten": "CCC", "NamaEmiten": "PT C", "PapanPencatatan": "Utama"},
        ], retrieved_at=stamp)
        previous = build_directory_snapshot(
            previous_records, source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        current = build_directory_snapshot(
            current_records, source_url="https://www.idx.co.id/example", retrieved_at=stamp)

        diff = diff_universe_snapshots(previous, current)
        self.assertEqual(diff["added"], ["CCC"])
        self.assertEqual(diff["removed"], ["BBB"])
        self.assertEqual(diff["unchanged_count"], 0)
        self.assertEqual(diff["changed"][0]["stock_code"], "AAA")
        self.assertEqual(diff["changed"][0]["changes"]["stock_name"]["after"], "PT A Baru")
        self.assertEqual(diff["changed"][0]["changes"]["listing_board"]["after"], "Akselerasi")

    def test_snapshot_diff_rejects_tampered_snapshot(self):
        from src.universe.diff import diff_universe_snapshots

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        snapshot = build_directory_snapshot(
            normalize_directory([{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}],
                                retrieved_at=stamp),
            source_url="https://www.idx.co.id/example",
            retrieved_at=stamp,
        )
        snapshot["records"][0]["stock_name"] = "tampered"
        with self.assertRaisesRegex(ValueError, "checksum"):
            diff_universe_snapshots(snapshot, snapshot)


    def test_change_history_entry_is_deterministic_and_verifiable(self):
        from src.universe.history import (
            build_change_history_entry, serialize_change_history_entry,
        )

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        before = build_directory_snapshot(
            normalize_directory([
                {"KodeEmiten": "AAA", "NamaEmiten": "PT A"},
                {"KodeEmiten": "BBB", "NamaEmiten": "PT B"},
            ], retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        after = build_directory_snapshot(
            normalize_directory([
                {"KodeEmiten": "AAA", "NamaEmiten": "PT A Updated"},
                {"KodeEmiten": "CCC", "NamaEmiten": "PT C"},
            ], retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)

        entry = build_change_history_entry(before, after)
        self.assertEqual(entry["added"], ["CCC"])
        self.assertEqual(entry["removed"], ["BBB"])
        self.assertEqual(entry["changed"][0]["stock_code"], "AAA")
        serialized = serialize_change_history_entry(entry)
        self.assertIn('"event_sha256"', serialized)
        self.assertEqual(entry["event_sha256"],
                         build_change_history_entry(before, after)["event_sha256"])

    def test_change_history_rejects_tampering(self):
        from src.universe.history import (
            build_change_history_entry, serialize_change_history_entry,
        )

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        snap = build_directory_snapshot(
            normalize_directory([{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}],
                                retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        entry = build_change_history_entry(snap, snap)
        entry["added"].append("FAKE")
        with self.assertRaisesRegex(ValueError, "checksum"):
            serialize_change_history_entry(entry)


    def test_universe_audit_artifact_bundles_and_verifies_components(self):
        from src.universe.artifact import (
            build_universe_audit_artifact, serialize_universe_audit_artifact,
        )

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        previous = build_directory_snapshot(
            normalize_directory([
                {"KodeEmiten": "AAA", "NamaEmiten": "PT A"},
                {"KodeEmiten": "BBB", "NamaEmiten": "PT B"},
            ], retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        current = build_directory_snapshot(
            normalize_directory([
                {"KodeEmiten": "AAA", "NamaEmiten": "PT A Updated"},
                {"KodeEmiten": "CCC", "NamaEmiten": "PT C"},
            ], retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)

        artifact = build_universe_audit_artifact(previous, current)
        self.assertEqual(artifact["current_audit_report"]["record_count"], 2)
        self.assertEqual(artifact["snapshot_diff"]["added"], ["CCC"])
        self.assertEqual(artifact["snapshot_diff"]["removed"], ["BBB"])
        self.assertEqual(artifact["change_history_entry"]["added"], ["CCC"])
        serialized = serialize_universe_audit_artifact(artifact)
        self.assertIn('"artifact_sha256"', serialized)

    def test_universe_audit_artifact_rejects_tampering(self):
        from src.universe.artifact import (
            build_universe_audit_artifact, serialize_universe_audit_artifact,
        )

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        snap = build_directory_snapshot(
            normalize_directory([{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}],
                                retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        artifact = build_universe_audit_artifact(snap, snap)
        artifact["current_audit_report"]["record_count"] = 99
        with self.assertRaisesRegex(ValueError, "artifact checksum"):
            serialize_universe_audit_artifact(artifact)


    def test_universe_audit_export_is_portable_and_verifiable(self):
        from src.universe.artifact import build_universe_audit_artifact
        from src.universe.export import (
            build_universe_audit_export, validate_universe_audit_export,
        )

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        previous = build_directory_snapshot(
            normalize_directory([{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}],
                                retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        current = build_directory_snapshot(
            normalize_directory([
                {"KodeEmiten": "AAA", "NamaEmiten": "PT A"},
                {"KodeEmiten": "BBB", "NamaEmiten": "PT B"},
            ], retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        artifact = build_universe_audit_artifact(previous, current)
        export = build_universe_audit_export(artifact)
        payload = validate_universe_audit_export(export)
        self.assertTrue(export["filename"].endswith(".json"))
        self.assertEqual(export["media_type"], "application/json; charset=utf-8")
        self.assertEqual(len(payload.encode("utf-8")), export["byte_length"])

    def test_universe_audit_export_rejects_modified_payload(self):
        from src.universe.artifact import build_universe_audit_artifact
        from src.universe.export import (
            build_universe_audit_export, validate_universe_audit_export,
        )

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        snap = build_directory_snapshot(
            normalize_directory([{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}],
                                retrieved_at=stamp),
            source_url="https://www.idx.co.id/example", retrieved_at=stamp)
        export = build_universe_audit_export(build_universe_audit_artifact(snap, snap))
        export["payload"] += " "
        with self.assertRaisesRegex(ValueError, "byte_length|checksum"):
            validate_universe_audit_export(export)


    def test_official_directory_capture_manifest_is_verifiable(self):
        from src.universe.capture import (
            build_directory_capture_manifest, validate_directory_capture_manifest,
        )

        stamp = datetime(2026, 12, 13, 11, 0, tzinfo=timezone.utc)
        pages = [{
            "start": 0, "recordsTotal": 1, "recordsFiltered": 1,
            "data": [{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}],
        }]
        manifest = build_directory_capture_manifest(
            pages,
            source_url="https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham",
            retrieved_at=stamp,
            http_status=200,
            content_type="application/json; charset=utf-8",
        )
        validate_directory_capture_manifest(manifest)
        self.assertEqual(manifest["record_count"], 1)
        self.assertEqual(manifest["page_count"], 1)

    def test_official_directory_capture_rejects_unverified_source_metadata(self):
        from src.universe.capture import build_directory_capture_manifest

        stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
        pages = [{
            "start": 0, "recordsTotal": 1, "recordsFiltered": 1,
            "data": [{"KodeEmiten": "AAA", "NamaEmiten": "PT A"}],
        }]
        with self.assertRaisesRegex(ValueError, "official HTTPS IDX host"):
            build_directory_capture_manifest(
                pages, source_url="https://example.com/data", retrieved_at=stamp,
                http_status=200, content_type="application/json",
            )

    def test_snapshot_is_deterministic_and_verifiable(self):
        records = normalize_directory(
            [{"KodeEmiten": "ABCD", "NamaEmiten": "PT A"}],
            retrieved_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        snapshot = build_directory_snapshot(
            records,
            source_url="https://www.idx.co.id/example",
            retrieved_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        serialized = serialize_directory_snapshot(snapshot)
        self.assertIn('"record_count": 1', serialized)
        self.assertEqual(
            snapshot["records_sha256"],
            build_directory_snapshot(
                records,
                source_url="https://www.idx.co.id/example",
                retrieved_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
            )["records_sha256"],
        )

    def test_snapshot_rejects_tampered_records(self):
        snapshot = build_directory_snapshot(
            [{"stock_code": "ABCD"}],
            source_url="https://www.idx.co.id/example",
            retrieved_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        snapshot["records"][0]["stock_code"] = "WXYZ"
        with self.assertRaises(ValueError):
            serialize_directory_snapshot(snapshot)

    def test_snapshot_rejects_naive_timestamp(self):
        with self.assertRaises(ValueError):
            build_directory_snapshot(
                [{"stock_code": "ABCD"}],
                source_url="https://www.idx.co.id/example",
                retrieved_at=datetime(2026, 12, 13),
            )

    def test_rejects_naive_retrieval_timestamp(self):
        with self.assertRaises(ValueError):
            normalize_directory(
                [{"KodeEmiten": "ABCD", "NamaEmiten": "PT A"}],
                retrieved_at=datetime(2026, 12, 13),
            )


    def test_accepts_exact_official_idx_workbook_headers(self):
        rows = normalize_directory([{
            "No": 1,
            "Kode": "aali",
            "Nama Perusahaan": "Astra Agro Lestari Tbk.",
            "Tanggal Pencatatan": "09 Des 1997",
            "Saham": "1.924.688.333",
            "Papan Pencatatan": "Utama",
        }])
        self.assertEqual(rows[0]["stock_code"], "AALI")
        self.assertEqual(rows[0]["stock_name"], "Astra Agro Lestari Tbk.")
        self.assertEqual(rows[0]["listing_date"], "09 Des 1997")
        self.assertEqual(rows[0]["listed_shares"], "1.924.688.333")
        self.assertEqual(rows[0]["listing_board"], "Utama")
        self.assertIsNone(rows[0]["instrument_type"])
        self.assertEqual(rows[0]["instrument_type_status"], "REVIEW_REQUIRED")

    def test_keeps_missing_listing_board_unverified_from_workbook(self):
        rows = normalize_directory([{
            "No": 1,
            "Kode": "BWPT",
            "Nama Perusahaan": "Eagle High Plantations Tbk.",
            "Tanggal Pencatatan": "27 Okt 2009",
            "Saham": "24.166.694.950",
            "Papan Pencatatan": None,
        }])
        self.assertIsNone(rows[0]["listing_board"])
        self.assertEqual(rows[0]["instrument_type_status"], "REVIEW_REQUIRED")
        self.assertEqual(rows[0]["listing_status"], "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
