import unittest

import app


class CourseHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.courses = app.load_menu(app.MENU_PATH)

    def test_load_menu_returns_demo_courses(self):
        self.assertGreater(len(self.courses), 0)
        self.assertTrue(
            all("offering_id" in course for course in self.courses)
        )

    def test_empty_search_returns_all_courses(self):
        self.assertEqual(
            len(app.search_courses(self.courses, "   ")),
            len(self.courses),
        )

    def test_search_matches_course_name_or_teacher(self):
        course_results = app.search_courses(self.courses, "Python")
        teacher_results = app.search_courses(self.courses, "示範教師甲")
        self.assertEqual(len(course_results), 1)
        self.assertEqual(len(teacher_results), 2)

    def test_filter_courses_combines_selected_conditions(self):
        result = app.filter_courses(
            self.courses,
            {
                "is_required": False,
                "credits": 2,
                "teacher": "",
                "days": ["一", "四"],
            },
        )
        offering_ids = {course["offering_id"] for course in result}
        self.assertEqual(offering_ids, {"DEMO101-A", "DEMO103-A"})

    def test_compare_courses_uses_unique_offering_id(self):
        result = app.compare_courses(
            self.courses,
            ["DEMO101-A", "DEMO104-B"],
        )
        self.assertEqual(
            [course["offering_id"] for course in result],
            ["DEMO101-A", "DEMO104-B"],
        )

    def test_missing_field_displays_not_provided(self):
        missing_course = {"course_name": ""}
        self.assertEqual(
            app.field_with_source(missing_course, "teacher"),
            "未提供",
        )

    def test_chat_course_data_keeps_identifiers_and_excludes_extra_fields(self):
        course_data = app.build_chat_course_data(
            [
                {
                    "offering_id": "DEMO101-A",
                    "course_name": "Python 資料整理",
                    "language": "中文（虛構示範標記）",
                    "course_goals": "練習使用 Python 整理資料",
                    "student_name": "不應傳給 AI",
                }
            ]
        )
        self.assertEqual(course_data[0]["offering_id"], "DEMO101-A")
        self.assertEqual(course_data[0]["course_name"], "Python 資料整理")
        self.assertEqual(course_data[0]["language"], "中文（虛構示範標記）")
        self.assertEqual(
            course_data[0]["course_goals"],
            "練習使用 Python 整理資料",
        )
        self.assertNotIn("student_name", course_data[0])

    def test_demo_menu_includes_language_courses_and_marks_them_fictional(self):
        language_courses = [
            course
            for course in self.courses
            if "語言" in course.get("tags", [])
        ]
        self.assertEqual(len(language_courses), 2)
        self.assertTrue(
            all(
                course["course_name"].endswith("（示範課程）")
                for course in self.courses
            )
        )
        self.assertTrue(
            all(
                "虛構" in course["sources"][0]["note"]
                for course in language_courses
            )
        )


if __name__ == "__main__":
    unittest.main()
