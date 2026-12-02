import unittest
from pathlib import Path

from graduation_progress import (
    calculate_graduation_progress,
    load_ncu_rules,
    minimum_semester_credits,
)


class GraduationProgressTests(unittest.TestCase):
    def setUp(self):
        self.rules, error = load_ncu_rules(
            Path(__file__).resolve().parent / "ncu_rules.json"
        )
        self.assertEqual(error, "")

    def test_rules_define_grade_credit_floors(self):
        self.assertEqual(minimum_semester_credits("大一", self.rules), 16)
        self.assertEqual(minimum_semester_credits("大三", self.rules), 16)
        self.assertEqual(minimum_semester_credits("大四", self.rules), 9)
        self.assertEqual(minimum_semester_credits("", self.rules), 0)

    def test_progress_combines_known_courses_manual_history_and_draft(self):
        self.rules["graduation_credits"]["major_credit_requirements"][
            "電機工程學系"
        ] = 10
        self.rules["course_classifications"][
            "foreign_language_course_ids_by_department"
        ]["電機工程學系"] = ["EN1001", "EN1002"]
        self.rules["course_classifications"][
            "freshman_physical_education_course_ids"
        ] = ["PEF001", "PEF002"]
        self.rules["course_classifications"][
            "interest_physical_education_course_ids"
        ] = ["PEI001", "PEI002"]

        catalog = [
            {"course_id": "CH1001", "course_name": "國文（A）", "credits": 3},
            {"course_id": "CH1002", "course_name": "中文寫作", "credits": 2},
            {
                "course_id": "EN1001",
                "course_name": "外文一",
                "department": "電機工程學系",
                "credits": 3,
            },
            {
                "course_id": "GS1001",
                "course_name": "通識一",
                "department": "通識教育中心",
                "credits": 3,
            },
            {
                "course_id": "EE1001",
                "course_name": "系必修一",
                "department": "電機工程學系",
                "credits": 3,
            },
            {
                "course_id": "PEF001",
                "course_name": "大一體育一",
                "credits": 0,
            },
            {"course_id": "PEI001", "course_name": "羽球", "credits": 0},
            {
                "course_id": "IL1701",
                "course_name": "人文社會與服務學習一",
                "credits": 0,
            },
        ]
        draft = [
            {"course_id": "CH1003", "course_name": "中文寫作二", "credits": 2},
            {
                "course_id": "EN1002",
                "course_name": "外文二",
                "department": "電機工程學系",
                "credits": 3,
            },
            {
                "course_id": "GS1002",
                "course_name": "通識二",
                "department": "通識教育中心",
                "credits": 3,
            },
            {
                "course_id": "CC1002",
                "course_name": "主系開設通識",
                "department": "電機工程學系",
                "credits": 3,
            },
            {
                "course_id": "EE1002",
                "course_name": "系選修一",
                "department": "電機工程學系",
                "credits": 4,
            },
            {"course_id": "PEF002", "course_name": "大一體育二", "credits": 0},
            {"course_id": "PEI002", "course_name": "游泳", "credits": 0},
            {
                "course_id": "IL1702",
                "course_name": "人文社會與服務學習二",
                "credits": 0,
            },
        ]
        profile = {
            "double_major_extra_credits": 8,
            "completed_total_credits": 16,
            "completed_freshman_pe_semesters": 1,
            "completed_interest_pe_names": "桌球",
        }

        progress = calculate_graduation_progress(
            profile,
            {
                "CH1001",
                "CH1002",
                "EN1001",
                "GS1001",
                "EE1001",
                "PEF001",
                "PEI001",
                "IL1701",
            },
            catalog,
            draft,
            {"GS1001", "GS1002", "CC1002"},
            self.rules,
            "電機工程學系",
        )

        rows = {row["門檻項目"]: row for row in progress["rows"]}
        self.assertEqual(rows["最低畢業總學分"]["尚缺"], 105)
        self.assertEqual(rows["系必選修"]["尚缺"], 3)
        self.assertEqual(rows["國文"]["尚缺"], 0)
        self.assertEqual(rows["外文"]["尚缺"], 0)
        self.assertEqual(rows["通識"]["尚缺"], 8)
        self.assertEqual(rows["體育修課學期"]["尚缺"], 0)
        self.assertEqual(rows["服務學習"]["尚缺"], 0)
        self.assertIn("100 小時", progress["reminders"][0])


if __name__ == "__main__":
    unittest.main()
