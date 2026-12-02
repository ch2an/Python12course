import unittest
from unittest.mock import patch

from course_review_store import (
    CourseReviewStoreError,
    attach_approved_reviews_to_courses,
    build_legacy_review_records,
    import_legacy_course_reviews,
    load_course_reviews_from_supabase,
    moderate_course_review,
    submit_course_review,
    supabase_credentials,
)


class FakeResponse:
    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code
        self.ok = status_code < 400
        self.content = b"response"
        self.text = ""

    def json(self):
        return self._data


class CourseReviewStoreTests(unittest.TestCase):
    def test_reads_supabase_credentials_without_exposing_missing_values(self):
        self.assertIsNone(supabase_credentials({}))
        self.assertEqual(
            supabase_credentials({
                "SUPABASE_URL": "https://example.supabase.co/",
                "SUPABASE_KEY": "server-key",
            }),
            ("https://example.supabase.co", "server-key"),
        )
        with self.assertRaises(CourseReviewStoreError):
            supabase_credentials({
                "SUPABASE_URL": "http://example.invalid",
                "SUPABASE_KEY": "server-key",
            })

    def test_loads_only_requested_review_status_and_normalizes_tags(self):
        record = {
            "id": "review-id",
            "course_id": "EE101",
            "course_name": "電路學",
            "teacher": "教師甲",
            "semester": "1151",
            "review_date": "2026-12-01",
            "rating": 5,
            "review_text": "作業有幫助",
            "tags": ["作業", "實用"],
            "source": "student",
            "status": "approved",
            "created_at": "2026-12-01T10:00:00+00:00",
        }
        with patch(
            "course_review_store.requests.request",
            return_value=FakeResponse([record]),
        ) as request:
            reviews = load_course_reviews_from_supabase(
                "https://example.supabase.co",
                "server-key",
            )

        self.assertEqual(reviews[0]["summary"], "作業有幫助")
        self.assertEqual(reviews[0]["tags"], "#作業 #實用")
        self.assertEqual(request.call_args.kwargs["params"]["status"], "eq.approved")

    def test_submissions_are_pending_and_require_taken_course_attestation(self):
        response_record = {
            "id": "review-id",
            "course_id": "EE101",
            "offering_id": "EE101-A",
            "course_name": "電路學",
            "teacher": "教師甲",
            "semester": "1151",
            "rating": 4,
            "review_text": "說明清楚",
            "tags": ["清楚"],
            "source": "student",
            "status": "pending",
            "attests_taken": True,
            "created_at": "2026-12-01T10:00:00+00:00",
        }
        with patch(
            "course_review_store.requests.request",
            return_value=FakeResponse([response_record], status_code=201),
        ) as request:
            submitted = submit_course_review(
                "https://example.supabase.co",
                "server-key",
                {
                    "course_id": "EE101",
                    "offering_id": "EE101-A",
                    "course_name": "電路學",
                    "teacher": "教師甲",
                    "semester": "1151",
                    "rating": 4,
                    "review_text": "說明清楚",
                    "tags": "清楚",
                    "attests_taken": True,
                },
            )

        payload = request.call_args.kwargs["json"]
        self.assertEqual(payload["status"], "pending")
        self.assertEqual(payload["source"], "student")
        self.assertTrue(payload["attests_taken"])
        self.assertEqual(submitted["status"], "pending")
        with self.assertRaises(ValueError):
            submit_course_review(
                "https://example.supabase.co",
                "server-key",
                {
                    "course_name": "電路學",
                    "teacher": "教師甲",
                    "semester": "1151",
                    "rating": 4,
                    "review_text": "心得",
                    "attests_taken": False,
                },
            )

    def test_moderation_only_allows_approved_or_rejected_states(self):
        response_record = {
            "id": "550e8400-e29b-41d4-a716-446655440000",
            "course_name": "電路學",
            "teacher": "教師甲",
            "semester": "1151",
            "review_text": "說明清楚",
            "tags": [],
            "status": "approved",
            "created_at": "2026-12-01T10:00:00+00:00",
        }
        with patch(
            "course_review_store.requests.request",
            return_value=FakeResponse([response_record]),
        ) as request:
            result = moderate_course_review(
                "https://example.supabase.co",
                "server-key",
                response_record["id"],
                "approved",
            )
        self.assertEqual(result["status"], "approved")
        self.assertEqual(request.call_args.kwargs["json"]["status"], "approved")
        with self.assertRaises(ValueError):
            moderate_course_review(
                "https://example.supabase.co",
                "server-key",
                response_record["id"],
                "pending",
            )

    def test_only_approved_reviews_are_attached_to_matching_courses(self):
        courses = [{
            "course_id": "EE101",
            "course_name": "電路學",
            "teacher": "教師甲",
            "reviews": [],
        }]
        reviews = [
            {
                "course_id": "EE101",
                "course_name": "電路學",
                "teacher": "教師甲",
                "semester": "1142",
                "rating": 4,
                "review_text": "講解清楚",
                "tags": ["清楚"],
                "source": "student",
                "status": "approved",
            },
            {
                "course_id": "EE101",
                "course_name": "電路學",
                "teacher": "教師甲",
                "semester": "1151",
                "rating": 1,
                "review_text": "待審不可參考",
                "tags": [],
                "source": "student",
                "status": "pending",
            },
        ]

        enriched = attach_approved_reviews_to_courses(courses, reviews)

        self.assertEqual(len(enriched[0]["community_reviews"]), 1)
        self.assertEqual(
            enriched[0]["community_reviews"][0]["text"],
            "講解清楚",
        )

    def test_legacy_import_records_have_stable_keys_and_optional_course_match(self):
        xlsx_reviews = [{
            "date": "2026-12-01",
            "semester": "114-2",
            "teacher": "教師甲",
            "course_name": "電路學",
            "summary": "原有整理摘要",
            "tags": "#實用 #清楚",
        }]
        courses = [{
            "course_id": "EE101",
            "course_name": "電路學",
            "teacher": "教師甲",
            "semester": "1151",
        }]

        first = build_legacy_review_records(xlsx_reviews, courses)
        second = build_legacy_review_records(xlsx_reviews, courses)

        self.assertEqual(first, second)
        self.assertEqual(first[0]["course_id"], "EE101")
        self.assertEqual(first[0]["status"], "approved")
        self.assertEqual(first[0]["source"], "legacy_opt_summary")
        self.assertEqual(first[0]["rating"], None)
        self.assertTrue(first[0]["legacy_key"])

    def test_import_sends_idempotent_batches(self):
        records = [{"legacy_key": "one"}, {"legacy_key": "two"}]
        with patch(
            "course_review_store.requests.request",
            return_value=FakeResponse(None),
        ) as request:
            processed = import_legacy_course_reviews(
                "https://example.supabase.co",
                "server-key",
                records,
                batch_size=1,
            )
        self.assertEqual(processed, 2)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(
            request.call_args.kwargs["headers"]["Prefer"],
            "resolution=ignore-duplicates,return=minimal",
        )


if __name__ == "__main__":
    unittest.main()
