"""Anonymous supplier workbook double used for migration workflow tests."""

from copy import deepcopy


class AnonymousSheet:
    def __init__(self, name, rows):
        self.name = name
        self.rows = deepcopy(rows)
        self.nrows = len(rows)
        self.ncols = max((len(row) for row in rows), default=0)

    def cell_value(self, row_index, column_index):
        row = self.rows[row_index]
        return row[column_index] if column_index < len(row) else ""


class AnonymousWorkbook:
    def __init__(self, sheets):
        self.sheets = {sheet.name: sheet for sheet in sheets}
        self.released = False

    def sheet_names(self):
        return list(self.sheets)

    def sheet_by_name(self, name):
        return self.sheets[name]

    def release_resources(self):
        self.released = True


STANDARD_ROW_TYPES = {
    2: "GOODS_RECEIPT",
    3: "CASH_PAYMENT",
    4: "METAL_PAYMENT",
    5: "METAL_FIXING_PAYMENT",
    6: "RETURN_TO_SUPPLIER",
}


def anonymous_cutover_workbook():
    """Return only invented values; this is not sampled from an operational file."""
    return AnonymousWorkbook(
        [
            AnonymousSheet(
                "Supplier Standard",
                [
                    ["Date", "Poids", "Afacon", "Montant", "Titre", "Fixing", "Obs"],
                    ["2026-01-02", 20, 8, 160, 750, "", "receipt"],
                    ["2026-01-03", "", "", 20, "", "", "cash payment"],
                    ["2026-01-04", 10, "", "", 710, "", "metal payment"],
                    ["2026-01-05", 2, "", 300, 750, 150, "fixing payment"],
                    ["2026-01-06", 1, "", "", 750, "", "return correction"],
                    ["TOTAL", 13, "", 140, "", "", ""],
                ],
            ),
            AnonymousSheet(
                "Supplier Split",
                [
                    ["LOCAL", "", "", "", "", "IMPORT", "", "", "", ""],
                    [
                        "Date", "Poids", "Afacon", "Montant", "Obs",
                        "Date", "Poids", "Afacon", "Montant", "Obs",
                    ],
                    ["2026-02-02", 3, 5, 15, "local receipt", "2026-02-03", 4, 5, 20, "import receipt"],
                ],
            ),
            AnonymousSheet(
                "TPE",
                [
                    ["Date", "Poids", "Afacon", "Montant", "Obs"],
                    ["2026-01-02", 99, 1, 99, "must stay excluded"],
                ],
            ),
        ]
    )
