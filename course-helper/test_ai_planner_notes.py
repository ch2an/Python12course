import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, time, timedelta
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


class AIPlannerNotesTests(unittest.TestCase):
    def setUp(self):
        self.source = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.project = Path(self.temporary_directory.name)
        for filename in [
            "app.py",
            "calendar_export.py",
            "course_workspace.py",
            "course_review_store.py",
            "course_review_ui.py",
            "course_reviews.py",
            "course_reviews.xlsx",
            "curriculum_sources.py",
            "graduation_progress.py",
            "ncu_rules.json",
            "curriculum_sources.json",
        ]:
            shutil.copy2(self.source / filename, self.project / filename)
        (self.project / "pages").mkdir()
        for page_path in (self.source / "pages").glob("*.py"):
            shutil.copy2(page_path, self.project / "pages" / page_path.name)

        courses = [
            {
                "semester": "1151",
                "offering_id": "EE101-A",
                "course_id": "EE101",
                "course_name": "電路學",
                "section": "A",
                "teacher": "教師甲",
                "credits": 3,
                "is_required": True,
                "offering_type": "必修",
                "department": "電機工程學系",
                "meeting_times": [
                    {"day": "一", "start": "08:00", "end": "09:50"}
                ],
            },
            {
                "semester": "1151",
                "offering_id": "EE102-A",
                "course_id": "EE102",
                "course_name": "電子學",
                "section": "A",
                "teacher": "教師乙",
                "credits": 3,
                "is_required": False,
                "offering_type": "選修",
                "department": "電機工程學系",
                "meeting_times": [
                    {"day": "二", "start": "10:00", "end": "11:50"}
                ],
            },
        ]
        (self.project / "courses.json").write_text(
            json.dumps(courses, ensure_ascii=False),
            encoding="utf-8",
        )
        (self.project / "curriculum.json").write_text(
            json.dumps({
                "department_curricula": [],
                "general_education_categories": [],
            }),
            encoding="utf-8",
        )
        (self.project / "schedule.json").write_text("[]", encoding="utf-8")
        workspace = {
            "confirmed": ["1151::EE101-A", "1151::EE102-A"],
            "notes": {
                "1151::EE101-A": {
                    "text": "電路學原筆記",
                    "attachments": [],
                },
                "1151::EE102-A": {
                    "text": "電子學獨立筆記",
                    "attachments": [],
                },
            },
            "week_one_mondays": {},
        }
        (self.project / "course_workspace.json").write_text(
            json.dumps(workspace, ensure_ascii=False),
            encoding="utf-8",
        )

        self.original_directory = Path.cwd()
        os.chdir(self.project)
        sys.path.insert(0, str(self.project))

    def tearDown(self):
        os.chdir(self.original_directory)
        sys.path.remove(str(self.project))
        self.temporary_directory.cleanup()

    def test_notes_and_todos_are_independent_on_workspace_page(self):
        app_test = AppTest.from_file(
            str(self.project / "pages" / "課程筆記與待辦.py")
        ).run(timeout=60)
        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])

        selector = next(
            widget
            for widget in app_test.selectbox
            if widget.label == "選擇課程"
        )
        self.assertEqual(len(selector.options), 2)
        note_area = next(
            widget
            for widget in app_test.text_area
            if widget.label == "課程筆記"
        )
        self.assertEqual(note_area.value, "電路學原筆記")

        note_area.set_value("電路學更新筆記")
        next(
            button
            for button in app_test.button
            if button.label == "儲存筆記與附件"
        ).click()
        app_test.run(timeout=60)

        saved_workspace = json.loads(
            (self.project / "course_workspace.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            saved_workspace["notes"]["1151::EE101-A"]["text"],
            "電路學更新筆記",
        )
        self.assertEqual(
            saved_workspace["notes"]["1151::EE102-A"]["text"],
            "電子學獨立筆記",
        )

        selector = next(
            widget
            for widget in app_test.selectbox
            if widget.label == "選擇課程"
        )
        selector.set_value("1151::EE102-A")
        app_test.run(timeout=60)
        note_area = next(
            widget
            for widget in app_test.text_area
            if widget.label == "課程筆記"
        )
        self.assertEqual(note_area.value, "電子學獨立筆記")

        next(
            widget
            for widget in app_test.text_input
            if widget.label == "待辦事項"
        ).set_value("繳交電子學作業")
        next(
            widget
            for widget in app_test.date_input
            if widget.label == "繳交日期"
        ).set_value(date.today() + timedelta(days=1))
        next(
            widget
            for widget in app_test.time_input
            if widget.label == "繳交時間"
        ).set_value(time(17, 30))
        next(
            widget
            for widget in app_test.number_input
            if widget.label == "提前提醒（小時）"
        ).set_value(48)
        app_test.run(timeout=60)
        next(
            button
            for button in app_test.button
            if button.label == "新增待辦"
        ).click()
        app_test.run(timeout=60)

        saved_workspace = json.loads(
            (self.project / "course_workspace.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            saved_workspace["notes"]["1151::EE101-A"]["todos"],
            [],
        )
        todo = saved_workspace["notes"]["1151::EE102-A"]["todos"][0]
        self.assertEqual(todo["title"], "繳交電子學作業")
        self.assertEqual(
            todo["due_at"],
            (date.today() + timedelta(days=1)).isoformat() + "T17:30",
        )
        self.assertTrue(todo["notification_enabled"])
        self.assertEqual(todo["reminder_hours_before"], 48)
        self.assertTrue(
            any("即將到期" in str(item.value) for item in app_test.warning)
        )

    def test_calendar_page_renders_without_errors(self):
        app_test = AppTest.from_file(
            str(self.project / "pages" / "週課表與行事曆.py")
        ).run(timeout=60)

        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        self.assertTrue(
            any("本週行事曆" in str(item.value) for item in app_test.markdown)
        )
        week_selector = next(
            widget
            for widget in app_test.selectbox
            if widget.label == "查看第幾週（共 16 週）"
        )
        self.assertEqual(len(week_selector.options), 16)

    def test_ai_planner_asks_one_question_then_advances(self):
        app_test = AppTest.from_file(
            str(self.project / "pages" / "AI_幫忙排課.py")
        ).run(timeout=60)
        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        department_options = app_test.get_by_key("planner_department").options
        self.assertIn("資訊工程學系（資工系）", department_options)
        self.assertIn("電機工程學系（電機系）", department_options)

        app_test.get_by_key("planner_department").set_value("電機工程學系")
        app_test.get_by_key("planner_grade").set_value("大一")
        app_test.run(timeout=60)
        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        self.assertNotIn(
            "入學年度",
            [widget.label for widget in app_test.text_input],
        )
        self.assertTrue(
            any("目前已修過哪些課" in str(item.value) for item in app_test.markdown)
        )
        self.assertTrue(
            any("114 學年度及之後" in str(item.value) for item in app_test.caption)
        )
        self.assertTrue(
            any("本系必選修科目表" in str(item.value) for item in app_test.markdown)
        )
        self.assertTrue(
            any(
                widget.label == "顯示頁內 PDF 預覽"
                for widget in app_test.toggle
            )
        )
        self.assertFalse(
            any("適用年度未確認" in str(item.value) for item in app_test.warning)
        )

        app_test.get_by_key("planner_guided_chat_input").set_value("沒有")
        app_test.run(timeout=60)
        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        self.assertTrue(
            any(
                any(
                    kw in str(item.value)
                    for kw in ("這學期你希望修幾學分", "你最多能接受修幾學分", "哪些時段你不想上課")
                )
                for item in app_test.markdown
            )
        )

    def test_ai_planner_can_restart_after_creating_a_draft(self):
        app_test = AppTest.from_file(
            str(self.project / "pages" / "AI_幫忙排課.py")
        ).run(timeout=60)
        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        self.assertFalse(
            any(button.label == "重新規劃課表" for button in app_test.button)
        )

        app_test.session_state["planner_draft_created"] = True
        app_test.session_state["planner_ai_courses"] = []
        app_test.session_state["planner_ai_required_course_ids"] = []
        app_test.session_state["planner_draft_rows"] = []
        app_test.session_state["planner_credit_shortfall_options"] = []
        app_test.session_state["planner_plan_confirmed"] = False
        app_test.session_state["schedule_events"] = [{
            "id": "existing-event",
            "title": "既有行程",
            "semester": "1151",
            "day": "一",
            "start": "08:00",
            "end": "09:00",
            "teacher": "",
            "todo": "",
        }]
        app_test.run(timeout=60)
        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        self.assertTrue(
            any(button.label == "重新規劃課表" for button in app_test.button)
        )

        next(
            button
            for button in app_test.button
            if button.label == "重新規劃課表"
        ).click()
        app_test.run(timeout=60)

        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        self.assertFalse(app_test.session_state["planner_draft_created"])
        self.assertFalse(app_test.session_state["planner_plan_confirmed"])
        self.assertEqual(app_test.session_state["planner_draft_rows"], [])
        self.assertEqual(
            app_test.session_state["schedule_events"][0]["id"],
            "existing-event",
        )
        self.assertFalse(
            any(button.label == "重新規劃課表" for button in app_test.button)
        )

    def test_ai_planner_reports_candidate_pool_shortfall_before_api_call(self):
        profile = {
            "department": "電機工程學系",
            "department_group": "",
            "admission_year": "114",
            "grade": "大一",
            "department_requirements": "",
            "completed_courses": "沒有",
            "interests": "沒有偏好",
            "target_credits": 21,
            "maximum_credits": 21,
            "unavailable_times": "沒有限制",
            "workload": "不指定",
            "transfer_student": False,
            "campus_bachelor": False,
            "preferred_days": [],
            "preferred_time_slots": [],
        }
        (self.project / "course_profile.json").write_text(
            json.dumps(profile, ensure_ascii=False),
            encoding="utf-8",
        )

        with (
            patch(
                "curriculum_sources.fetch_curriculum_pdf_text",
                return_value="",
            ),
            patch("app.generate_schedule_draft") as generate_schedule_draft,
        ):
            generate_schedule_draft.side_effect = AssertionError(
                "The AI must not run when candidate credits are insufficient."
            )
            app_test = AppTest.from_file(
                str(self.project / "pages" / "AI_幫忙排課.py")
            ).run(timeout=60)
            self.assertFalse(
                app_test.exception,
                [str(error) for error in app_test.exception],
            )

            app_test.get_by_key("planner_guided_chat_input").set_value(
                "不指定"
            )
            app_test.run(timeout=60)
            app_test.get_by_key("planner_guided_chat_input").set_value(
                "開始規劃"
            )
            app_test.run(timeout=60)

        self.assertFalse(
            app_test.exception,
            [str(error) for error in app_test.exception],
        )
        self.assertTrue(
            any(
                "目前資料庫中1151學期／電機工程學系的可用開課資料不足（僅 6 學分）"
                in str(item.value)
                for item in app_test.error
            ),
            [str(item.value) for item in app_test.error],
        )
        self.assertTrue(
            any(
                "EE101" in str(dataframe.value)
                for dataframe in app_test.dataframe
            ),
            [str(dataframe.value) for dataframe in app_test.dataframe],
        )
        generate_schedule_draft.assert_not_called()

    def test_homepage_renders_today_and_weekly_agenda_sections(self):
        app_test = AppTest.from_file(str(self.project / "app.py")).run(timeout=60)
        self.assertFalse(app_test.exception, [str(error) for error in app_test.exception])
        self.assertTrue(
            any("今日行程" in str(item.value) for item in app_test.subheader)
        )
        self.assertTrue(
            any("這週截止的待辦" in str(item.value) for item in app_test.subheader)
        )


if __name__ == "__main__":
    unittest.main()
