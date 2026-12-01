import unittest
from datetime import date
from io import BytesIO

from PIL import Image

from app import (
    CALENDAR_TIME_FORMAT_OPTIONS,
    calendar_selection_slots,
    national_holiday_events,
    week_calendar_events,
)
from calendar_export import (
    default_course_color,
    default_week_one_monday,
    dates_for_week,
    event_color,
    render_calendar_png,
    valid_calendar_color,
)


class CalendarExportTests(unittest.TestCase):
    def test_calendar_time_axis_uses_24_hour_format(self):
        self.assertEqual(
            CALENDAR_TIME_FORMAT_OPTIONS,
            {
                "slotLabelFormat": {
                    "hour": "2-digit",
                    "minute": "2-digit",
                    "hour12": False,
                    "meridiem": False,
                },
                "eventTimeFormat": {
                    "hour": "2-digit",
                    "minute": "2-digit",
                    "hour12": False,
                    "meridiem": False,
                },
            },
        )

    def test_dragged_week_range_becomes_hourly_preference_slots(self):
        expected_slots = ["一|540", "一|600"]
        self.assertEqual(
            calendar_selection_slots(
                "2026-09-07T09:00:00",
                "2026-09-07T11:00:00",
            ),
            expected_slots,
        )
        self.assertEqual(
            calendar_selection_slots(
                "2026-09-14T09:00:00",
                "2026-09-14T11:00:00",
            ),
            expected_slots,
        )
        self.assertEqual(
            calendar_selection_slots(
                "2026-09-07T09:00:00",
                "2026-09-07T12:00:00",
            ),
            ["一|540", "一|600", "一|660"],
        )
        self.assertEqual(
            calendar_selection_slots(
                "2026-09-14T09:00:00+08:00",
                "2026-09-14T11:00:00+08:00",
            ),
            ["一|540", "一|600"],
        )

    def test_calendar_marks_taiwan_national_holidays(self):
        events = national_holiday_events([date(2026, 10, 10)])

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["title"], "國定假日｜國慶日")
        self.assertTrue(events[0]["allDay"])
        holiday_week_events = week_calendar_events(
            [],
            {},
            [],
            "1151",
            dates_for_week(date(2026, 10, 5), 1),
        )
        holiday_dates = {event["start"] for event in holiday_week_events}
        self.assertEqual(
            holiday_dates,
            {"2026-10-09", "2026-10-10"},
        )

    def test_week_calendar_includes_course_and_due_todo(self):
        events = week_calendar_events(
            [
                {
                    "id": "event-1",
                    "semester": "1151",
                    "day": "一",
                    "start": "09:00",
                    "end": "10:50",
                    "title": "課程測試",
                    "offering_id": "CS1001-A",
                    "color": "#DCEBFA",
                }
            ],
            {
                "confirmed": ["1151::CS1001-A"],
                "notes": {
                    "1151::CS1001-A": {
                        "todos": [{
                            "id": "todo-1",
                            "title": "繳交作業",
                            "due_at": "2026-09-07T23:59",
                            "completed": False,
                        }]
                    }
                },
            },
            [{
                "semester": "1151",
                "offering_id": "CS1001-A",
                "course_name": "資料結構",
                "section": "A",
            }],
            "1151",
            dates_for_week(date(2026, 9, 7), 1),
        )

        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["title"], "課程測試")
        self.assertEqual(events[1]["title"], "待辦｜資料結構｜A｜繳交作業")
        self.assertTrue(events[1]["allDay"])
        self.assertEqual(events[1]["start"], "2026-09-07")

    def test_default_week_one_date_and_week_dates(self):
        first_monday = default_week_one_monday("1151")
        self.assertEqual(first_monday, date(2026, 9, 7))
        self.assertEqual(
            dates_for_week(first_monday, 2),
            [
                date(2026, 9, 14),
                date(2026, 9, 15),
                date(2026, 9, 16),
                date(2026, 9, 17),
                date(2026, 9, 18),
                date(2026, 9, 19),
                date(2026, 9, 20),
            ],
        )

    def test_rejects_non_monday_week_anchor(self):
        with self.assertRaises(ValueError):
            dates_for_week(date(2026, 9, 8), 1)

    def test_calendar_image_contains_valid_png(self):
        week_dates = dates_for_week(date(2026, 9, 7), 1)
        image_bytes = render_calendar_png(
            [
                {
                    "day": "一",
                    "start": "09:00",
                    "end": "10:50",
                    "title": "課程測試",
                    "offering_id": "CS1001-A",
                    "color": "#DCEBFA",
                }
            ],
            "1151",
            1,
            week_dates,
        )
        self.assertTrue(image_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
        with Image.open(BytesIO(image_bytes)) as image:
            self.assertGreater(image.width, image.height)

    def test_color_is_valid_or_uses_stable_course_default(self):
        self.assertTrue(valid_calendar_color("#A1b2C3"))
        self.assertFalse(valid_calendar_color("red"))
        self.assertEqual(
            event_color({"offering_id": "CS1001-A"}),
            default_course_color("CS1001-A"),
        )


if __name__ == "__main__":
    unittest.main()
