"""Retire empty December payroll columns without touching past-month earnings.

Run without --apply to inspect the live workbook first. The --apply mode makes
and verifies a timestamped backup before an atomic replacement. It refuses to
remove any column containing a value or any December sheet with formulas,
because openpyxl does not rewrite formula references after column deletion.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import stat
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
from openpyxl.utils.cell import column_index_from_string

from webhook.storage import atomic_save_workbook, locked_path_argument


RETIRE_LETTERS = ("F", "I", "J", "L", "N", "Q", "R", "T")
RETIRE_COLUMNS = tuple(column_index_from_string(letter) for letter in RETIRE_LETTERS)
FIXED_HEADERS = ("Дата", "VIN/Гос.номер ТС", "Услуга")


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@locked_path_argument()
def retire_december_columns(path: str | Path, *, apply: bool = False) -> dict:
    path = Path(path).resolve()
    if not path.is_file() or path.suffix.casefold() != ".xlsx":
        raise ValueError("An existing .xlsx payroll workbook is required")

    workbook = openpyxl.load_workbook(path)
    matching_sheets = [name for name in workbook.sheetnames if name.casefold() == "декабрь"]
    if len(matching_sheets) != 1:
        raise ValueError("Expected exactly one December payroll sheet named 'Декабрь'")
    sheet = workbook[matching_sheets[0]]
    if tuple(sheet.cell(1, col).value for col in range(1, 4)) != FIXED_HEADERS:
        raise ValueError("December sheet does not have the expected payroll layout")
    if sheet.max_column < max(RETIRE_COLUMNS):
        raise ValueError("December sheet has fewer than 20 columns")

    removed_headers = [sheet.cell(1, col).value for col in RETIRE_COLUMNS]
    if removed_headers[0] is not None:
        raise ValueError("Column F must have an empty header in the December payroll sheet")
    employee_headers = removed_headers[1:]
    if not all(isinstance(header, str) and header.strip() for header in employee_headers):
        raise ValueError("Every requested employee column must have a non-empty header")
    if len({header.strip().casefold() for header in employee_headers}) != len(employee_headers):
        raise ValueError("Requested columns contain duplicate employee headers")
    # A styled Excel sheet can report 1,048,576 used rows. Inspect only cells
    # that actually exist in the workbook instead of traversing that range.
    for (row, col), cell in sheet._cells.items():
        if row >= 2 and col in RETIRE_COLUMNS and cell.value is not None:
            raise ValueError(f"Column {cell.column_letter} contains earnings; refusing deletion")
    if any(cell.data_type == "f" for cell in sheet._cells.values()):
        raise ValueError("December contains formulas; deletion needs manual formula review")
    if sheet.merged_cells.ranges or sheet.tables:
        raise ValueError("December has merged cells or tables; deletion needs manual review")
    for other in workbook.worksheets:
        if other is sheet:
            continue
        if any(
            cell.data_type == "f" and "декабрь" in str(cell.value).casefold()
            for cell in other._cells.values()
        ):
            raise ValueError("Another sheet has formulas referring to December")

    result = {"sheet": sheet.title, "removed": dict(zip(RETIRE_LETTERS, removed_headers)), "applied": False}
    if not apply:
        workbook.close()
        return result

    expected_values = {
        (row, col - sum(retired < col for retired in RETIRE_COLUMNS)): cell.value
        for (row, col), cell in sheet._cells.items()
        if col not in RETIRE_COLUMNS and cell.value is not None
    }
    original_stat = path.stat()
    if os.name == "posix" and os.geteuid() != 0 and (
        os.geteuid() != original_stat.st_uid or os.getegid() != original_stat.st_gid
    ):
        raise PermissionError("Run as the workbook owner/group so its permissions remain intact")
    original_digest = _digest(path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.stem}.before-december-retirement.{stamp}.xlsx")
    with path.open("rb") as source, backup.open("xb") as destination:
        shutil.copyfileobj(source, destination)
        destination.flush()
        os.fsync(destination.fileno())
    if _digest(backup) != original_digest:
        raise RuntimeError("Payroll backup verification failed; original workbook was not changed")

    for col in reversed(RETIRE_COLUMNS):
        sheet.delete_cols(col)
    try:
        atomic_save_workbook(workbook, path)
        os.chmod(path, stat.S_IMODE(original_stat.st_mode))
        if os.name == "posix" and os.geteuid() == 0:
            os.chown(path, original_stat.st_uid, original_stat.st_gid)
        checked = openpyxl.load_workbook(path, read_only=False, data_only=False)
        try:
            actual_values = {
                coordinate: cell.value
                for coordinate, cell in checked[matching_sheets[0]]._cells.items()
                if cell.value is not None
            }
        finally:
            checked.close()
        if actual_values != expected_values:
            raise RuntimeError("Post-save December row verification failed")
    except Exception:
        shutil.copy2(backup, path)
        if os.name == "posix" and os.geteuid() == 0:
            os.chown(path, original_stat.st_uid, original_stat.st_gid)
        raise
    finally:
        workbook.close()

    result["applied"] = True
    result["backup"] = str(backup)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    arguments = parser.parse_args()
    print(retire_december_columns(arguments.file, apply=arguments.apply))


if __name__ == "__main__":
    main()
