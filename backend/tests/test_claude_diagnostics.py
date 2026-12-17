import json
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from backend.claude import ClaudeError, ask_claude


class ClaudeDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict("os.environ", {
            "CLAUDE_MODEL": "test-model",
            "ANTHROPIC_API_KEY": "test-credential",
            "CLAUDE_MAX_TOKENS": "12288",
        })
        environment.start()
        self.addCleanup(environment.stop)

    def test_truncation_logs_metadata_without_question_or_answer_content(self):
        response = BytesIO(json.dumps({
            "stop_reason": "max_tokens",
            "content": [{"type": "text", "text": "private answer"}],
            "usage": {"input_tokens": 120, "output_tokens": 12288},
        }).encode())
        response.headers = {"request-id": "req_test"}
        with patch("backend.claude.urlopen", return_value=response) as request:
            with self.assertLogs("uvicorn.error.claude", level="WARNING") as logs:
                with self.assertRaises(ClaudeError):
                    ask_claude("methods", {}, {"questions": [{"question": "private question"}]})
        self.assertEqual(json.loads(request.call_args.args[0].data)["max_tokens"], 12288)
        record = logs.output[0]
        for field in ("stop_reason=max_tokens", "output_tokens=12288", "questions=1", "request_id=req_test"):
            self.assertIn(field, record)
        self.assertNotIn("private", record)
        self.assertNotIn("test-credential", record)

    def test_requests_16384_output_tokens_by_default(self):
        response = BytesIO(json.dumps({
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "{}"}],
        }).encode())
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-credential"}, clear=True):
            with patch("backend.claude.urlopen", return_value=response) as request:
                ask_claude("methods", {}, {"questions": []})
        self.assertEqual(json.loads(request.call_args.args[0].data)["max_tokens"], 16384)

    def test_http_error_is_distinguishable_from_truncated_output(self):
        rejected = HTTPError("https://example.invalid", 429, "rate limited", {}, None)
        with patch("backend.claude.urlopen", side_effect=rejected):
            with self.assertLogs("uvicorn.error.claude", level="WARNING") as logs:
                with self.assertRaises(ClaudeError) as failure:
                    ask_claude("methods", {}, {"questions": []})
        self.assertEqual(failure.exception.status, 429)
        self.assertIn("status=429 outcome=http_error stop_reason=None", logs.output[0])
