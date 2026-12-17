import json
import unittest
from unittest.mock import Mock, patch

import httpx

from backend.mathpix_pilot import MATHPIX_PDF_URL, TranscriptSession, transcribe
from backend.tests.test_gemini_extraction import pdf


class MathpixPilotTests(unittest.TestCase):
    def test_waits_for_completed_pdf_preserves_page_numbers_and_requests_cleanup(self):
        requests = []

        def respond(request):
            requests.append((request.method, str(request.url)))
            if request.method == "POST":
                self.assertIn(b"options_json", request.read())
                self.assertIn(json.dumps({"metadata": {"improve_mathpix": False}}).encode(), request.content)
                return httpx.Response(200, json={"pdf_id": "pilot_1"})
            if request.method == "DELETE":
                return httpx.Response(204)
            if request.url.path.endswith(".lines.json"):
                return httpx.Response(200, json={"pages": [
                    {"page": 2, "lines": [
                        {"text": "Question 11", "text_display": ""},
                        {"text": "squared", "text_display": r"\(x^2\)"},
                    ]},
                ]})
            return httpx.Response(200, json={"status": "split" if len(requests) == 2 else "completed"})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client, patch("backend.mathpix_pilot.sleep"):
            result = transcribe(client, pdf("pilot.pdf", pages=2), budget_seconds=10)

        self.assertEqual(result, {2: "Question 11\n" + r"\(x^2\)"})
        self.assertEqual(requests, [
            ("POST", MATHPIX_PDF_URL),
            ("GET", MATHPIX_PDF_URL + "/pilot_1"),
            ("GET", MATHPIX_PDF_URL + "/pilot_1"),
            ("GET", MATHPIX_PDF_URL + "/pilot_1.lines.json"),
            ("DELETE", MATHPIX_PDF_URL + "/pilot_1"),
        ])

    def test_pdf_windows_use_only_the_role_transcript_and_report_missing_pages(self):
        gemini = Mock()
        gemini.ask_transcript.return_value = {"entries": []}
        session = TranscriptSession(gemini, {4: "Question text"}, {5: "Answer text"})
        inputs = {"first_page": 4, "owned_pages": [4, 5]}

        result = session.ask("answer_scheme", {}, inputs, pdf("window.pdf", pages=2).data)

        gemini.ask_transcript.assert_called_once_with(
            "answer_scheme", inputs, [{"source_page": 5, "text": "Answer text"}], window_end=5,
        )
        self.assertEqual(result["_failed_ranges"], [(4, 4)])
