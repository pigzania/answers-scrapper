import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.analysis import classify_methods, method_catalogue
from backend.claude import ClaudeError
from backend.tests.test_app import FakeClaude, completed, create_app, submit


def questions(count):
    return [
        dict(
            id=f"Q{i}", paper_id=f"P{i // 16}", question_status="readable",
            question="Find the perpendicular distance.", stem=None, answer="Project along the normal.",
            answer_kind="worked_solution", evidence_incomplete=False, subject=None,
            topic=None, logic_ids=[], classification_status="unclassified",
        )
        for i in range(count)
    ]


def response(batch, *, canonical_id=None, name="Distance to a plane"):
    ids = [q["id"] for q in batch]
    return {
        "labels": [{"question_id": qid, "subject": "Mathematics", "topic": "Vectors"} for qid in ids],
        "methods": [{
            "name": name, "description": "Calculate a perpendicular distance.",
            "steps": ["Project onto the normal and take the magnitude."],
            "question_ids": ids, "canonical_id": canonical_id,
        }],
    }


class ClassificationBatchTests(unittest.TestCase):
    def test_method_catalogue_uses_verified_solution_steps(self):
        patterns = {
            "L1": dict(id="L1", name="Find perpendicular distance", description="Compute a distance.", steps=[]),
            "L2": dict(id="L2", name="Projection onto an axis", description="Use a projection.",
                       steps=["Project along the normal."]),
        }
        batch = questions(1)
        batch[0]["answer_status"] = "matched"
        self.assertEqual(method_catalogue(patterns, batch)[0]["id"], "L2")
        batch[0]["answer_status"] = "uncertain"
        self.assertEqual(method_catalogue(patterns, batch)[0]["id"], "L1")

    def test_188_question_run_uses_small_requests_and_reuses_confirmed_method(self):
        evidence = questions(188)
        sizes = []

        def classify(task, _, inputs):
            self.assertEqual(task, "methods")
            batch = inputs["questions"]
            catalogue = inputs["canonical_methods"]
            sizes.append(len(batch))
            if catalogue:
                self.assertEqual(catalogue[0]["id"], "L1")
                return response(batch, canonical_id="L1", name="Project onto the plane normal")
            return response(batch)

        patterns = classify_methods(evidence, classify)
        self.assertEqual(sizes, [16] * 11 + [12])
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0]["frequency"], 188)
        self.assertEqual(patterns[0]["distinct_paper_count"], 12)
        self.assertTrue(all(q["logic_ids"] == ["L1"] for q in evidence))

    def test_failed_batch_reuses_its_evidence_without_replaying_a_successful_batch(self):
        evidence = questions(33)
        calls = []

        def classify(_, __, inputs):
            batch = inputs["questions"]
            first = batch[0]["id"]
            calls.append(first)
            if first == "Q16" and calls.count(first) == 1:
                raise ClaudeError("truncated")
            return response(batch)

        failed = set()
        patterns = classify_methods(evidence, classify, failed=failed)
        self.assertEqual(calls, ["Q0", "Q16", "Q32", "Q16"])
        self.assertEqual(failed, set())
        self.assertEqual(patterns[0]["frequency"], 33)

    def test_oversized_record_and_failed_batch_preserve_other_results(self):
        evidence = questions(33)
        evidence[-1]["question"] = "x" * (25 * 1024)
        calls = []

        def classify(_, __, inputs):
            first = inputs["questions"][0]["id"]
            calls.append(first)
            if first == "Q16":
                return response([{"id": "external-question"}])
            return response(inputs["questions"])

        failed = set()
        patterns = classify_methods(evidence, classify, failed=failed)
        self.assertEqual(calls, ["Q0", "Q16", "Q16"])
        self.assertEqual(failed, {f"Q{i}" for i in range(16, 33)})
        self.assertEqual(patterns[0]["frequency"], 16)
        self.assertEqual(evidence[17]["classification_status"], "uncertain")

    def test_rate_limit_resumes_from_the_pending_batch(self):
        evidence, calls = questions(17), []

        def classify(_, __, inputs):
            first = inputs["questions"][0]["id"]
            calls.append(first)
            if first == "Q16" and calls.count(first) == 1:
                raise ClaudeError("Rate limited", status=429, retry_after=12)
            return response(inputs["questions"])

        with patch("backend.analysis.sleep") as backoff:
            result = classify_methods(evidence, classify)
        backoff.assert_called_once_with(12)
        self.assertEqual(calls, ["Q0", "Q16", "Q16"])
        self.assertEqual(result[0]["frequency"], 17)

    def test_upload_worker_keeps_partial_methods_without_reextracting(self):
        class OneFailedBatch(FakeClaude):
            def __call__(self, task, schema, inputs, document=None, *, timeout):
                if task == "methods" and inputs["questions"][0]["id"] == "P2-Q1":
                    self.tasks.append("failed_methods")
                    raise ClaudeError("Truncated.")
                return super().__call__(task, schema, inputs, document, timeout=timeout)

        fixture = OneFailedBatch()
        with patch("backend.analysis.METHOD_BATCH_COUNT", 1):
            with TestClient(create_app(ask=fixture)) as client:
                upload = submit(client)
                self.assertEqual(upload.status_code, 202)
                state = completed(client, upload.json()).json()
        self.assertEqual(state["status"], "completed")
        self.assertEqual(fixture.tasks.count("claude_extract_questions"), 2)
        self.assertEqual(fixture.tasks.count("claude_extract_answers"), 2)
        self.assertEqual(fixture.tasks.count("failed_methods"), 2)
        result = state["result"]
        self.assertEqual(result["logic_patterns"][0]["frequency"], 1)
        self.assertEqual(result["questions"][1]["answer"], "5² = 25")
        self.assertIn("classification_partial", {w["code"] for w in result["warnings"]})
