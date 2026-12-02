import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import curriculum_sources
from graduation_progress import load_ncu_rules


class CurriculumSourceTests(unittest.TestCase):
    def setUp(self):
        project = Path(__file__).resolve().parent
        self.catalog, error = curriculum_sources.load_curriculum_sources(
            project / "curriculum_sources.json"
        )
        self.assertEqual(error, "")

    def test_selects_matching_group_for_114_and_later_admission_years(self):
        math_science = curriculum_sources.selected_curriculum_sources(
            self.catalog,
            "數學系",
            "數學科學組",
            "114",
        )
        data_science = curriculum_sources.selected_curriculum_sources(
            self.catalog,
            "數學系",
            "計算與資料科學組",
            "114",
        )
        later_year = curriculum_sources.selected_curriculum_sources(
            self.catalog,
            "數學系",
            "數學科學組",
            "115",
        )
        earlier_year = curriculum_sources.selected_curriculum_sources(
            self.catalog,
            "數學系",
            "數學科學組",
            "113",
        )

        self.assertEqual(len(math_science), 1)
        self.assertIn("數學科學組", math_science[0]["name"])
        self.assertEqual(len(data_science), 1)
        self.assertIn("計算與資料科學組", data_science[0]["name"])
        self.assertEqual(len(later_year), 1)
        self.assertEqual(earlier_year, [])

    def test_selects_only_latest_available_curriculum_for_a_later_cohort(self):
        catalog = {
            "programs": [
                *self.catalog["programs"],
                {
                    "department": "數學系",
                    "group": "數學科學組",
                    "admission_year": "115",
                    "name": "數學系數學科學組應修科目表（115學年度適用）",
                    "url": "https://pdc.adm.ncu.edu.tw/115-math.pdf",
                },
            ],
            "policies": self.catalog["policies"],
        }

        selected = curriculum_sources.selected_curriculum_sources(
            catalog,
            "數學系",
            "數學科學組",
            "115",
        )

        self.assertEqual(len(selected), 1)
        self.assertIn("115學年度", selected[0]["name"])

    def test_policy_documents_are_added_only_for_matching_student_status(self):
        ordinary_student = curriculum_sources.selected_curriculum_sources(
            self.catalog,
            "",
            "",
            "",
        )
        campus_bachelor = curriculum_sources.selected_curriculum_sources(
            self.catalog,
            "",
            "",
            "",
            campus_bachelor=True,
        )
        transfer_student = curriculum_sources.selected_curriculum_sources(
            self.catalog,
            "",
            "",
            "",
            transfer_student=True,
        )

        self.assertEqual(ordinary_student, [])
        self.assertEqual(campus_bachelor[0]["name"], "國立中央大學校學士學位修業辦法")
        self.assertEqual(
            transfer_student[0]["name"],
            "國立中央大學學生轉系、所、組、學程辦法",
        )

    def test_filters_ai_courses_to_department_general_ed_and_pdf_course_ids(self):
        courses = [
            {"course_id": "MA1001-A", "department": "數學系"},
            {"course_id": "CS1001-A", "department": "資訊工程學系"},
            {"course_id": "GE1001", "department": "通識教育中心"},
            {"course_id": "PH1001", "department": "物理學系"},
        ]

        result = curriculum_sources.courses_for_ai_schedule(
            courses,
            "數學系",
            "必修課程 MA1001 和跨系課程 CS1001。",
        )

        self.assertEqual(
            [course["course_id"] for course in result],
            ["MA1001-A", "CS1001-A", "GE1001"],
        )

    def test_ai_course_filter_excludes_completed_special_courses_and_marks_gen_ed(self):
        project = Path(__file__).resolve().parent
        rules, error = load_ncu_rules(project / "ncu_rules.json")
        self.assertEqual(error, "")
        rules["course_classifications"][
            "interest_physical_education_course_ids"
        ].append("PE1001")
        courses = [
            {
                "course_id": "CC0001",
                "course_name": "主系開設核心通識",
                "department": "電機工程學系",
            },
            {
                "course_id": "GS0001",
                "course_name": "一般通識",
                "department": "通識教育中心",
            },
            {
                "course_id": "IL1701",
                "course_name": "人文社會與服務學習一",
                "department": "其他單位",
            },
            {
                "course_id": "IL1702",
                "course_name": "人文社會與服務學習二",
                "department": "其他單位",
            },
            {
                "course_id": "PE1001",
                "course_name": "羽球",
                "department": "體育室",
            },
            {
                "course_id": "PH1001",
                "course_name": "普通物理",
                "department": "物理學系",
            },
        ]

        result = curriculum_sources.courses_for_ai_schedule(
            courses,
            "電機工程學系",
            profile={
                "completed_service_learning_course_ids": "IL1701",
                "completed_interest_pe_names": "羽球",
            },
            rules=rules,
            general_education_course_ids={"CC0001", "GS0001"},
        )

        self.assertEqual(
            [course["course_id"] for course in result],
            ["CC0001", "GS0001", "IL1702"],
        )
        self.assertFalse(result[0]["general_education_credit_eligible"])
        self.assertTrue(result[1]["general_education_credit_eligible"])

    def test_fetches_pdf_text_in_layout_mode(self):
        response = Mock()
        response.content = b"%PDF-1.7 test"
        page = Mock()
        page.extract_text.return_value = "課程表內容"
        reader = Mock()
        reader.is_encrypted = False
        reader.pages = [page]

        with (
            patch("curriculum_sources.requests.get", return_value=response) as get,
            patch("curriculum_sources.PdfReader", return_value=reader) as pdf_reader,
        ):
            text = curriculum_sources.fetch_curriculum_pdf_text(
                "https://pdc.adm.ncu.edu.tw/example.pdf"
            )

        self.assertEqual(text, "課程表內容")
        get.assert_called_once_with(
            "https://pdc.adm.ncu.edu.tw/example.pdf",
            timeout=30,
        )
        page.extract_text.assert_called_once_with(extraction_mode="layout")
        self.assertTrue(pdf_reader.called)

    def test_fetches_pdf_bytes_for_inline_preview(self):
        response = Mock()
        response.content = b"%PDF-1.7\npreview-content"

        with patch(
            "curriculum_sources.requests.get",
            return_value=response,
        ) as get:
            pdf_bytes = curriculum_sources.fetch_curriculum_pdf_bytes(
                "https://pdc.adm.ncu.edu.tw/example.pdf"
            )

        self.assertEqual(pdf_bytes, b"%PDF-1.7\npreview-content")
        get.assert_called_once_with(
            "https://pdc.adm.ncu.edu.tw/example.pdf",
            timeout=30,
        )

    def test_rejects_non_ncu_pdf_urls(self):
        with self.assertRaises(ValueError):
            curriculum_sources.fetch_curriculum_pdf_text(
                "https://example.com/curriculum.pdf"
            )


if __name__ == "__main__":
    unittest.main()
