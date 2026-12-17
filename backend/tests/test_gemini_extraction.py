import json
import os
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from google import genai
from google.genai import errors, types
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.analysis import Pair, Pdf, classify_methods
from backend.app import create_app
from backend.gemini_extraction import GeminiConfigurationError, extract_pair
from backend.tests.test_app import completed


STEM = "A tank fills at a steady rate. Use the data table and graph."
QUESTION = (
    r"Find the slope \(m=\frac{\Delta y}{\Delta x}\)."
    "\n\n| Time (min) | Volume (L) |\n| --- | --- |\n| 1 | 4 |\n| 2 | 8 |"
    "\n\nGraph: time on the horizontal axis, volume on the vertical axis."
)
ANSWER = r"Award 1 mark for \((8-4)/(2-1)\), 1 mark for \(4\,\mathrm{L/min}\)."
META = dict(school="Demo School", year=2025, paper_code="MAT", paper_number=1)


def pdf(filename, *, pages=1, visual=True, native_text=False):
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=595, height=842)
        if visual:
            # A vector graph and table outline exercise preservation of PDF page evidence.
            stream = DecodedStreamObject()
            stream.set_data(b"72 720 m 72 760 l 120 760 l S 72 640 110 60 re S")
            page[NameObject("/Contents")] = stream
        if native_text:
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            })
            stream = DecodedStreamObject()
            stream.set_data(
                b"BT /F1 11 Tf 30 760 Td (1. Explain how soil moisture influences plant growth "
                b"and give an example to support your explanation.) Tj ET"
            )
            page[NameObject("/Contents")] = stream
    output = BytesIO()
    writer.write(output)
    return Pdf(filename, output.getvalue(), pages)


def part(number="1(a)(i)", *, pages=(2,), incomplete=False, wording=QUESTION):
    return dict(
        section="A", question_number=number, stem=STEM, question=wording,
        marks=2, source_pages=list(pages), stem_source_pages=[1],
        evidence_incomplete=incomplete,
    )


def question_result(*parts):
    return {**META, "education_level": "Secondary", "parts": list(parts)}


def scheme_result(**overrides):
    entry = dict(
        section="A", covered_numbers=["1(a)(i)"], anchor_text="Find the slope",
        answer=ANSWER, answer_kind="rubric", source_pages=[1], unreadable=False,
    )
    return {**META, "entries": [{**entry, **overrides}]}


def matching(question_id="exam-Q1", ids=("S1",), status="matched"):
    return {"matches": [dict(question_id=question_id, answer_ids=list(ids), status=status)]}


def response_body(payload):
    return {
        "candidates": [{
            "finishReason": "STOP",
            "content": {"parts": [{"text": json.dumps(payload)}], "role": "model"},
        }],
        "usageMetadata": {
            "promptTokenCount": 120, "candidatesTokenCount": 30, "thoughtsTokenCount": 10,
        },
    }


class FakeGemini:
    def __init__(self, *answers):
        self.models = SimpleNamespace(generate_content=self.generate)
        self.responses = iter(answers)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        payload = next(self.responses)
        if isinstance(payload, Exception):
            raise payload
        if isinstance(payload, types.GenerateContentResponse):
            return payload
        return types.GenerateContentResponse.model_validate(response_body(payload))


class GeminiExtractionTests(unittest.TestCase):
    def setUp(self):
        self.paper = pdf("paper.pdf", pages=2)
        self.scheme = pdf("rubric.pdf")

    def test_pair_preserves_extracted_evidence_and_classifier_input(self):
        client = FakeGemini(
            question_result(part(), part("1(a)(ii)", incomplete=True, wording="Explain the plotted trend.")),
            scheme_result(),
            {"status": "compatible", "question_ids": ["exam-Q1"], "answer_ids": ["S1"]},
            matching(),
        )
        result = extract_pair(Pair("exam", self.paper, self.scheme), client=client, usd_per_million=(1, 2))
        first, second = result["questions"]
        self.assertEqual(result["paper"]["filename"], "paper.pdf")
        self.assertEqual(result["paper"]["answer_scheme_filename"], "rubric.pdf")
        self.assertEqual(
            (first["question_number"], first["question"], first["stem"], first["marks"]),
            ("1(a)(i)", QUESTION, STEM, 2),
        )
        self.assertEqual(first["source_pages"], [2])
        self.assertEqual(first["stem_source_pages"], [1])
        self.assertEqual((first["answer"], first["answer_status"], first["answer_kind"]), (ANSWER, "matched", "rubric"))
        self.assertEqual(first["answer_source_pages"], [1])
        self.assertEqual((second["question_number"], second["answer_status"]), ("1(a)(ii)", "missing"))
        self.assertIn("incomplete_evidence", [w["code"] for w in result["warnings"]])
        self.assertEqual(first["logic_ids"], [])
        self.assertIsNone(first["subject"])
        self.assertEqual(result["usage"]["estimated_cost_usd"], 0.0008)
        self.assertEqual(result["usage"]["input_tokens"], 480)
        self.assertGreaterEqual(result["usage"]["seconds"], 0)
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertTrue(all(len(call["contents"]) == 1 for call in client.calls[2:]))

        def classify(task, schema, evidence):
            self.assertEqual(task, "methods")
            self.assertEqual(evidence["questions"][0]["answer"], ANSWER)
            return {
                "labels": [
                    {"question_id": first["id"], "subject": "Math", "topic": "Rates"},
                    {"question_id": second["id"], "subject": None, "topic": None},
                ],
                "methods": [{"name": "Slope", "description": "Rate of change",
                             "steps": ["Divide the differences"], "question_ids": [first["id"]]}],
            }

        self.assertEqual(classify_methods(result["questions"], classify)[0]["frequency"], 1)

    def test_combined_sends_each_window_once_and_preserves_answer_page(self):
        client = FakeGemini(
            {"questions": question_result(part(pages=(1,))),
             "answer_scheme": scheme_result(source_pages=[2])},
            {"status": "uncertain", "question_ids": [], "answer_ids": []},
            matching(),
        )
        result = extract_pair(Pair("exam", self.paper, None, True), client=client)
        self.assertEqual(result["paper"]["answer_scheme_filename"], "paper.pdf")
        self.assertEqual(result["questions"][0]["answer_source_page"], 2)
        self.assertEqual(sum(len(call["contents"]) == 2 for call in client.calls), 1)

    def test_rejects_invalid_schema_and_impossible_page_references(self):
        cases = [question_result(part(pages=(3,))), question_result({**part(), "marks": "2"})]
        for invalid in cases:
            with self.subTest(invalid=invalid):
                result = extract_pair(Pair("exam", pdf("single.pdf"), None), client=FakeGemini(invalid))
                self.assertEqual(result["questions"], [])
                self.assertEqual(result["paper"]["status"], "failed")
                self.assertEqual(result["warnings"][0]["code"], "extraction_unavailable")

    def test_invalid_window_recovers_one_half_and_reports_only_the_failed_pages(self):
        invalid = question_result(part(pages=(99,)))
        gemini = FakeGemini(invalid, question_result(part(pages=(1,))), invalid)
        result = extract_pair(Pair("exam", pdf("window.pdf", pages=4), None), client=gemini)
        self.assertEqual([q["source_pages"] for q in result["questions"]], [[1]])
        self.assertEqual([w["message"] for w in result["warnings"] if w["code"] == "extraction_unavailable"],
                         ["Question paper pages 3–4 could not be extracted."])
        self.assertEqual(
            [json.loads(call["contents"][0].text)["owned_pages"] for call in gemini.calls],
            [[1, 4], [1, 2], [3, 4]],
        )

    def test_truncated_window_recovers_both_halves_without_double_counting_overlap(self):
        payload = response_body(question_result())
        payload["candidates"][0]["finishReason"] = "MAX_TOKENS"
        first = part(pages=(1,))
        second = part("2(a)", pages=(3,))
        gemini = FakeGemini(
            types.GenerateContentResponse.model_validate(payload),
            question_result(first),
            question_result(
                {**first, "source_pages": [2], "stem_source_pages": [2]},
                {**second, "stem_source_pages": [2]},
            ),
        )
        result = extract_pair(Pair("exam", pdf("window.pdf", pages=4), None), client=gemini)
        self.assertEqual([q["question_number"] for q in result["questions"]], ["1(a)(i)", "2(a)"])
        self.assertNotIn("extraction_unavailable", [w["code"] for w in result["warnings"]])

    def test_disjoint_extracted_numbering_leaves_matching_identifiers_unverified(self):
        client = FakeGemini(
            question_result(part("11")),
            scheme_result(),
        )
        result = extract_pair(Pair("exam", self.paper, self.scheme), client=client)
        self.assertEqual(result["paper"]["answer_scheme_status"], "unverified")
        self.assertEqual(result["questions"][0]["answer_status"], "missing")
        self.assertEqual(len(client.calls), 2)
        self.assertIn("do not overlap", result["warnings"][-1]["message"])

    def test_scheme_mismatch_and_unknown_answer_ids_withhold_evidence(self):
        mismatch = FakeGemini(question_result(part()), {**scheme_result(), "paper_code": "OTHER"})
        result = extract_pair(Pair("exam", self.paper, self.scheme), client=mismatch)
        self.assertEqual(result["paper"]["answer_scheme_status"], "mismatched")
        self.assertEqual(result["questions"][0]["answer_status"], "mismatched")
        self.assertIsNone(result["questions"][0]["answer"])
        unexpected_id = FakeGemini(
            question_result(part()), scheme_result(),
            {"status": "uncertain", "question_ids": [], "answer_ids": []},
            matching(ids=("S9",)),
        )
        result = extract_pair(Pair("exam", self.paper, self.scheme), client=unexpected_id)
        self.assertEqual(result["questions"][0]["answer_status"], "uncertain")
        self.assertIsNone(result["questions"][0]["answer"])

    def test_scanned_or_diagram_pages_keep_visual_input_even_in_local_mode(self):
        for visual in (True, False):
            with self.subTest(visual=visual):
                client = FakeGemini(question_result(part(pages=(1,))))
                result = extract_pair(
                    Pair("exam", pdf("page.pdf", visual=visual), None),
                    client=client, prefer_local_text=True,
                )
                self.assertEqual(client.calls[0]["contents"][1].inline_data.mime_type, "application/pdf")
                self.assertEqual(result["questions"][0]["answer_status"], "missing")

    def test_local_text_falls_back_to_pdf_if_evidence_is_incomplete(self):
        client = FakeGemini(question_result(part(incomplete=True)), question_result(part()))
        with patch("backend.gemini_extraction._local_pages", return_value=[{"source_page": 1, "text": STEM}]):
            result = extract_pair(Pair("exam", self.paper, None), client=client, prefer_local_text=True)
        self.assertEqual(len(client.calls[0]["contents"]), 1)
        self.assertEqual(len(client.calls[1]["contents"]), 2)
        self.assertEqual(result["questions"][0]["question"], QUESTION)

    def test_opt_in_local_text_sends_numbered_text_without_the_pdf(self):
        client = FakeGemini(question_result(part(pages=(1,))))
        extract_pair(
            Pair("exam", pdf("plain.pdf", visual=False, native_text=True), None),
            client=client, prefer_local_text=True,
        )
        sent = client.calls[0]["contents"]
        self.assertEqual(len(sent), 1)
        page, = json.loads(sent[0].text)["native_text_pages"]
        self.assertEqual(page["source_page"], 1)
        self.assertIn("soil moisture", page["text"])

    def test_later_windows_use_original_source_pages_and_ignore_overlap_duplicates(self):
        client = FakeGemini(
            question_result(part(pages=(8,))),
            question_result(
                {**part(pages=(8,)), "stem_source_pages": [8]},
                {**part("2(a)", pages=(9, 10)), "stem_source_pages": [8]},
            ),
        )
        result = extract_pair(Pair("exam", pdf("long.pdf", pages=10), None), client=client)
        self.assertEqual([q["source_pages"] for q in result["questions"]], [[8], [9, 10]])
        self.assertEqual(result["questions"][1]["stem_source_pages"], [8])

    def test_retry_is_bounded_and_failed_usage_is_marked_incomplete(self):
        unavailable = errors.ServerError(503, {"error": {"message": "provider details"}})
        client = FakeGemini(unavailable, question_result(part()))
        with patch("backend.gemini_extraction.sleep"):
            result = extract_pair(Pair("exam", self.paper, None), client=client, usd_per_million=(1, 2))
        self.assertEqual(len(client.calls), 2)
        self.assertFalse(result["usage"]["complete"])
        self.assertIsNone(result["usage"]["estimated_cost_usd"])
        self.assertNotIn("provider details", json.dumps(result))

    def test_invalid_pdf_never_reaches_provider_and_auth_errors_are_reported(self):
        client = FakeGemini()
        with self.assertRaises(ValueError):
            extract_pair(Pair("exam", Pdf("bad.pdf", b"invalid", 1), None), client=client)
        self.assertEqual(client.calls, [])
        client = FakeGemini(errors.ClientError(403, {"error": {"message": "private"}}))
        with self.assertRaisesRegex(GeminiConfigurationError, "server key or model"):
            extract_pair(Pair("exam", self.paper, None), client=client)

    def test_official_sdk_serializes_pdf_and_structured_schema(self):
        def handler(request):
            body = json.loads(request.content)
            parts = body["contents"][0]["parts"]
            pdf_part = parts[1]["inlineData"]
            self.assertEqual(pdf_part.get("mimeType") or pdf_part.get("mime_type"), "application/pdf")
            config = body["generationConfig"]
            self.assertEqual(config["responseMimeType"], "application/json")
            self.assertIn("source_pages", config["responseJsonSchema"]["properties"]["parts"]["items"]["properties"])
            return httpx.Response(200, json=response_body(question_result(part())))

        options = types.HttpOptions(client_args={"transport": httpx.MockTransport(handler)})
        with genai.Client(api_key="unit-test-key", vertexai=False, http_options=options) as client:
            result = extract_pair(Pair("exam", self.paper, None), client=client)
        self.assertEqual(result["questions"][0]["source_page"], 2)


class ClaudeOnlyUploadTests(unittest.TestCase):
    def submit(self, client):
        paper, sheet = pdf("q.pdf", pages=2), pdf("a.pdf")
        second_paper, second_sheet = pdf("q2.pdf", pages=3), pdf("a2.pdf", pages=2)
        manifest = {"papers": [
            {"id": "exam", "paper_field": "paper", "answer_scheme_field": "sheet"},
            {"id": "copy", "paper_field": "copy", "answer_scheme_field": None},
            {"id": "exam2", "paper_field": "paper2", "answer_scheme_field": "sheet2"},
        ]}
        return client.post(
            "/api/v1/analyses",
            files={
                "paper": (paper.filename, paper.data, "application/pdf"),
                "sheet": (sheet.filename, sheet.data, "application/pdf"),
                "copy": ("copy.pdf", paper.data, "application/pdf"),
                "paper2": (second_paper.filename, second_paper.data, "application/pdf"),
                "sheet2": (second_sheet.filename, second_sheet.data, "application/pdf"),
            },
            data={"manifest": json.dumps(manifest)},
        )

    def claude_pdf_response(self, task, evidence, document):
        self.assertIsNotNone(document)
        target = evidence["target_pdf_page"]
        positions = PdfReader(BytesIO(document)).pages
        self.assertEqual(len(positions), evidence["target_position"])
        metadata = {key: META[key] for key in ("school", "year", "paper_number")}
        if task == "claude_extract_questions":
            parts = [part()] if target == 2 else []
            return dict(metadata, parts=parts, page_audit={
                "kind": "assessment_content" if parts else "no_assessment_content",
                "visible_labels": [row["question_number"] for row in parts],
            })
        entries = scheme_result()["entries"] if target == 1 else []
        return dict(metadata, entries=entries, page_audit={
            "kind": "assessment_content" if entries else "no_assessment_content",
            "visible_labels": [label for row in entries for label in row["covered_numbers"]],
        })

    def test_upload_uses_claude_with_no_gemini_key(self):
        reasoning_tasks = []
        extraction_tasks = []

        def claude(task, schema, evidence, document=None, *, timeout):
            if task in {"claude_extract_questions", "claude_extract_answers"}:
                self.assertFalse({"education_level", "paper_code"} & set(schema["properties"]))
                extraction_tasks.append(task)
                return self.claude_pdf_response(task, evidence, document)
            self.assertIsNone(document)
            reasoning_tasks.append(task)
            if task == "pairing":
                return {"status": "compatible", "question_ids": [evidence["questions"][0]["id"]],
                        "answer_ids": ["S1"]}
            if task == "matching":
                return matching(evidence["parts"][0]["question_id"])
            if task == "methods":
                ids = ["exam-Q1", "exam2-Q1"]
                self.assertEqual([q["id"] for q in evidence["questions"]], ids)
                for question in evidence["questions"]:
                    self.assertEqual(question["question"], QUESTION)
                    self.assertEqual(question["answer"], ANSWER)
                return {
                    "labels": [{"question_id": qid, "subject": "Math", "topic": "Rates"} for qid in ids],
                    "methods": [{"name": "Slope", "description": "Find the rate.",
                                 "steps": ["Divide the differences."], "question_ids": ids}],
                }
            self.assertEqual(task, "template_groups")
            self.assertEqual([q["id"] for q in evidence["questions"]], ["exam-Q1", "exam2-Q1"])
            return {"groups": []}

        with (
            patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-claude-key"}, clear=True),
            TestClient(create_app(ask=claude)) as client,
        ):
            self.assertEqual(client.get("/api/v1/health").status_code, 200)
            response = self.submit(client)
            self.assertEqual(response.status_code, 202, response.text)
            state = completed(client, response.json()).json()

        self.assertEqual(state["status"], "completed", state)
        self.assertEqual(state["result"]["questions"][0]["answer"], ANSWER)
        self.assertEqual(state["result"]["logic_patterns"][0]["frequency"], 2)
        self.assertEqual(state["result"]["papers"][1]["duplicate_of"], "exam")
        self.assertNotIn("usage", state["result"])
        self.assertNotIn("vectors", state["result"])
        self.assertEqual(reasoning_tasks, ["pairing", "matching", "pairing", "matching", "methods", "template_groups"])
        self.assertEqual(set(extraction_tasks), {"claude_extract_questions", "claude_extract_answers"})
        self.assertTrue(all(p["school"] == "Demo School" for p in state["result"]["papers"] if p["status"] == "analysed"))
        self.assertTrue(all("education_level" not in p for p in state["result"]["papers"]))
