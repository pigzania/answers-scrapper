import io
import json
import unittest
from unittest.mock import Mock, patch

from backend.template_groups import TemplateClassificationError, add_template_groups, request_claude_templates


def question(qid, paper_id, **changes):
    return {
        "id": qid, "paper_id": paper_id, "subject": "Maths", "topic": "Vectors",
        "question": "Find the distance between point P and plane π.",
        "question_status": "readable", "answer_status": "missing", "logic_ids": ["distance"],
        **changes,
    }


def candidate(*ids):
    return {
        "question_ids": list(ids),
        "template": "Find the distance between [point] and [plane].",
    }


class TemplateGroupsTest(unittest.TestCase):
    def setUp(self):
        self.result = {
            "papers": [
                {"id": "p1", "status": "analysed"},
                {"id": "p2", "status": "analysed"},
                {"id": "copy", "status": "duplicate", "duplicate_of": "p1"},
            ],
            "questions": [
                question("q1", "p1"), question("q2", "p2"), question("q3", "p1"),
                question("duplicate", "copy"), question("unreadable", "p2", question_status="unreadable"),
                question("other_topic", "p2", topic="Statistics"),
            ],
            "logic_patterns": [{"id": "distance", "question_ids": ["q1", "q2", "q3"]}],
            "warnings": [],
        }

    def test_assigns_deterministic_ids_and_keeps_existing_method_links(self):
        classify = Mock(return_value={"groups": [candidate("q2", "q1")]})
        result = add_template_groups(self.result, classify)
        request = classify.call_args.args[0]
        self.assertEqual({q["id"] for q in request["questions"]}, {"q1", "q2", "q3"})
        self.assertEqual(result["logic_patterns"], self.result["logic_patterns"])
        self.assertNotIn("template_groups", self.result)
        group, = result["template_groups"]
        self.assertEqual(group["question_ids"], ["q1", "q2"])
        self.assertEqual(group["topic"], "Vectors")
        reordered = add_template_groups(self.result, lambda _: {"groups": [candidate("q1", "q2")]})
        self.assertEqual(reordered["template_groups"], result["template_groups"])

    def test_rejects_overlaps_unknown_ids_doubles_and_same_paper(self):
        proposals = [
            candidate("q1", "q2"), candidate("q2", "q3"), candidate("q1", "q3"),
            candidate("q1", "duplicate"), candidate("q2", "other_topic"),
            candidate("q1", "unreadable"), candidate("q1", "q1", "q2"),
        ]
        result = add_template_groups(self.result, lambda _: {"groups": proposals})
        self.assertEqual(result["template_groups"], [])

    def test_missing_visual_leaves_no_cross_paper_candidates(self):
        self.result["warnings"] = [{"code": "diagram_unavailable", "question_id": "q2"}]
        classify = Mock()
        self.assertEqual(add_template_groups(self.result, classify)["template_groups"], [])
        classify.assert_not_called()

    def test_unusable_provider_response_is_not_an_empty_result(self):
        with self.assertRaises(TemplateClassificationError):
            add_template_groups(self.result, lambda _: {"unexpected": []})

    def test_claude_request_embeds_prompt_and_structured_schema(self):
        reply = {
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": '{"groups": []}'}],
        }
        with patch.dict("os.environ", {"CLAUDE_MODEL": "test-model", "ANTHROPIC_API_KEY": "test-key"}):
            with patch("backend.claude.urlopen", return_value=io.BytesIO(json.dumps(reply).encode())) as send:
                self.assertEqual(request_claude_templates({"questions": []}), {"groups": []})
        request = send.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["output_config"]["format"]["type"], "json_schema")
        self.assertIn("same question wording and task", payload["system"])
        self.assertNotIn("test-key", request.data.decode())
