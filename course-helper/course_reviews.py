import re
from datetime import date, datetime
from pathlib import Path
from zipfile import BadZipFile


REQUIRED_COLUMNS = [
    "日期",
    "學期",
    "授課教師",
    "課程名稱",
    "重點摘要",
    "標籤",
]


def split_review_tags(tags):
    if tags is None:
        return []
    if isinstance(tags, (list, tuple)):
        tags = " ".join(str(tag) for tag in tags)
    parts = re.split(r"[\s,，、;；|｜]+|(?=#)", str(tags).strip())
    normalized_tags = [part.lstrip("#").strip() for part in parts]
    return [tag for tag in normalized_tags if tag]


def format_review_date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        from openpyxl.utils.datetime import from_excel

        converted = from_excel(value)
        if isinstance(converted, datetime):
            return converted.date().isoformat()
        if isinstance(converted, date):
            return converted.isoformat()
    return str(value).strip()


def filter_course_reviews(reviews, keyword="", semester="全部"):
    """依課名、教師、摘要、標籤與學期篩選評價。"""
    keyword = keyword.strip().casefold()
    filtered_reviews = []
    for review in reviews:
        if semester != "全部" and review["semester"] != semester:
            continue
        searchable_text = " ".join(
            [
                review["course_name"],
                review["teacher"],
                review["summary"],
                review["tags"],
            ]
        ).casefold()
        if keyword and keyword not in searchable_text:
            continue
        filtered_reviews.append(review)
    return filtered_reviews


def load_course_reviews(file_path):
    """讀取人工整理的課程評價 Excel；錯誤時回傳明確訊息。"""
    try:
        from openpyxl import load_workbook
        from openpyxl.utils.exceptions import InvalidFileException
    except ModuleNotFoundError as error:
        if error.name != "openpyxl" and not (
            error.name and error.name.startswith("openpyxl.")
        ):
            raise
        return [], (
            "讀取本機課程評價需要 openpyxl；"
            "請安裝依賴後重試，或使用已設定的 Supabase 評價。"
        )

    workbook = None
    try:
        workbook = load_workbook(
            Path(file_path),
            read_only=True,
            data_only=True,
        )
        worksheet = workbook.active
        rows = worksheet.iter_rows(values_only=True)
        header_row = next(rows, None)
        if not header_row:
            return [], "課程評價 Excel 沒有標題列。"

        headers = [
            str(value).strip() if value is not None else ""
            for value in header_row
        ]
        missing_columns = [
            column for column in REQUIRED_COLUMNS if column not in headers
        ]
        if missing_columns:
            return [], (
                "課程評價 Excel 缺少欄位："
                + "、".join(missing_columns)
                + "。"
            )

        column_indexes = {
            column: headers.index(column) for column in REQUIRED_COLUMNS
        }
        reviews = []
        for row_number, row in enumerate(rows, start=2):
            values = {
                column: row[index] if index < len(row) else None
                for column, index in column_indexes.items()
            }
            if all(value is None or not str(value).strip() for value in values.values()):
                continue
            missing_values = [
                column
                for column, value in values.items()
                if value is None or not str(value).strip()
            ]
            if missing_values:
                return [], (
                    "課程評價 Excel 第 "
                    + str(row_number)
                    + " 列缺少資料："
                    + "、".join(missing_values)
                    + "。"
                )
            reviews.append({
                "date": format_review_date(values["日期"]),
                "semester": str(values["學期"]).strip(),
                "teacher": str(values["授課教師"]).strip(),
                "course_name": str(values["課程名稱"]).strip(),
                "summary": str(values["重點摘要"]).strip(),
                "tags": str(values["標籤"]).strip(),
            })
        return reviews, ""
    except FileNotFoundError:
        return [], "找不到 course_reviews.xlsx，請確認檔案放在專案資料夾中。"
    except (BadZipFile, InvalidFileException, OSError, ValueError) as error:
        return [], "讀取課程評價 Excel 失敗：" + str(error)
    finally:
        if workbook is not None:
            workbook.close()
