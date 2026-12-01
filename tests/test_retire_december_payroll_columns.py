from pathlib import Path

import openpyxl
import pytest

from scripts.retire_december_payroll_columns import retire_december_columns


def _workbook(path: Path, *, amount_in_retired_column: bool = False) -> None:
    workbook = openpyxl.Workbook()
    november = workbook.active
    november.title = "Ноябрь"
    november.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Исторический водитель"])
    november.append(["2026-11-30", "А111АА797", "Эвакуация", 4500])

    december = workbook.create_sheet("Декабрь")
    december.append(
        ["Дата", "VIN/Гос.номер ТС", "Услуга"]
        + [f"Водитель {col}" for col in range(4, 22)]
    )
    december["F1"] = None
    december.cell(2, 1, "2026-12-01")
    december.cell(2, 2, "А222АА797")
    december.cell(2, 4, 5000)
    if amount_in_retired_column:
        december.cell(2, 6, 4200)
    workbook.save(path)


def test_retirement_is_december_only_and_keeps_other_earnings(tmp_path):
    path = tmp_path / "payroll.xlsx"
    _workbook(path)

    preview = retire_december_columns(path)
    assert preview["applied"] is False
    assert list(preview["removed"]) == ["F", "I", "J", "L", "N", "Q", "R", "T"]
    result = retire_december_columns(path, apply=True)
    assert result["applied"] is True
    assert Path(result["backup"]).is_file()

    saved = openpyxl.load_workbook(path)
    assert saved["Ноябрь"]["D2"].value == 4500
    assert saved["Декабрь"]["D2"].value == 5000
    assert saved["Декабрь"].max_column == 13
    assert [saved["Декабрь"].cell(1, col).value for col in range(1, 14)] == [
        "Дата", "VIN/Гос.номер ТС", "Услуга",
        "Водитель 4", "Водитель 5", "Водитель 7", "Водитель 8",
        "Водитель 11", "Водитель 13", "Водитель 15", "Водитель 16",
        "Водитель 19", "Водитель 21",
    ]


def test_retirement_refuses_any_earnings_in_requested_columns(tmp_path):
    path = tmp_path / "payroll.xlsx"
    _workbook(path, amount_in_retired_column=True)

    with pytest.raises(ValueError, match="contains earnings"):
        retire_december_columns(path, apply=True)
    assert not list(tmp_path.glob("*.before-december-retirement.*.xlsx"))
    assert openpyxl.load_workbook(path)["Декабрь"]["F2"].value == 4200
