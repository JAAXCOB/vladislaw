"""Read-only production workbook layout check for the restricted Excel runner."""
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string


BASE = Path("/opt/vladislaw/data/excel")
RETIRE = ("F", "I", "J", "L", "N", "Q", "R", "T")

for name in ("evacuation.xlsx", "payroll.xlsx"):
    workbook = load_workbook(BASE / name, data_only=False)
    print("FILE", name, "SHEETS", ",".join(workbook.sheetnames))
    for sheet in workbook.worksheets:
        if not sheet.title.casefold().startswith("декабрь"):
            continue
        print("DECEMBER", name, "ROWS", sheet.max_row, "COLUMNS", sheet.max_column)
        print("HEADERS", [(i, sheet.cell(1, i).value) for i in range(1, min(sheet.max_column, 30) + 1)])
        for letter in RETIRE:
            col = column_index_from_string(letter)
            nonempty = [(row, cell.value) for (row, c), cell in sheet._cells.items() if c == col and row > 1 and cell.value is not None]
            print("REMOVAL", name, letter, "NONEMPTY", len(nonempty), "SAMPLE", nonempty[:2])
        print("FORMULAS", name, sum(cell.data_type == "f" for cell in sheet._cells.values()))
    workbook.close()
