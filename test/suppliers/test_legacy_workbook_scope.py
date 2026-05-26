import io
import json
import unittest
from copy import deepcopy
from datetime import date
from unittest.mock import Mock

from scripts.maintenance.analyze_supplier_workbook import (
    NEEDS_MAPPING,
    OUT_OF_SCOPE,
    STAGE_IGNORED_TOTAL,
    STAGE_NEEDS_REVIEW,
    STAGE_OUT_OF_SCOPE,
    SUPPLIER_CANDIDATE,
    analyze_workbook,
    analyze_workbook_path,
    extract_staging_rows,
    write_report,
)
from test.suppliers.anonymous_legacy_fixture import anonymous_cutover_workbook


class FakeSheet:
    def __init__(self, name, rows):
        self.name = name
        self.rows = deepcopy(rows)
        self.nrows = len(rows)
        self.ncols = max((len(row) for row in rows), default=0)

    def cell_value(self, row_index, column_index):
        row = self.rows[row_index]
        return row[column_index] if column_index < len(row) else ""


class FakeWorkbook:
    def __init__(self, sheets):
        self.sheets = {sheet.name: sheet for sheet in sheets}
        self.released = False

    def sheet_names(self):
        return list(self.sheets)

    def sheet_by_name(self, name):
        return self.sheets[name]

    def release_resources(self):
        self.released = True


def sheet_by_name(report, name):
    return next(sheet for sheet in report["sheets"] if sheet["sheet_name"] == name)


class LegacySupplierWorkbookScopeTests(unittest.TestCase):
    def test_anonymous_cutover_fixture_covers_payments_split_accounts_and_excluded_sheet(self):
        workbook = anonymous_cutover_workbook()

        report = analyze_workbook(workbook, "anonymous-cutover.xls")
        standard = sheet_by_name(report, "Supplier Standard")
        split = sheet_by_name(report, "Supplier Split")
        excluded = sheet_by_name(report, "TPE")
        staged = extract_staging_rows(workbook, report)
        fixing = next(
            row for row in staged
            if row["sheet_name"] == "Supplier Standard" and row["row_number"] == 5
        )
        metal_payment = next(
            row for row in staged
            if row["sheet_name"] == "Supplier Standard" and row["row_number"] == 4
        )

        self.assertEqual(standard["classification"], SUPPLIER_CANDIDATE)
        self.assertEqual(standard["candidate_transaction_rows"], 5)
        self.assertEqual(split["classification"], SUPPLIER_CANDIDATE)
        self.assertEqual([part["account_hint"] for part in split["segments"]], ["LOCAL", "IMPORT"])
        self.assertEqual(excluded["classification"], OUT_OF_SCOPE)
        self.assertEqual(fixing["normalized_values"]["fixing_price_per_gram"], "150.00")
        self.assertEqual(metal_payment["normalized_values"]["input_purity"], "710.00")
        self.assertTrue(any(row["validation_status"] == STAGE_IGNORED_TOTAL for row in staged))
        self.assertTrue(any(row["validation_status"] == STAGE_OUT_OF_SCOPE for row in staged))

    def test_regular_supplier_totals_typed_rows_and_skips_total_row(self):
        workbook = FakeWorkbook(
            [
                FakeSheet(
                    "Supplier Alpha",
                    [
                        ["Date", "Poids", "Afacon", "Montant", "Obs"],
                        ["2026-01-01", 1.25, 10, 12.50, "delivery"],
                        ["2026-01-02", 2.0, 20, 40, ""],
                        ["TOTAL", 99.0, "", 999, ""],
                    ],
                )
            ]
        )

        result = sheet_by_name(analyze_workbook(workbook, "anonymous.xls"), "Supplier Alpha")

        self.assertEqual(result["classification"], SUPPLIER_CANDIDATE)
        self.assertEqual(result["candidate_transaction_rows"], 2)
        self.assertEqual(result["visible_weight_total"], "3.250")
        self.assertEqual(result["visible_amount_total"], "52.50")

    def test_local_and_import_horizontal_sections_remain_separate(self):
        workbook = FakeWorkbook(
            [
                FakeSheet(
                    "Supplier Dual",
                    [
                        ["LOCAL", "", "", "", "", "IMPORT", "", "", "", ""],
                        [
                            "Date",
                            "Poids",
                            "Afacon",
                            "Montant",
                            "Obs",
                            "Date",
                            "Poids",
                            "Afacon",
                            "Montant",
                            "Obs",
                        ],
                        ["2026-02-01", 1.0, 10, 10, "", "2026-02-02", 2.0, 20, 40, ""],
                    ],
                )
            ]
        )

        result = sheet_by_name(analyze_workbook(workbook), "Supplier Dual")

        self.assertEqual(result["classification"], SUPPLIER_CANDIDATE)
        self.assertEqual([segment["account_hint"] for segment in result["segments"]], ["LOCAL", "IMPORT"])
        self.assertEqual(result["candidate_transaction_rows"], 2)
        self.assertEqual(result["visible_weight_total"], "3.000")
        self.assertEqual(result["visible_amount_total"], "50.00")
        staged = extract_staging_rows(workbook)
        self.assertEqual([row["section_hint"] for row in staged], ["LOCAL", "IMPORT"])
        self.assertEqual([row["segment_start_column"] for row in staged], [1, 6])

    def test_known_non_supplier_sheets_are_excluded_even_with_supplier_headers(self):
        rows = [
            ["Date", "Poids", "Afacon", "Montant", "Obs"],
            ["2026-03-01", 1.0, 5, 5, ""],
        ]
        names = [
            "TPE",
            "TPE H1",
            "OR Casse",
            "OR Casse 2023",
            "BONO",
            "Appartement Delly Ibrahim",
            "Marchandise H1",
            "H2s NV",
            "XADV 750",
        ]
        report = analyze_workbook(FakeWorkbook([FakeSheet(name, rows) for name in names]))

        for name in names:
            with self.subTest(sheet_name=name):
                self.assertEqual(sheet_by_name(report, name)["classification"], OUT_OF_SCOPE)

    def test_unconfirmed_general_ledger_name_is_not_automatically_a_supplier(self):
        report = analyze_workbook(
            FakeWorkbook(
                [
                    FakeSheet(
                        "Caisse Generale",
                        [
                            ["Date", "Poids", "Afacon", "Montant"],
                            ["2026-01-01", 1, 2, 2],
                        ],
                    )
                ]
            )
        )

        result = sheet_by_name(report, "Caisse Generale")

        self.assertEqual(result["classification"], NEEDS_MAPPING)
        self.assertIn("general", result["classification_reasons"][0])

    def test_known_special_supplier_formats_require_explicit_mapping(self):
        rows = [
            ["Date", "Poids", "Afacon", "Montant"],
            ["2026-01-01", 1, 2, 2],
        ]
        report = analyze_workbook(FakeWorkbook([FakeSheet("Ballo", rows), FakeSheet("Badi", rows)]))

        for name in ("Ballo", "Badi"):
            with self.subTest(sheet_name=name):
                result = sheet_by_name(report, name)
                self.assertEqual(result["classification"], NEEDS_MAPPING)
                self.assertIn("special format", result["classification_reasons"][0])

    def test_unlabelled_horizontal_sections_require_mapping(self):
        workbook = FakeWorkbook(
            [
                FakeSheet(
                    "Supplier To Review",
                    [
                        [
                            "Date",
                            "Poids",
                            "Afacon",
                            "Montant",
                            "Obs",
                            "Date",
                            "Poids",
                            "Afacon",
                            "Montant",
                            "Obs",
                        ],
                        ["2026-01-01", 1, 1, 1, "", "2026-01-02", 2, 2, 2, ""],
                    ],
                )
            ]
        )

        result = sheet_by_name(analyze_workbook(workbook), "Supplier To Review")

        self.assertEqual(result["classification"], NEEDS_MAPPING)
        self.assertIn("LOCAL/IMPORT", result["classification_reasons"][0])
        staged = extract_staging_rows(workbook, manually_included_sheets={"Supplier To Review"})
        self.assertEqual([row["segment_start_column"] for row in staged], [1, 6])

    def test_report_never_copies_notes_or_contact_cells(self):
        workbook = FakeWorkbook(
            [
                FakeSheet(
                    "Supplier Redacted",
                    [
                        ["Date", "Poids", "Afacon", "Montant", "Obs", "Phone"],
                        ["2026-01-01", 1, 10, 10, "private contact Alice", "0550 00 00 00"],
                    ],
                )
            ]
        )
        report = analyze_workbook(workbook)
        output = io.StringIO()

        write_report(report, output, "json")

        payload = output.getvalue()
        self.assertNotIn("private contact", payload)
        self.assertNotIn("0550", payload)
        self.assertTrue(json.loads(payload)["read_only"])

    def test_text_formatted_numeric_cell_is_warned_about_instead_of_guessed(self):
        report = analyze_workbook(
            FakeWorkbook(
                [
                    FakeSheet(
                        "Supplier Text Amount",
                        [
                            ["Date", "Poids", "Afacon", "Montant"],
                            ["2026-01-01", 1, 2, "1,000 DA"],
                        ],
                    )
                ]
            )
        )

        result = sheet_by_name(report, "Supplier Text Amount")

        self.assertEqual(result["classification"], SUPPLIER_CANDIDATE)
        self.assertEqual(result["visible_weight_total"], "1.000")
        self.assertEqual(result["visible_amount_total"], "0.00")
        self.assertIn("Text values in numeric columns", result["warnings"][0])

    def test_csv_report_exposes_review_fields_without_raw_rows(self):
        report = analyze_workbook(
            FakeWorkbook(
                [
                    FakeSheet(
                        "Supplier Alpha",
                        [["Date", "Poids", "Afacon", "Montant"], ["2026-01-01", 1, 2, 2]],
                    )
                ]
            )
        )
        output = io.StringIO()

        write_report(report, output, "csv")

        payload = output.getvalue()
        self.assertIn("classification,candidate_transaction_rows", payload)
        self.assertIn(SUPPLIER_CANDIDATE, payload)
        self.assertNotIn("2026-01-01", payload)

    def test_path_analysis_uses_xlrd_style_read_only_open_and_releases_workbook(self):
        workbook = FakeWorkbook(
            [FakeSheet("Supplier Alpha", [["Date", "Poids", "Montant"], ["2026-01-01", 1, 2]])]
        )
        opener = Mock(return_value=workbook)

        report = analyze_workbook_path("temporary/anonymous.xls", opener=opener)

        opener.assert_called_once_with("temporary\\anonymous.xls", on_demand=True)
        self.assertTrue(workbook.released)
        self.assertTrue(report["read_only"])

    def test_analysis_does_not_mutate_source_rows(self):
        rows = [["Date", "Poids", "Montant"], ["2026-01-01", 1, 2]]
        sheet = FakeSheet("Supplier Alpha", rows)
        before = deepcopy(sheet.rows)

        analyze_workbook(FakeWorkbook([sheet]))

        self.assertEqual(sheet.rows, before)

    def test_staging_extracts_raw_normalized_values_and_retains_total_as_ignored(self):
        workbook = FakeWorkbook(
            [
                FakeSheet(
                    "Supplier Anonymous",
                    [
                        ["Date", "Poids", "Afacon", "Montant", "Obs"],
                        [date(2026, 1, 8), 10, 8, 90, "anonymous note"],
                        ["TOTAL", 10, "", 90, ""],
                    ],
                )
            ]
        )

        rows = extract_staging_rows(workbook)

        self.assertEqual(rows[0]["validation_status"], STAGE_NEEDS_REVIEW)
        self.assertEqual(rows[0]["raw_values"]["notes"], "anonymous note")
        self.assertEqual(rows[0]["normalized_values"]["operation_date"], "2026-01-08")
        self.assertEqual(rows[0]["normalized_values"]["raw_weight"], "10.000")
        self.assertEqual(rows[0]["normalized_values"]["calculated_labor_amount"], "80.00")
        self.assertEqual(rows[0]["normalized_values"]["amount_difference"], "10.00")
        self.assertTrue(rows[0]["normalized_values"]["requires_review"])
        self.assertEqual(rows[1]["validation_status"], STAGE_IGNORED_TOTAL)

    def test_staging_keeps_out_of_scope_as_report_only_without_source_cells(self):
        workbook = FakeWorkbook(
            [FakeSheet("TPE", [["Date", "Poids", "Montant"], ["2026-01-01", 2, 3]])]
        )

        rows = extract_staging_rows(workbook)

        self.assertEqual(rows[0]["validation_status"], STAGE_OUT_OF_SCOPE)
        self.assertEqual(rows[0]["raw_values"], {})
        self.assertIsNone(rows[0]["proposed_operation_type"])

    def test_special_supplier_template_is_not_given_a_final_operation_guess(self):
        workbook = FakeWorkbook(
            [FakeSheet("Ballo", [["Date", "Poids", "Montant"], ["2026-01-01", 2, 3]])]
        )

        row = extract_staging_rows(workbook)[0]

        self.assertEqual(row["validation_status"], STAGE_NEEDS_REVIEW)
        self.assertEqual(row["row_number"], 0)
        self.assertEqual(row["raw_values"], {})
        self.assertIsNone(row["proposed_operation_type"])

        included = extract_staging_rows(workbook, manually_included_sheets={"Ballo"})[0]
        self.assertEqual(included["row_number"], 2)
        self.assertEqual(included["raw_values"]["weight"], 2)
        self.assertIsNone(included["proposed_operation_type"])


if __name__ == "__main__":
    unittest.main()
