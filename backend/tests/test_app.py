import json
import time
import unittest
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

from backend.analysis import Pdf, page_windows, pairing_status
from backend.app import create_app as make_app
from backend.claude import ClaudeError


def make_pdf(title, pages=1):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    writer.add_metadata({"/Title": title})
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class FakeClaude:
    def __init__(self, fail_templates=False, mismatch=False, missing_entries=False, wrong_paper_number=False):
        self.fail_templates = fail_templates
        self.mismatch = mismatch
        self.missing_entries = missing_entries
        self.wrong_paper_number = wrong_paper_number
        self.tasks = []
        self.document_modes = []

    def __call__(self, task, schema, inputs, document=None, *, timeout):
        self.tasks.append(task)
        if not 0 < timeout <= 90:
            raise AssertionError("Unexpected provider timeout")
        if task in {"questions", "answer_scheme"}:
            name = PdfReader(BytesIO(document)).metadata.title
            self.document_modes.append((name, task, inputs["document_mode"]))
            if task == "questions":
                if name.startswith("paper-") and name[6:].isdigit():
                    value = int(name[6:])
                else:
                    value = 3 if name == "paper-a" else 5
                return {
                    "school": "Demo School", "year": 2025, "education_level": "H2",
                    "paper_number": 1,
                    "parts": [{
                        "section": "A", "question_number": "1(a)", "stem": None,
                        "question": f"Find the area of a square with side length {value}.",
                        "marks": 1, "source_pages": [1], "stem_source_pages": [], "evidence_incomplete": False,
                    }],
                }
            if name.startswith("key-") and name[4:].isdigit():
                value = int(name[4:])
                answer = f"{value}² = {value ** 2}"
            else:
                answer = "3² = 9" if name == "key-a" else "5² = 25"
            if self.missing_entries:
                return {"entries": []}
            return {"school": "Demo School", "paper_number": 2 if self.wrong_paper_number else 1, "entries": [{
                "section": "A", "covered_numbers": ["Question 1(a)"], "anchor_text": None,
                "answer": answer,
                "answer_kind": "worked_solution", "source_pages": [2 if name == "combined" else 1], "unreadable": False,
            }]}
        if task == "pairing":
            return {
                "status": "mismatched" if self.mismatch else "compatible",
                "question_ids": [inputs["questions"][0]["id"]],
                "answer_ids": [inputs["answers"][0]["id"]],
            }
        if task == "matching":
            return {"matches": [{
                "question_id": item["question_id"], "answer_ids": [item["candidates"][0]["id"]],
                "status": "matched",
            } for item in inputs["parts"]]}
        ids = [row["id"] for row in inputs["questions"]]
        if task == "methods":
            return {
                "labels": [{"question_id": qid, "subject": "Mathematics", "topic": "Geometry"} for qid in ids],
                "methods": [{
                    "name": "Area of a square", "description": "Square the side length.",
                    "steps": ["Square the side length"], "question_ids": ids,
                }],
            }
        if task == "template_groups":
            if self.fail_templates:
                raise ClaudeError("Rate limited")
            return {"groups": [{"question_ids": ids, "template": "Find the area of a square with side length [length]."}]}
        raise AssertionError(f"Unexpected task {task}")


def create_app(ask=None, ready=lambda: True):
    """Use the existing pipeline fixture for both task handlers."""
    fixture = FakeClaude() if ask is None else ask

    @contextmanager
    def extraction_session(*, budget_seconds):
        def ask_for_evidence(task, schema, inputs, document):
            return fixture(task, schema, inputs, document, timeout=min(90, budget_seconds))

        yield SimpleNamespace(ask=ask_for_evidence)

    return make_app(
        ask=fixture, ready=ready, extraction_session=extraction_session,
        extraction_ready=lambda: True,
    )


def submit(client, include_duplicate=True):
    files = {
        "paper_0": ("a.pdf", make_pdf("paper-a"), "application/pdf"),
        "scheme_0": ("a-key.pdf", make_pdf("key-a"), "application/pdf"),
        "paper_1": ("b.pdf", make_pdf("paper-b"), "application/pdf"),
        "scheme_1": ("b-key.pdf", make_pdf("key-b"), "application/pdf"),
    }
    rows = [
        {"id": "P1", "paper_field": "paper_0", "answer_scheme_field": "scheme_0"},
        {"id": "P2", "paper_field": "paper_1", "answer_scheme_field": "scheme_1"},
    ]
    if include_duplicate:
        files["paper_2"] = ("copy.pdf", files["paper_0"][1], "application/pdf")
        rows.append({"id": "P3", "paper_field": "paper_2", "answer_scheme_field": None})
    return client.post("/api/v1/analyses", files=files, data={"manifest": json.dumps({"papers": rows})})


def completed(client, job):
    path = f"/api/v1/analyses/{job['analysis_id']}"
    headers = {"Authorization": f"Bearer {job['access_token']}"}
    for _ in range(150):
        result = client.get(path, headers=headers)
        if result.json()["status"] in {"completed", "failed"}:
            return result
        time.sleep(0.02)
    raise AssertionError("Analysis did not finish")


class UploadServiceTest(unittest.TestCase):
    def test_rejects_more_than_twelve_papers_even_without_answer_sheets(self):
        pdf = make_pdf("paper")
        rows = [dict(id=f"P{i}", paper_field=f"paper_{i}", answer_scheme_field=None)
                for i in range(13)]
        files = {row["paper_field"]: ("paper.pdf", pdf, "application/pdf") for row in rows}
        with TestClient(create_app(ready=lambda: True)) as client:
            response = client.post("/api/v1/analyses", files=files,
                                   data={"manifest": json.dumps({"papers": rows})})
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "invalid_manifest")

    def test_maximum_pairs_keep_their_sheets_when_parts_arrive_in_reverse_order(self):
        files = {}
        rows = []
        # The sheet field names and multipart positions intentionally differ
        # from the paper positions. Only the submitted manifest links them.
        for i in range(1, 13):
            paper_field = f"paper_{i}"
            sheet_field = f"sheet_{13 - i}"
            rows.append(dict(id=f"P{i}", paper_field=paper_field, answer_scheme_field=sheet_field))
            files[paper_field] = (f"paper-{i}.pdf", make_pdf(f"paper-{i}"), "application/pdf")
            files[sheet_field] = (f"key-{i}.pdf", make_pdf(f"key-{i}"), "application/pdf")
        with TestClient(create_app(ask=FakeClaude(), ready=lambda: True)) as client:
            start = client.post("/api/v1/analyses", files=dict(reversed(list(files.items()))),
                                data={"manifest": json.dumps({"papers": rows})})
            self.assertEqual(start.status_code, 202, start.text)
            response = completed(client, start.json()).json()
        self.assertEqual(response["status"], "completed", response)
        result = response["result"]
        self.assertEqual([p["answer_scheme_filename"] for p in result["papers"]],
                         [f"key-{i}.pdf" for i in range(1, 13)])
        self.assertEqual([(q["paper_id"], q["answer"]) for q in result["questions"]],
                         [(f"P{i}", f"{i}² = {i ** 2}") for i in range(1, 13)])

    def test_paired_upload_to_completed_result_and_access_token(self):
        fake = FakeClaude()
        with TestClient(create_app(ask=fake, ready=lambda: True)) as client:
            start = submit(client)
            self.assertEqual(start.status_code, 202, start.text)
            job = start.json()
            path = f"/api/v1/analyses/{job['analysis_id']}"
            self.assertEqual(client.get(path).status_code, 401)
            self.assertEqual(client.get(path, headers={"Authorization": "Bearer another-student"}).status_code, 404)
            response = completed(client, job)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json()["status"], "completed", response.text)
        result = response.json()["result"]
        self.assertEqual([q["answer"] for q in result["questions"]], ["3² = 9", "5² = 25"])
        self.assertEqual([q["answer_source_pages"] for q in result["questions"]], [[1], [1]])
        self.assertEqual(result["papers"][2]["duplicate_of"], "P1")
        self.assertEqual(result["logic_patterns"][0]["frequency"], 2)
        self.assertEqual(result["template_groups"][0]["question_ids"], ["P1-Q1", "P2-Q1"])
        self.assertEqual(fake.tasks, [
            "questions", "answer_scheme", "questions", "answer_scheme",
            "pairing", "matching", "pairing", "matching", "methods", "template_groups",
        ])

    def test_combined_pdf_preserves_distinct_source_pages_and_uploads_once(self):
        files = {"paper": ("combined.pdf", make_pdf("combined", 2), "application/pdf")}
        rows = [dict(id="P1", paper_field="paper", answer_scheme_field=None, answers_in_paper=True)]
        fake = FakeClaude()
        with TestClient(create_app(ask=fake, ready=lambda: True)) as client:
            response = client.post("/api/v1/analyses", files=files,
                                   data={"manifest": json.dumps({"papers": rows})})
            self.assertEqual(response.status_code, 202, response.text)
            result = completed(client, response.json()).json()["result"]
        self.assertEqual(fake.document_modes, [
            ("combined", "questions", "combined"), ("combined", "answer_scheme", "combined"),
        ])
        self.assertEqual(result["papers"][0]["answer_scheme_filename"], "combined.pdf")
        self.assertEqual(result["papers"][0]["answer_scheme_status"], "matched")
        question, = result["questions"]
        self.assertEqual(question["source_pages"], [1])
        self.assertEqual(question["answer_source_pages"], [2])

    def test_rejects_combined_mode_with_a_separate_sheet(self):
        pdf = make_pdf("exam")
        files = {name: (f"{name}.pdf", pdf, "application/pdf") for name in ("paper", "key")}
        rows = [dict(id="P1", paper_field="paper", answer_scheme_field="key", answers_in_paper=True)]
        with TestClient(create_app(ready=lambda: True)) as client:
            response = client.post("/api/v1/analyses", files=files,
                                   data={"manifest": json.dumps({"papers": rows})})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["paper_id"], "P1")

    def test_mismatched_sheets_are_reported_and_never_used(self):
        for fake in (FakeClaude(mismatch=True), FakeClaude(wrong_paper_number=True)):
            with self.subTest(model_finds_mismatch=fake.mismatch):
                with TestClient(create_app(ask=fake, ready=lambda: True)) as client:
                    response = completed(client, submit(client, include_duplicate=False).json()).json()
                self.assertEqual(response["status"], "completed")
                result = response["result"]
                self.assertEqual([p["answer_scheme_status"] for p in result["papers"]], ["mismatched"] * 2)
                self.assertEqual([(q["answer_status"], q["answer"]) for q in result["questions"]],
                                 [("mismatched", None)] * 2)
                self.assertEqual({w["paper_id"] for w in result["warnings"] if w["code"] == "mismatched_scheme"},
                                 {"P1", "P2"})
                self.assertNotIn("matching", fake.tasks)

    def test_missing_entries_are_not_reported_as_a_wrong_sheet(self):
        with TestClient(create_app(ask=FakeClaude(missing_entries=True), ready=lambda: True)) as client:
            response = completed(client, submit(client, include_duplicate=False).json()).json()
        result = response["result"]
        self.assertEqual([p["answer_scheme_status"] for p in result["papers"]], ["unverified"] * 2)
        self.assertFalse(any(w["code"] == "mismatched_scheme" for w in result["warnings"]))

    def test_single_conflict_in_multi_part_sample_leaves_sheet_for_entry_review(self):
        questions = [
            dict(id=f"Q{i}", question_status="readable", evidence_incomplete=False,
                 section="A", question_number=str(i), question="Find x.", stem=None)
            for i in range(1, 3)
        ]
        entries = [
            dict(section="A", covered_numbers=[str(i)], anchor_text=None, answer="x = 1", unreadable=False)
            for i in range(1, 3)
        ]
        verdict = pairing_status(questions, entries, {}, {}, lambda *_: {
            "status": "mismatched", "question_ids": ["Q1"], "answer_ids": ["S1"],
        })
        self.assertEqual(verdict, "uncertain")

    def test_keeps_confirmed_answers_when_only_one_entry_conflicts(self):
        class OneConflictingEntry(FakeClaude):
            def __call__(self, task, schema, inputs, document=None, *, timeout):
                result = super().__call__(task, schema, inputs, document, timeout=timeout)
                if task == "questions":
                    result["parts"].append({**result["parts"][0], "question_number": "2(a)"})
                if task == "answer_scheme":
                    result["entries"].append({
                        **result["entries"][0], "covered_numbers": ["2(a)"], "answer": "Unrelated answer."
                    })
                if task == "matching":
                    result["matches"][1].update(status="mismatched", answer_ids=[])
                return result

        with TestClient(create_app(ask=OneConflictingEntry(), ready=lambda: True)) as client:
            response = completed(client, submit(client, include_duplicate=False).json()).json()
        result = response["result"]
        self.assertEqual([q["answer"] for q in result["questions"]], ["3² = 9", None, "5² = 25", None])
        self.assertEqual([q["answer_status"] for q in result["questions"]], ["matched", "mismatched"] * 2)
        self.assertEqual(
            {w["paper_id"] for w in result["warnings"] if w["code"] == "partially_mismatched_scheme"},
            {"P1", "P2"},
        )

    def test_provider_failure_keeps_completed_core_analysis(self):
        with TestClient(create_app(ask=FakeClaude(fail_templates=True), ready=lambda: True)) as client:
            response = completed(client, submit(client).json()).json()
        self.assertEqual(response["status"], "completed")
        result = response["result"]
        self.assertNotIn("template_groups", result)
        self.assertTrue(any(w["code"] == "templates_unavailable" for w in result["warnings"]))

    def test_requires_configuration_and_rejects_manifest_credentials(self):
        with TestClient(create_app(ready=lambda: False)) as client:
            self.assertEqual(client.get("/api/v1/health").status_code, 503)
            self.assertEqual(submit(client).status_code, 503)
        with TestClient(create_app(ready=lambda: True)) as client:
            invalid = {"papers": [], "model_id": "browser-selected"}
            response = client.post("/api/v1/analyses", data={"manifest": json.dumps(invalid)},
                                   files={"paper_0": ("a.pdf", make_pdf("a"), "application/pdf")})
            self.assertEqual(response.status_code, 400)

    def test_provider_authentication_failure_is_reported_without_provider_details(self):
        def rejected_key(*_args, **_kwargs):
            raise ClaudeError("Private provider response", status=401)

        with TestClient(create_app(ask=rejected_key, ready=lambda: True)) as client:
            response = completed(client, submit(client).json()).json()
        self.assertEqual(response["status"], "failed")
        self.assertEqual(response["error"]["code"], "claude_credentials")
        self.assertNotIn("Private provider response", response["error"]["message"])

    def test_page_windows_cover_every_page_with_adjacent_context(self):
        windows = list(page_windows(Pdf("large.pdf", make_pdf("large", 18), 18)))
        self.assertEqual([(a, b, c, d) for _, a, b, c, d in windows], [
            (1, 1, 8, 9), (8, 9, 16, 17), (16, 17, 18, 18),
        ])
        self.assertEqual([len(PdfReader(BytesIO(blob)).pages) for blob, *_ in windows], [9, 10, 3])
