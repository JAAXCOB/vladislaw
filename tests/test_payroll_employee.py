from datetime import datetime, timezone

import openpyxl
from openpyxl.styles import Font

from webhook.models import Message, User
from webhook.excel_writer import append_job
from webhook.payroll_writer import (
    INACTIVE_EMPLOYEE_NAMES,
    _match_employee_column,
    append_salary_row,
    ensure_employee_column,
)
from webhook.reporting_rules import employee_header
from webhook.schema import ExtractedJob, ServiceItem


def test_ensure_employee_column_is_idempotent_and_preserves_existing_data(tmp_path):
    payroll_path = tmp_path / "payroll.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Сентябрь"
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Макунин Павел", 750])
    sheet.append(["2026-09-10", "Е523ТТ797", "Эвакуация", 4500, None])
    workbook.save(payroll_path)

    at = datetime(2026, 9, 10, tzinfo=timezone.utc)
    first = ensure_employee_column(payroll_path, "Буревич Антон", at=at)
    second = ensure_employee_column(payroll_path, "Буревич Антон", at=at)

    assert first == ("Сентябрь", 6, True)
    assert second == ("Сентябрь", 6, False)

    saved = openpyxl.load_workbook(payroll_path)
    saved_sheet = saved["Сентябрь"]
    assert saved_sheet.cell(row=1, column=6).value == "Буревич Антон"
    assert saved_sheet.cell(row=2, column=2).value == "Е523ТТ797"
    assert saved_sheet.cell(row=2, column=4).value == 4500
    assert saved_sheet.max_column == 6


def test_konyashin_is_added_once_to_current_month(tmp_path):
    payroll_path = tmp_path / "payroll.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Октябрь"
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Геннадий Щурихин", "Акименко Николай"])
    sheet.append(["2026-10-28", "А123АА797", "Эвакуация", None, 4500])
    workbook.save(payroll_path)

    at = datetime(2026, 10, 29, tzinfo=timezone.utc)
    first = ensure_employee_column(payroll_path, "Владимир Коняшин", at=at)
    second = ensure_employee_column(payroll_path, "Владимир Коняшин", at=at)

    saved = openpyxl.load_workbook(payroll_path)
    current = saved["Октябрь"]
    assert first == ("Октябрь", 6, True)
    assert second == ("Октябрь", 6, False)
    assert current.cell(row=1, column=6).value == "Владимир Коняшин"
    assert current.cell(row=2, column=5).value == 4500
    assert current.max_column == 6
    assert _match_employee_column(current, employee_header("Коняшин Владимир")) == 6


def test_new_month_omits_inactive_employees_but_preserves_history(tmp_path):
    payroll_path = tmp_path / "evacuation.xlsx"
    workbook = openpyxl.Workbook()
    october = workbook.active
    october.title = "Октябрь"
    headers = [
        "Дата",
        "VIN/Гос.номер ТС",
        "Услуга",
        "Геннадий Щурихин",
        "Бодров Максим",
        "Максим Максимов",
        "Баширов Гоша",
        "Кирилл Кирилл",
        "Коля Николай",
        750,
    ]
    for column, header in enumerate(headers, 1):
        cell = october.cell(row=1, column=column, value=header)
        cell.font = Font(bold=True)
        october.column_dimensions[cell.column_letter].width = 18 + column
    october.cell(row=2, column=2, value="А123АА797")
    october.cell(row=2, column=5, value=4200)
    workbook.save(payroll_path)

    result = ensure_employee_column(
        payroll_path,
        "Акименко Николай",
        at=datetime(2026, 11, 1, 0, 5, tzinfo=timezone.utc),
    )

    checked = openpyxl.load_workbook(payroll_path)
    assert checked["Октябрь"].cell(row=2, column=5).value == 4200
    assert [checked["Октябрь"].cell(row=1, column=i).value for i in range(1, 11)] == headers

    november = checked["Ноябрь"]
    november_headers = [
        november.cell(row=1, column=i).value
        for i in range(1, november.max_column + 1)
    ]
    assert result == ("Ноябрь", 6, True)
    assert november_headers == [
        "Дата",
        "VIN/Гос.номер ТС",
        "Услуга",
        "Геннадий Щурихин",
        750,
        "Акименко Николай",
    ]
    assert november.max_row == 1
    assert november.cell(row=1, column=4).font.bold is True
    assert november.column_dimensions["D"].width == october.column_dimensions["D"].width
    assert INACTIVE_EMPLOYEE_NAMES == {
        "Максим Максимов",
        "Баширов Гоша",
        "Кирилл Кирилл",
        "Коля Николай",
        "Максим Бодров",
    }


def test_full_name_separates_employees_with_same_first_name():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append([
        "Дата",
        "VIN/Гос.номер ТС",
        "Услуга",
        "Николай Петров",
        "Николай Большаков",
    ])

    assert _match_employee_column(sheet, "Николай Большаков Водитель Эва") == 5
    assert _match_employee_column(sheet, "Николай") is None


def test_two_maxims_are_never_mixed_in_payroll():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append([
        "Дата",
        "VIN/Гос.номер ТС",
        "Услуга",
        "Максим Шмэкс",
        "Бодров Максим",
    ])

    assert _match_employee_column(sheet, employee_header("Максим Шмэкс")) == 4
    assert _match_employee_column(sheet, employee_header("Бодров Максим")) == 5
    assert _match_employee_column(sheet, employee_header("Максим")) is None


def test_vadim_alias_matches_existing_payroll_column():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Вадим Водитель"])

    assert _match_employee_column(sheet, employee_header("Вадим Новиков")) == 4


def test_gennady_alias_matches_dedicated_payroll_column():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Геннадий Щурихин"])

    assert _match_employee_column(sheet, employee_header("Гена")) == 4
    assert _match_employee_column(sheet, employee_header("Щурихин Геннадий")) == 4
    assert _match_employee_column(sheet, employee_header("Gennady Shchurikhin")) == 4


def test_unmatched_driver_does_not_create_empty_payroll_row(tmp_path):
    payroll_path = tmp_path / "payroll.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Сентябрь"
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Вадим Водитель", 750])
    workbook.save(payroll_path)

    timestamp = int(datetime(2026, 9, 12, tzinfo=timezone.utc).timestamp() * 1000)
    result = append_salary_row(
        payroll_path,
        _closed_job("А123ВС797", 4500),
        timestamp,
        "Неизвестный водитель",
    )

    assert result == ("Сентябрь", False, False)
    saved = openpyxl.load_workbook(payroll_path)
    assert saved["Сентябрь"].max_row == 1


def test_max_sender_keeps_last_name_and_uses_specific_alias():
    message = Message(
        sender=User(user_id=1, first_name="Николай", last_name="Большаков")
    )

    assert message.effective_sender_name() == "Николай Большаков"
    assert employee_header(message.effective_sender_name()) == "Николай Большаков"


def _closed_job(plate: str, amount: int) -> ExtractedJob:
    return ExtractedJob(
        is_closed_job_report=True,
        license_plate=plate,
        services=[ServiceItem(name="Эвакуация", price_rub=amount)],
        total_amount_rub=amount,
        needs_review=False,
    )


def test_edited_message_updates_evacuation_row_without_duplicate(tmp_path):
    report_path = tmp_path / "evacuation.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Сентябрь 26"
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Сумма"])
    workbook.save(report_path)

    timestamp = int(datetime(2026, 9, 12, tzinfo=timezone.utc).timestamp() * 1000)
    append_job(report_path, _closed_job("А123ВС797", 4500), timestamp, message_id="mid-1")
    append_job(
        report_path,
        _closed_job("А123ВС797", 4590),
        timestamp,
        message_id="mid-1",
        is_edited=True,
    )

    saved = openpyxl.load_workbook(report_path)
    saved_sheet = saved["Сентябрь 26"]
    assert saved_sheet.max_row == 2
    assert saved_sheet.cell(row=2, column=4).value == 4590
    assert saved["_MAX_MESSAGE_INDEX"].sheet_state == "veryHidden"


def test_edited_message_updates_payroll_amount_without_duplicate(tmp_path):
    payroll_path = tmp_path / "payroll.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Сентябрь"
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Макунин Павел", 750])
    workbook.save(payroll_path)

    timestamp = int(datetime(2026, 9, 12, tzinfo=timezone.utc).timestamp() * 1000)
    append_salary_row(
        payroll_path,
        _closed_job("А123ВС797", 4500),
        timestamp,
        "Макунин Павел",
        message_id="mid-1",
        is_edited=True,
    )
    append_salary_row(
        payroll_path,
        _closed_job("А123ВС797", 4590),
        timestamp,
        "Макунин Павел",
        message_id="mid-1",
    )

    saved = openpyxl.load_workbook(payroll_path)
    saved_sheet = saved["Сентябрь"]
    assert saved_sheet.max_row == 2
    assert saved_sheet.cell(row=2, column=4).value == 4590
    assert saved["_MAX_MESSAGE_INDEX"].sheet_state == "veryHidden"


def test_december_report_adds_five_percent_but_payroll_keeps_raw_amount(tmp_path):
    report_path = tmp_path / "report.xlsx"
    report = openpyxl.Workbook()
    november = report.active
    november.title = "Ноябрь 26"
    november.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Сумма"])
    report.save(report_path)

    payroll_path = tmp_path / "payroll.xlsx"
    payroll = openpyxl.Workbook()
    december = payroll.active
    december.title = "Декабрь"
    december.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Геннадий Щурихин"])
    payroll.save(payroll_path)

    timestamp = int(datetime(2026, 12, 1, 12, tzinfo=timezone.utc).timestamp() * 1000)
    job = _closed_job("А123ВС797", 4501)
    assert append_job(report_path, job, timestamp) == ("Декабрь 26", True)
    assert append_job(report_path, job, timestamp) == ("Декабрь 26", False)
    append_salary_row(payroll_path, job, timestamp, "Геннадий Щурихин")

    saved_report = openpyxl.load_workbook(report_path)
    assert saved_report["Декабрь 26"].max_row == 2
    assert saved_report["Декабрь 26"]["D2"].value == "=ROUND(4501*105/100,2)"
    assert saved_report["Декабрь 26"]["D2"].data_type == "f"
    saved_payroll = openpyxl.load_workbook(payroll_path)
    assert saved_payroll["Декабрь"]["D2"].value == 4501


def test_december_report_edit_replaces_formula_without_duplicate(tmp_path):
    report_path = tmp_path / "report.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Декабрь 26"
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Сумма"])
    workbook.save(report_path)

    timestamp = int(datetime(2026, 12, 2, 12, tzinfo=timezone.utc).timestamp() * 1000)
    append_job(report_path, _closed_job("А123ВС797", 4500), timestamp, message_id="mid-1")
    append_job(
        report_path,
        _closed_job("А123ВС797", 5000),
        timestamp,
        message_id="mid-1",
        is_edited=True,
    )
    saved = openpyxl.load_workbook(report_path)
    assert saved["Декабрь 26"].max_row == 2
    assert saved["Декабрь 26"]["D2"].value == "=ROUND(5000*105/100,2)"


def test_december_surcharge_does_not_expose_max_text_as_formula(tmp_path):
    report_path = tmp_path / "report.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Декабрь 26"
    sheet.append(["Дата", "VIN/Гос.номер ТС", "Услуга", "Сумма"])
    workbook.save(report_path)

    job = ExtractedJob(
        is_closed_job_report=True,
        license_plate="А123ВС797",
        services=[ServiceItem(name='=HYPERLINK("https://invalid")', price_rub=100)],
        total_amount_rub=100,
    )
    timestamp = int(datetime(2026, 12, 2, 12, tzinfo=timezone.utc).timestamp() * 1000)
    append_job(report_path, job, timestamp)
    saved = openpyxl.load_workbook(report_path)["Декабрь 26"]
    assert saved["C2"].value.startswith("'=")
    assert saved["C2"].data_type == "s"
    assert saved["D2"].value == "=ROUND(100*105/100,2)"
