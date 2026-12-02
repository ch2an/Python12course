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
    def test_candidate_credit_summary_counts_parallel_sections_once(self):
        courses = [
            {"course_id": "CS1001-A", "credits": 3},
            {"course_id": "CS1001-B", "credits": 3},
            {"course_id": "GE1001", "credits": 2},
            {"course_id": "GE1002", "credits": None},
        ]

        total, courses_without_credits = app.candidate_course_credit_summary(
            courses
        )

        self.assertEqual(total, 5)
        self.assertEqual(courses_without_credits, [courses[-1]])

    def test_schedule_plan_week_grid_groups_courses_by_day_and_hour(self):
        courses = [
            {
                "offering_id": "EE101-A",
                "course_name": "電路學",
                "meeting_times": [
                    {"day": "一", "start": "08:30", "end": "10:20"}
                ],
            },
            {
                "offering_id": "EE102-A",
                "course_name": "電子學",
                "meeting_times": [
                    {"day": "一", "start": "08:00", "end": "09:50"}
                ],
            },
            {
                "offering_id": "EE103-A",
                "course_name": "時間未提供",
                "meeting_times": [],
            },
        ]

        rows, time_slots, cell_courses, unscheduled = (
            app.schedule_plan_week_grid(courses)
        )

        self.assertEqual(rows[0]["時間"], "08:00")
        self.assertIn("電路學", rows[0]["星期一"])
        self.assertIn("電子學", rows[0]["星期一"])
        self.assertEqual(
            [course["offering_id"] for course in cell_courses[(8 * 60, "一")]],
            ["EE101-A", "EE102-A"],
        )
        self.assertEqual(time_slots[0], 8 * 60)
        nine_am_row = next(row for row in rows if row["時間"] == "09:00")
        self.assertIn("電路學", nine_am_row["星期一"])
        self.assertIn("電子學", nine_am_row["星期一"])
        ten_am_row = next(row for row in rows if row["時間"] == "10:00")
        self.assertIn("電路學", ten_am_row["星期一"])
        self.assertEqual(
            [course["offering_id"] for course in unscheduled],
            ["EE103-A"],
        )

    def test_credit_shortfall_options_keep_required_courses_and_vary_offerings(self):
        courses = [
            {
                "offering_id": "EE101-A",
                "course_id": "EE101",
                "course_name": "必修課",
                "credits": 3,
                "meeting_times": [
                    {"day": "一", "start": "08:00", "end": "09:50"}
                ],
            },
            {
                "offering_id": "EE201-A",
                "course_id": "EE201",
                "course_name": "選修甲",
                "credits": 3,
                "meeting_times": [
                    {"day": "二", "start": "10:00", "end": "11:50"}
                ],
            },
            {
                "offering_id": "EE202-A",
                "course_id": "EE202",
                "course_name": "選修乙",
                "credits": 3,
                "meeting_times": [
                    {"day": "三", "start": "10:00", "end": "11:50"}
                ],
            },
            {
                "offering_id": "EE203-A",
                "course_id": "EE203",
                "course_name": "選修丙",
                "credits": 3,
                "meeting_times": [
                    {"day": "四", "start": "10:00", "end": "11:50"}
                ],
            },
        ]

        options = app.build_credit_shortfall_options(
            courses,
            {
                "completed_courses": "沒有",
                "target_credits": 6,
                "maximum_credits": 6,
            },
            ["EE101-A"],
            ["EE101"],
            option_count=3,
        )

        self.assertGreaterEqual(len(options), 2)
        self.assertEqual(options[0]["credits"], 3)
        self.assertTrue(
            all(
                any(
                    course["course_id"] == "EE101"
                    for course in option["courses"]
                )
                for option in options
            )
        )
        self.assertGreaterEqual(
            len({
                tuple(sorted(
                    course["offering_id"] for course in option["courses"]
                ))
                for option in options
            }),
            2,
        )

    def test_required_course_preference_conflicts_include_matching_course_data(self):
        course = {
            "offering_id": "EE101-A",
            "course_id": "EE101",
            "course_name": "必修電路學",
            "meeting_times": [
                {"day": "一", "start": "08:30", "end": "09:20"}
            ],
        }

        conflicts = app.required_course_preference_conflicts(
            [course],
            ["EE101"],
            ["一|480", "二|600"],
        )

        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["course"], course)
        self.assertEqual(
            conflicts[0]["preferred_time_slots"],
            ["星期一 08:00-09:00"],
        )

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
        self.assertIn(
            "格式",
            app.record_guided_planning_answer(
                profile,
                "unavailable_times",
                "平日早上",
            ),
        )
        self.assertEqual(
            app.record_guided_planning_answer(
                profile,
                "unavailable_times",
                "星期一 08:00-10:00",
            ),
            "",
        )
        self.assertEqual(
            app.parse_unavailable_time_blocks(profile["unavailable_times"]),
            [{"day": "一", "start": "08:00", "end": "10:00"}],
        )
        self.assertEqual(
            app.record_guided_planning_answer(
                profile,
                "interests",
                "沒有偏好",
            ),
            "",
        )
        self.assertEqual(
            app.next_guided_planning_question(profile)[0],
            "workload",
        )
        self.assertEqual(
            app.record_guided_planning_answer(profile, "workload", "中等"),
            "",
        )
        self.assertIsNone(app.next_guided_planning_question(profile))

    def test_generate_schedule_draft_accepts_only_real_offerings(self):
        course = {
            "offering_id": "EE101-A",
            "course_id": "EE101",
            "course_name": "電路學",
            "semester": "1151",
            "section": "A",
            "credits": 3,
            "community_reviews": [{
                "semester": "1142",
                "teacher": "教師甲",
                "rating": 5,
                "text": "講解清楚，作業量適中",
                "tags": ["清楚", "適中"],
                "source": "student",
            }],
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
                text=json.dumps({
                    "required_course_ids": ["EE101"],
                    "offering_ids": ["EE101-A"],
                })
            )
            selected, error, required_ids = app.generate_schedule_draft(
                {
                    "maximum_credits": 6,
                    "unavailable_times": "沒有限制",
                },
                [course],
            )
        self.assertEqual(
            (selected, error, required_ids),
            (["EE101-A"], "", ["EE101"]),
        )
        request = client.models.generate_content.call_args.kwargs
        config = request["config"]
        self.assertEqual(config.response_mime_type, "application/json")
        self.assertIn("114 學年度及之後", request["contents"])
        self.assertIn("113 學年度以前", request["contents"])
        self.assertIn("必須納入", request["contents"])
        self.assertIn("目標學分", request["contents"])
        self.assertIn("community_reviews", request["contents"])
        self.assertIn("作業量適中", request["contents"])

        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = SimpleNamespace(
                text=json.dumps({
                    "required_course_ids": [],
                    "offering_ids": ["NOT-A-REAL-COURSE"],
                })
            )
            selected, error, required_ids = app.generate_schedule_draft(
                {"unavailable_times": "沒有限制"},
                [course],
            )
        self.assertEqual(selected, [])
        self.assertEqual(required_ids, [])
        self.assertIn("本學期開課資料", error)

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
                    "required_course_ids": [],
                    "offering_ids": ["EE101-A", "EE102-A"],
                })
            )
            selected, error, required_ids = app.generate_schedule_draft(
                {"unavailable_times": "沒有限制"},
                courses,
            )

        self.assertEqual(selected, ["EE101-A", "EE102-A"])
        self.assertEqual(error, "")
        self.assertEqual(required_ids, [])
        self.assertTrue(app.schedule_plan_conflicts(courses))

    def test_schedule_draft_enforces_requirements_completed_courses_and_time_limits(self):
        courses = [
            {
                "offering_id": "EE101-A",
                "course_id": "EE101",
                "course_name": "電路學",
                "credits": 3,
                "meeting_times": [
                    {"day": "二", "start": "10:00", "end": "11:50"}
                ],
            },
            {
                "offering_id": "EE102-A",
                "course_id": "EE102",
                "course_name": "電子學",
                "credits": 3,
                "meeting_times": [
                    {"day": "二", "start": "13:00", "end": "14:50"}
                ],
            },
            {
                "offering_id": "EE103-A",
                "course_id": "EE103",
                "course_name": "不方便的課",
                "credits": 3,
                "meeting_times": [
                    {"day": "一", "start": "09:00", "end": "10:50"}
                ],
            },
        ]
        profile = {
            "completed_courses": "EE102、已修過電子學",
            "department_requirements": "EE101",
            "verified_required_course_ids": ["EE101"],
            "target_credits": 3,
            "maximum_credits": 6,
            "unavailable_times": "星期一 08:00-12:00",
        }
        eligible = app.courses_for_schedule_constraints(profile, courses)
        self.assertEqual(
            [course["offering_id"] for course in eligible],
            ["EE101-A"],
        )
        self.assertEqual(
            app.required_course_ids_from_profile(profile),
            ["EE101"],
        )

    def test_schedule_draft_rejects_missing_required_course(self):
        courses = [
            {
                "offering_id": "EE101-A",
                "course_id": "EE101",
                "course_name": "必修課",
                "credits": 3,
                "meeting_times": [
                    {"day": "二", "start": "10:00", "end": "11:50"}
                ],
            },
            {
                "offering_id": "EE102-A",
                "course_id": "EE102",
                "course_name": "其他課程",
                "credits": 3,
                "meeting_times": [
                    {"day": "三", "start": "10:00", "end": "11:50"}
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
                    "required_course_ids": ["EE101"],
                    "offering_ids": ["EE102-A"],
                })
            )
            selected, error, required_ids = app.generate_schedule_draft(
                {
                    "target_credits": 3,
                    "maximum_credits": 6,
                    "unavailable_times": "沒有限制",
                },
                courses,
            )

        self.assertEqual(selected, [])
        self.assertIn("漏掉應修課程 EE101", error)
        self.assertEqual(required_ids, [])

    def test_schedule_draft_rejects_a_plan_below_target_credits(self):
        course = {
            "offering_id": "EE101-A",
            "course_id": "EE101",
            "course_name": "電路學",
            "credits": 3,
            "meeting_times": [
                {"day": "二", "start": "10:00", "end": "11:50"}
            ],
        }
        another_course = {
            "offering_id": "EE102-A",
            "course_id": "EE102",
            "course_name": "電子學",
            "credits": 3,
            "meeting_times": [
                {"day": "三", "start": "10:00", "end": "11:50"}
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
                text=json.dumps({
                    "required_course_ids": [],
                    "offering_ids": ["EE101-A"],
                })
            )
            selected, error, required_ids = app.generate_schedule_draft(
                {
                    "target_credits": 6,
                    "maximum_credits": 9,
                    "unavailable_times": "沒有限制",
                    "verified_required_course_ids": ["EE101"],
                },
                [course, another_course],
            )

        self.assertEqual(selected, ["EE101-A"])
        self.assertIn("低於你設定的目標 6 學分", error)
        self.assertEqual(required_ids, ["EE101"])

    def test_schedule_draft_stops_before_ai_when_candidate_credits_are_below_floor(self):
        courses = [
            {
                "offering_id": "EE10" + str(index) + "-A",
                "course_id": "EE10" + str(index),
                "course_name": "課程" + str(index),
                "credits": 3,
                "meeting_times": [
                    {"day": "二", "start": "10:00", "end": "11:50"}
                ],
            }
            for index in range(1, 6)
        ]
        fake_streamlit = SimpleNamespace(
            secrets={"GEMINI_API_KEY": "test-key"}
        )
        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            selected, error, _ = app.generate_schedule_draft(
                {
                    "department": "電機工程學系",
                    "grade": "大一",
                    "target_credits": 16,
                    "maximum_credits": 18,
                    "unavailable_times": "沒有限制",
                },
                courses,
            )

        self.assertEqual(selected, [])
        self.assertIn("目前開課資料不足", error)
        self.assertIn("15 學分", error)
        self.assertIn("16 學分", error)
        client_factory.assert_not_called()

    def test_schedule_draft_rejects_ai_plan_below_grade_floor(self):
        courses = [
            {
                "offering_id": "EE10" + str(index) + "-A",
                "course_id": "EE10" + str(index),
                "course_name": "課程" + str(index),
                "credits": 3,
                "meeting_times": [
                    {"day": "二", "start": "10:00", "end": "11:50"}
                ],
            }
            for index in range(1, 7)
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
                    "required_course_ids": [],
                    "offering_ids": ["EE101-A"],
                })
            )
            selected, error, _ = app.generate_schedule_draft(
                {
                    "department": "電機工程學系",
                    "grade": "大一",
                    "target_credits": 16,
                    "maximum_credits": 18,
                    "unavailable_times": "沒有限制",
                },
                courses,
            )

        self.assertEqual(selected, ["EE101-A"])
        self.assertIn("低於校定本學期最低學分 16 學分", error)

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
