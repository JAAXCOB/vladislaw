"""Apply the December 2026 five-percent formula to existing transport-report rows.

This never edits the salary workbook. A verified copy is created before the
atomic write, and all unrelated workbook values are checked after saving.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import stat
from datetime import date, datetime, timezone
from pathlib import Path

import openpyxl

from webhook.storage import atomic_save_workbook, locked_path_argument


SHEET = "Декабрь 26"
HEADERS = ("Дата", "VIN/Гос.номер ТС", "Услуга", "Сумма")


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@locked_path_argument()
def apply_surcharge(path: str | Path, *, apply: bool = False) -> dict:
    path = Path(path).resolve()
    if path.name != "payroll.xlsx" or not path.is_file():
        raise ValueError("Expected the existing payroll.xlsx transport report")
    book = openpyxl.load_workbook(path, data_only=False)
    if SHEET not in book.sheetnames:
        raise ValueError(f"Missing report sheet {SHEET}")
    sheet = book[SHEET]
    if tuple(sheet.cell(1, col).value for col in range(1, 5)) != HEADERS:
        raise ValueError("Unexpected transport report layout")
    updates: dict[int, str] = {}
    for row in range(2, sheet.max_row + 1):
        job_date = sheet.cell(row, 1).value
        amount = sheet.cell(row, 4).value
        if isinstance(job_date, datetime):
            job_date = job_date.date()
        if job_date is None and amount is None:
            continue
        if not isinstance(job_date, date) or job_date < date(2026, 12, 1) or job_date >= date(2027, 1, 1):
            raise ValueError(f"Unexpected report date in row {row}")
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
            raise ValueError(f"Unexpected or already modified amount in row {row}")
        updates[row] = f"=ROUND({amount}*105/100,2)"
    if not updates:
        raise ValueError("No numeric December report rows to update")
    result = {"sheet": SHEET, "rows": list(updates), "applied": False}
    if not apply:
        book.close()
        return result

    original_values = {
        name: {key: cell.value for key, cell in ws._cells.items() if cell.value is not None}
        for name, ws in ((name, book[name]) for name in book.sheetnames)
    }
    original_stat = path.stat()
    if os.name == "posix" and os.geteuid() != original_stat.st_uid:
        raise PermissionError("Run as the workbook owner")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.stem}.before-five-percent.{stamp}.xlsx")
    digest = _hash(path)
    with path.open("rb") as source, backup.open("xb") as destination:
        shutil.copyfileobj(source, destination)
        destination.flush()
        os.fsync(destination.fileno())
    if _hash(backup) != digest:
        raise RuntimeError("Report backup checksum mismatch")

    try:
        for row, formula in updates.items():
            sheet.cell(row, 4).value = formula
            sheet.cell(row, 4).number_format = "#,##0.00"
            original_values[SHEET][(row, 4)] = formula
        book.calculation.fullCalcOnLoad = True
        atomic_save_workbook(book, path)
        os.chmod(path, stat.S_IMODE(original_stat.st_mode))
        checked = openpyxl.load_workbook(path, data_only=False)
        try:
            for name in book.sheetnames:
                actual = {key: cell.value for key, cell in checked[name]._cells.items() if cell.value is not None}
                if actual != original_values[name]:
                    raise RuntimeError(f"Report verification failed in sheet {name}")
        finally:
            checked.close()
    except Exception:
        shutil.copy2(backup, path)
        raise
    finally:
        book.close()
    result["applied"] = True
    result["backup"] = str(backup)
    return result
