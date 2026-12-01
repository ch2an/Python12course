import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app
from google.genai.errors import APIError
try:
    from httpx import HTTPError as HttpTransportError
except ImportError:
    from httpx2 import HTTPError as HttpTransportError


class GeminiScheduleTests(unittest.TestCase):
    def test_reads_gemini_secret_and_sends_chat_history(self):
        fake_streamlit = SimpleNamespace(secrets={"GEMINI_API_KEY": "test-key"})
        response = SimpleNamespace(text="課表建議")
        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = response

            answer, error = app.chat_schedule(
                {"department": "資工系"},
                "幫我規劃課表",
                [{"offering_id": "CS101", "course_name": "程式設計"}],
                [
                    {"role": "user", "content": "我想修必修"},
                    {"role": "assistant", "content": "了解"},
                ],
                [{
                    "name": "數學系應修科目表",
                    "url": "https://pdc.adm.ncu.edu.tw/example.pdf",
                    "text": "數學系 114 學年度入學新生必修課程。",
                }],
            )

        self.assertEqual((answer, error), ("課表建議", ""))
        client_factory.assert_called_once_with(api_key="test-key")
        request = client.models.generate_content.call_args.kwargs
        self.assertEqual(request["model"], "gemini-3.5-flash-lite")
        self.assertEqual(
            [message["role"] for message in request["contents"]],
            ["user", "model", "user"],
        )
        self.assertIn("程式設計", request["contents"][-1]["parts"][0]["text"])
        self.assertIn(
            "數學系 114 學年度入學新生必修課程",
            request["contents"][-1]["parts"][0]["text"],
        )

    def test_reports_missing_or_empty_secret(self):
        for secrets, expected in [
            ({}, "GEMINI_API_KEY"),
            ({"GEMINI_API_KEY": "  "}, "是空的"),
        ]:
            with self.subTest(secrets=secrets):
                with patch.object(app, "st", SimpleNamespace(secrets=secrets)):
                    answer, error = app.chat_schedule({}, "問題", [], [])
                self.assertEqual(answer, "")
                self.assertIn(expected, error)

    def test_reports_gemini_api_errors_without_exposing_credentials(self):
        fake_streamlit = SimpleNamespace(secrets={"GEMINI_API_KEY": "secret-value"})
        response = Mock()
        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.side_effect = APIError(
                503, {"message": "service unavailable"}
            )

            answer, error = app.chat_schedule({}, "問題", [], [])

        self.assertEqual(answer, "")
        self.assertIn("Gemini API 呼叫失敗", error)
        self.assertNotIn("secret-value", error)

    def test_reports_network_errors(self):
        fake_streamlit = SimpleNamespace(secrets={"GEMINI_API_KEY": "test-key"})
        with (
            patch.object(app, "st", fake_streamlit),
            patch("google.genai.Client") as client_factory,
        ):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.side_effect = HttpTransportError("offline")

            answer, error = app.chat_schedule({}, "問題", [], [])

        self.assertEqual(answer, "")
        self.assertIn("Gemini API 呼叫失敗", error)


if __name__ == "__main__":
    unittest.main()
