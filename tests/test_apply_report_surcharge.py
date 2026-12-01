from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

from scripts.apply_report_surcharge_2026_12 import apply_surcharge


def test_december_report_only_and_backup(tmp_path: Path) -> None:
    path = tmp_path / "payroll.xlsx"
    book = openpyxl.Workbook()
    past = book.active
    past.title = "Ноябрь 26"
    past.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Сумма"])
    past.append([datetime(2026, 11, 30), "А111АА797", "Эвакуация", 5000])
    december = book.create_sheet("Декабрь 26")
    december.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Сумма"])
    december.append([datetime(2026, 12, 1), "А222АА797", "Эвакуация", 2100])
    book.save(path)
    book.close()

    assert apply_surcharge(path)["rows"] == [2]
    result = apply_surcharge(path, apply=True)
    assert Path(result["backup"]).is_file()
    checked = openpyxl.load_workbook(path)
    assert checked["Декабрь 26"]["D2"].value == "=ROUND(2100*105/100,2)"
    assert checked["Ноябрь 26"]["D2"].value == 5000
    checked.close()
    with pytest.raises(ValueError, match="already modified"):
        apply_surcharge(path, apply=True)
