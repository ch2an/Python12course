import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app


class SessionState(dict):
    def __getattr__(self, key):
        return self[key]

    def __setattr__(self, key, value):
        self[key] = value


class GuidedPlannerTests(unittest.TestCase):
    def test_questions_are_asked_one_at_a_time_and_answers_are_validated(self):
        profile = {
            "completed_courses": "未提供",
            "target_credits": 0,
            "maximum_credits": 0,
            "unavailable_times": "未提供",
            "interests": "未提供",
        }

        first_question = app.next_guided_planning_question(profile)
        self.assertEqual(first_question[0], "completed_courses")
        self.assertEqual(first_question[1].count("？"), 1)

        self.assertEqual(
            app.record_guided_planning_answer(profile, "completed_courses", "沒有"),
            "",
        )
        self.assertEqual(
            app.next_guided_planning_question(profile)[0],
            "target_credits",
        )
        self.assertIn(
            "整數",
            app.record_guided_planning_answer(profile, "target_credits", "很多"),
        )
        self.assertEqual(
            app.record_guided_planning_answer(profile, "target_credits", "18 學分"),
            "",
        )
        self.assertIn(
            "不能低於",
            app.record_guided_planning_answer(profile, "maximum_credits", "15"),
        )
        self.assertEqual(
            app.record_guided_planning_answer(profile, "maximum_credits", "20"),
            "",
        )
        self.assertEqual(
            app.next_guided_planning_question(profile)[0],
            "unavailable_times",
        )

    def test_generate_schedule_draft_accepts_only_real_offerings(self):
        course = {
            "offering_id": "EE101-A",
            "course_id": "EE101",
            "course_name": "電路學",
            "semester": "1151",
            "section": "A",
            "credits": 3,
            "meeting_times": [
                {"day": "一", "start": "08:00", "end": "09:50"}
            ],
        }
        fake_streamlit = SimpleNamespace(
            secrets={"GEMINI_API_KEY": "test-key"}
        )
        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = SimpleNamespace(
                text=json.dumps({"offering_ids": ["EE101-A"]})
            )
            selected, error = app.generate_schedule_draft(
                {"maximum_credits": 6},
                [course],
            )
        self.assertEqual((selected, error), (["EE101-A"], ""))
        request = client.models.generate_content.call_args.kwargs
        config = request["config"]
        self.assertEqual(config.response_mime_type, "application/json")
        self.assertIn("114 學年度及之後", request["contents"])
        self.assertIn("113 學年度以前", request["contents"])

        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = SimpleNamespace(
                text=json.dumps({"offering_ids": ["NOT-A-REAL-COURSE"]})
            )
            selected, error = app.generate_schedule_draft({}, [course])
        self.assertEqual(selected, [])
        self.assertIn("不符合本學期開課資料", error)

    def test_generate_schedule_draft_keeps_overlapping_offerings(self):
        courses = [
            {
                "offering_id": "EE101-A",
                "course_id": "EE101",
                "course_name": "電路學",
                "section": "A",
                "credits": 3,
                "meeting_times": [
                    {"day": "一", "start": "08:00", "end": "09:50"}
                ],
            },
            {
                "offering_id": "EE102-A",
                "course_id": "EE102",
                "course_name": "電子學",
                "section": "A",
                "credits": 3,
                "meeting_times": [
                    {"day": "一", "start": "09:00", "end": "10:00"}
                ],
            },
        ]
        fake_streamlit = SimpleNamespace(
            secrets={"GEMINI_API_KEY": "test-key"}
        )
        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = SimpleNamespace(
                text=json.dumps({
                    "offering_ids": ["EE101-A", "EE102-A"],
                })
            )
            selected, error = app.generate_schedule_draft({}, courses)

        self.assertEqual(selected, ["EE101-A", "EE102-A"])
        self.assertEqual(error, "")
        self.assertTrue(app.schedule_plan_conflicts(courses))

    def test_schedule_conflicts_and_confirmation_preserve_existing_events(self):
        course = {
            "offering_id": "EE101-A",
            "course_id": "EE101",
            "course_name": "電路學",
            "semester": "1151",
            "section": "A",
            "teacher": "教師甲",
            "credits": 3,
            "meeting_times": [
                {"day": "一", "start": "08:00", "end": "09:50"}
            ],
        }
        conflict = {
            "offering_id": "EE102-A",
            "course_id": "EE102",
            "course_name": "電子學",
            "meeting_times": [
                {"day": "一", "start": "09:00", "end": "10:00"}
            ],
        }
        self.assertTrue(app.schedule_plan_conflicts([course, conflict]))

        original_directory = os.getcwd()
        with tempfile.TemporaryDirectory() as temporary_directory:
            os.chdir(temporary_directory)
            existing_event = {
                "id": "custom-event",
                "offering_id": "CUSTOM",
                "title": "自訂活動",
                "semester": "1151",
                "day": "二",
                "start": "14:00",
                "end": "15:00",
            }
            fake_streamlit = SimpleNamespace(
                session_state=SessionState(schedule_events=[existing_event])
            )
            try:
                with patch.object(app, "st", fake_streamlit):
                    added, missing_times, duplicate_course_ids = (
                        app.add_schedule_plan_to_week([course], "1151")
                    )
                self.assertTrue(added)
                self.assertEqual(missing_times, [])
                self.assertEqual(duplicate_course_ids, [])
                self.assertEqual(
                    [event["id"] for event in fake_streamlit.session_state["schedule_events"]],
                    ["custom-event", "EE101-A-一-08:00"],
                )
                saved_events = json.loads(
                    Path("schedule.json").read_text(encoding="utf-8")
                )
                self.assertEqual(len(saved_events), 2)
            finally:
                os.chdir(original_directory)

    def test_confirming_schedule_keeps_overlapping_courses(self):
        courses = [
            {
                "offering_id": "EE101-A",
                "course_id": "EE101",
                "course_name": "電路學",
                "semester": "1151",
                "section": "A",
                "credits": 3,
                "meeting_times": [
                    {"day": "一", "start": "08:00", "end": "09:50"}
                ],
            },
            {
                "offering_id": "EE102-A",
                "course_id": "EE102",
                "course_name": "電子學",
                "semester": "1151",
                "section": "A",
                "credits": 3,
                "meeting_times": [
                    {"day": "一", "start": "09:00", "end": "10:00"}
                ],
            },
        ]
        original_directory = os.getcwd()
        with tempfile.TemporaryDirectory() as temporary_directory:
            os.chdir(temporary_directory)
            fake_streamlit = SimpleNamespace(
                session_state=SessionState(schedule_events=[])
            )
            try:
                with patch.object(app, "st", fake_streamlit):
                    added, missing_times, duplicate_course_ids = (
                        app.add_schedule_plan_to_week(courses, "1151")
                    )

                self.assertTrue(added)
                self.assertEqual(missing_times, [])
                self.assertEqual(duplicate_course_ids, [])
                self.assertTrue(
                    app.schedule_plan_conflicts(
                        courses,
                        fake_streamlit.session_state.schedule_events,
                        "1151",
                    )
                )
                saved_events = json.loads(
                    Path("schedule.json").read_text(encoding="utf-8")
                )
                self.assertEqual(len(saved_events), 2)
            finally:
                os.chdir(original_directory)

    def test_home_agenda_shows_today_and_only_open_todos_due_this_week(self):
        course = {
            "semester": "1151",
            "offering_id": "EE101-A",
            "course_name": "電路學",
            "section": "A",
            "teacher": "教師甲",
        }
        workspace = {
            "confirmed": ["1151::EE101-A"],
            "notes": {
                "1151::EE101-A": {
                    "todos": [
                        {
                            "title": "本週作業",
                            "due_at": "2026-12-03T17:00",
                            "completed": False,
                        },
                        {
                            "title": "下週作業",
                            "due_at": "2026-12-07T17:00",
                            "completed": False,
                        },
                        {
                            "title": "已完成作業",
                            "due_at": "2026-12-04T17:00",
                            "completed": True,
                        },
                    ]
                }
            },
        }
        schedule_events = [
            {
                "semester": "1151",
                "offering_id": "EE101-A",
                "day": "二",
                "start": "08:00",
                "end": "09:50",
            },
            {
                "semester": "1151",
                "offering_id": "EE101-A",
                "day": "三",
                "start": "08:00",
                "end": "09:50",
            },
        ]

        today_rows, todo_rows = app.home_agenda_rows(
            [course],
            workspace,
            schedule_events,
            "1151",
            datetime(2026, 12, 1, 12, 0),
        )

        self.assertEqual(len(today_rows), 1)
        self.assertEqual(today_rows[0]["課程"], "電路學")
        self.assertEqual([row["待辦事項"] for row in todo_rows], ["本週作業"])


if __name__ == "__main__":
    unittest.main()
