import tempfile
import unittest
from datetime import date
from pathlib import Path

from openpyxl import Workbook

from course_reviews import filter_course_reviews, load_course_reviews


class CourseReviewsTests(unittest.TestCase):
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
