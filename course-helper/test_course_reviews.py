import re
import tempfile
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook
from streamlit.testing.v1 import AppTest

from course_reviews import filter_course_reviews, load_course_reviews


class CourseReviewsTests(unittest.TestCase):
    def test_main_app_starts_when_openpyxl_is_not_installed(self):
        project = Path(__file__).resolve().parent
        with patch.dict(sys.modules, {"openpyxl": None}):
            app_test = AppTest.from_file(str(project / "app.py")).run(
                timeout=60
            )

        self.assertFalse(
            app_test.exception,
            [str(error) for error in app_test.exception],
        )

    def test_missing_openpyxl_only_disables_local_excel_reviews(self):
        with patch.dict(sys.modules, {"openpyxl": None}):
            reviews, error = load_course_reviews("course_reviews.xlsx")

        self.assertEqual(reviews, [])
        self.assertIn("需要 openpyxl", error)

    def test_review_page_displays_tag_filters_and_all_matching_cards(self):
        project = Path(__file__).resolve().parent
        app_test = AppTest.from_file(
            str(project / "pages" / "課程評價.py")
        ).run(timeout=60)

        self.assertFalse(
            app_test.exception,
            [str(error) for error in app_test.exception],
        )
        self.assertTrue(
            any(expander.label == "資料來源與使用說明" for expander in app_test.expander)
        )
        self.assertTrue(app_test.pills)
        self.assertLessEqual(len(app_test.pills[0].options), 8)
        self.assertFalse(
            any(widget.label == "選擇一筆課程評價" for widget in app_test.selectbox)
        )

        initial_count = next(
            caption.value
            for caption in app_test.caption
            if caption.value.startswith("顯示 ")
        )
        initial_card_count = int(initial_count.split()[1])
        initial_dates = sum(
            re.fullmatch(r"\d+-\d+ \| \d{4}-\d{2}-\d{2}", caption.value)
            is not None
            for caption in app_test.caption
        )
        self.assertEqual(initial_dates, initial_card_count)

        first_tag = app_test.pills[0].options[0]
        app_test.pills[0].set_value([first_tag]).run(timeout=60)
        self.assertFalse(
            app_test.exception,
            [str(error) for error in app_test.exception],
        )
        filtered_count = next(
            caption.value
            for caption in app_test.caption
            if caption.value.startswith("顯示 ")
        )
        filtered_card_count = int(filtered_count.split()[1])
        filtered_dates = sum(
            re.fullmatch(r"\d+-\d+ \| \d{4}-\d{2}-\d{2}", caption.value)
            is not None
            for caption in app_test.caption
        )
        self.assertLess(filtered_card_count, initial_card_count)
        self.assertEqual(filtered_dates, filtered_card_count)

    def test_filters_by_keyword_and_semester(self):
        reviews = [
            {
                "course_name": "球類運動",
                "teacher": "教師甲",
                "semester": "114-2",
                "summary": "分組練習",
                "tags": "#球類 #體育",
            },
            {
                "course_name": "程式設計",
                "teacher": "教師乙",
                "semester": "114-2",
                "summary": "每週作業",
                "tags": "#程式",
            },
            {
                "course_name": "球類運動",
                "teacher": "教師甲",
                "semester": "113-1",
                "summary": "分組練習",
                "tags": "#球類 #體育",
            },
        ]

        filtered = filter_course_reviews(reviews, "球類", "114-2")

        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["semester"], "114-2")
        self.assertEqual(filtered[0]["course_name"], "球類運動")

    def test_loads_course_review_rows_and_converts_excel_dates(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "reviews.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.append([
                "日期",
                "學期",
                "授課教師",
                "課程名稱",
                "重點摘要",
                "標籤",
            ])
            worksheet.append([
                date(2026, 12, 1),
                "114-2",
                "教師甲",
                "課程甲",
                "課程摘要",
                "#作業",
            ])
            workbook.save(path)

            reviews, error = load_course_reviews(path)

        self.assertEqual(error, "")
        self.assertEqual(
            reviews,
            [{
                "date": "2026-12-01",
                "semester": "114-2",
                "teacher": "教師甲",
                "course_name": "課程甲",
                "summary": "課程摘要",
                "tags": "#作業",
            }],
        )

    def test_reports_missing_columns_instead_of_silently_showing_no_reviews(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "reviews.xlsx"
            workbook = Workbook()
            workbook.active.append(["日期", "學期"])
            workbook.save(path)

            reviews, error = load_course_reviews(path)

        self.assertEqual(reviews, [])
        self.assertIn("缺少欄位", error)
        self.assertIn("重點摘要", error)

    def test_reports_incomplete_rows(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "reviews.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.append([
                "日期",
                "學期",
                "授課教師",
                "課程名稱",
                "重點摘要",
                "標籤",
            ])
            worksheet.append([
                date(2026, 12, 1),
                "114-2",
                "教師甲",
                "課程甲",
                "",
                "#作業",
            ])
            workbook.save(path)

            reviews, error = load_course_reviews(path)

        self.assertEqual(reviews, [])
        self.assertIn("第 2 列缺少資料", error)


if __name__ == "__main__":
    unittest.main()
