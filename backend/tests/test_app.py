import json
import time
import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, TextStringObject

from backend.analysis import Pdf, page_windows, pairing_status
from backend.app import create_app as make_app
from backend.claude import ClaudeError
from backend.template_groups import review_candidate_templates
from backend.topics import consolidate_topics


def make_pdf(title, pages=1):
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=595, height=842)
        page[NameObject('/FixtureTitle')] = TextStringObject(title)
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
        if task == "claude_locate_sections":
            return {"pages": [
                {"page": page, "role": "questions" if page == 1 else "answers"}
                for page in inputs["target_pages"]
            ]}
        if task in {"claude_extract_questions", "claude_extract_answers"}:
            name = PdfReader(BytesIO(document)).pages[-1]["/FixtureTitle"]
            page = inputs["target_pdf_page"]
            combined = inputs["combined_pdf"]
            self.document_modes.append((name, task, combined, page))
            metadata = {
                "school": "Demo School", "year": 2025,
                "paper_number": 2 if task == "claude_extract_answers" and self.wrong_paper_number else 1,
            }
            empty = {"kind": "no_assessment_content", "visible_labels": []}
            audit = {"kind": "assessment_content", "visible_labels": ["1(a)"]}
            if task == "claude_extract_questions":
                if combined and page != 1:
                    return dict(metadata, parts=[], page_audit=empty)
                if name.startswith("paper-") and name[6:].isdigit():
                    value = int(name[6:])
                else:
                    value = 3 if name == "paper-a" else 5
                part = {
                    "section": "A", "question_number": "1(a)", "stem": None,
                    "question": f"Find the area of a square with side length {value}.",
                    "marks": 1, "source_pages": [page], "stem_source_pages": [], "evidence_incomplete": False,
                }
                return dict(metadata, parts=[part], page_audit=audit)
            if self.missing_entries or combined and page != 2:
                return dict(metadata, entries=[], page_audit=empty)
            if name.startswith("key-") and name[4:].isdigit():
                value = int(name[4:])
                answer = f"{value}² = {value ** 2}"
            else:
                answer = "3² = 9" if name == "key-a" else "5² = 25"
            entry = {
                "section": "A", "covered_numbers": ["Question 1(a)"], "anchor_text": None,
                "answer": answer, "answer_kind": "worked_solution", "source_pages": [page], "unreadable": False,
            }
            return dict(metadata, entries=[entry], page_audit=audit)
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
        if task == "topic_groups":
            return {"labels": [
                {"id": row["id"], "topic_group": row["label"]} for row in inputs["labels"]
            ]}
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
    return make_app(ask=FakeClaude() if ask is None else ask, ready=ready)


def submit(client, include_duplicate=True, similarity=None):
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
    manifest = {"papers": rows}
    if similarity is not None:
        manifest["similarity"] = similarity
    return client.post("/api/v1/analyses", files=files, data={"manifest": json.dumps(manifest)})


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
    def test_rejects_more_than_twenty_papers_even_without_answer_sheets(self):
        pdf = make_pdf("paper")
        rows = [dict(id=f"P{i}", paper_field=f"paper_{i}", answer_scheme_field=None)
                for i in range(21)]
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
        for i in range(1, 21):
            paper_field = f"paper_{i}"
            sheet_field = f"sheet_{21 - i}"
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
                         [f"key-{i}.pdf" for i in range(1, 21)])
        self.assertEqual([(q["paper_id"], q["answer"]) for q in result["questions"]],
                         [(f"P{i}", f"{i}² = {i ** 2}") for i in range(1, 21)])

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
            "claude_extract_questions", "claude_extract_questions", "claude_extract_answers", "claude_extract_answers",
            "pairing", "matching", "pairing", "matching", "methods", "template_groups",
        ])

    def test_topics_consolidate_distinct_labels_for_each_subject(self):
        questions = [
            dict(id="Q1", subject="Biology", topic="Viral replication"),
            dict(id="Q2", subject="Biology", topic="Viral replication and release"),
            dict(id="Q3", subject="Mathematics", topic="Complex numbers: Argand diagrams"),
            dict(id="Q4", subject="Mathematics", topic="Complex numbers: roots of polynomials"),
        ]
        calls = []
        names = {"Biology": "Viral replication", "Mathematics": "Complex numbers"}

        def group(task, _, payload):
            self.assertEqual(task, "topic_groups")
            self.assertEqual(set(payload), {"subject", "existing_topics", "labels"})
            calls.append(payload["subject"])
            return {"labels": [
                {"id": row["id"], "topic_group": names[payload["subject"]]} for row in payload["labels"]
            ]}

        consolidate_topics({
            "questions": questions, "logic_patterns": [],
            "template_groups": [{"question_ids": ["Q1", "Q2"], "topic": "Viral replication and release"}],
        }, group)
        self.assertEqual(calls, ["Biology", "Mathematics"])
        self.assertEqual([q["topic_group"] for q in questions],
                         ["Viral replication", "Viral replication", "Complex numbers", "Complex numbers"])
        self.assertEqual(questions[1]["topic"], "Viral replication and release")

    def test_append_saved_batch_compares_years_and_skips_identical_papers(self):
        class AppendClaude(FakeClaude):
            appending = False

            def __call__(self, task, schema, inputs, document=None, *, timeout):
                response = super().__call__(task, schema, inputs, document, timeout=timeout)
                if task == "methods" and self.appending:
                    for label in response["labels"]:
                        label["topic"] = "Area and perimeter"
                return response

        fake = AppendClaude()
        with TestClient(create_app(ask=fake)) as client:
            start = submit(client, include_duplicate=False)
            saved = completed(client, start.json()).json()["result"]
            fake.tasks.clear()
            fake.document_modes.clear()
            fake.appending = True
            files = {
                "base_result": ("2025.json", json.dumps(saved), "application/json"),
                "copy": ("2025-copy.pdf", make_pdf("paper-a"), "application/pdf"),
                "new_paper": ("2024.pdf", make_pdf("paper-4"), "application/pdf"),
                "new_scheme": ("2024-key.pdf", make_pdf("key-4"), "application/pdf"),
            }
            rows = [
                dict(id="P1", paper_field="copy", answer_scheme_field=None),
                dict(id="P2", paper_field="new_paper", answer_scheme_field="new_scheme"),
            ]
            start = client.post("/api/v1/analyses", files=files, data={"manifest": json.dumps({"papers": rows})})
            self.assertEqual(start.status_code, 202, start.text)
            job = completed(client, start.json()).json()

        self.assertEqual(job["status"], "completed", job)
        combined = job["result"]
        old_a, old_b, duplicate, added = combined["papers"]
        self.assertEqual([old_a["id"], old_b["id"]], ["P1", "P2"])
        self.assertEqual((duplicate["status"], duplicate["duplicate_of"]), ("duplicate", "P1"))
        self.assertEqual([task[0] for task in fake.document_modes], ["paper-4", "key-4"])
        self.assertEqual([q["answer"] for q in combined["questions"]], ["3² = 9", "5² = 25", "4² = 16"])
        self.assertEqual([q["topic"] for q in combined["questions"]], ["Geometry", "Geometry", "Area and perimeter"])
        self.assertEqual(combined["logic_patterns"][0]["distinct_paper_count"], 3)
        self.assertEqual(fake.tasks.count("template_groups"), 1)
        self.assertEqual(len(combined["template_groups"]), 1)
        self.assertEqual(set(combined["template_groups"][0]["question_ids"]), {"P1-Q1", "P2-Q1", added["id"] + "-Q1"})

    def test_similarity_defaults_reflect_server_settings_without_an_api_key(self):
        with patch.dict("os.environ", {
            "QUESTION_SIMILARITY_MIN": "0.73",
            "ANSWER_SIMILARITY_MIN": "0.61",
            "TEMPLATE_REVIEW_MAX_PAIRS": "80",
        }):
            with TestClient(create_app(ready=lambda: False)) as client:
                response = client.get("/api/v1/similarity-defaults")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"question_similarity": 0.73, "answer_similarity": 0.61, "max_pairs": 80})

    def test_invalid_saved_batch_is_rejected_before_pdf_processing(self):
        fake = FakeClaude()
        with TestClient(create_app(ask=fake)) as client:
            response = client.post("/api/v1/analyses", files={
                "base_result": ("invalid.json", '{"schema_version":"2.0"}', "application/json"),
                "paper": ("paper.pdf", make_pdf("paper-a"), "application/pdf"),
            }, data={"manifest": json.dumps({
                "papers": [dict(id="P1", paper_field="paper", answer_scheme_field=None)],
            })})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_saved_result")
        self.assertEqual(fake.tasks, [])

    def test_ten_papers_can_exceed_old_timeout_and_still_classify_after_slow_matching(self):
        clock = [0]

        class SlowAnalysis(FakeClaude):
            def __call__(self, task, schema, inputs, document=None, *, timeout):
                result = super().__call__(task, schema, inputs, document, timeout=timeout)
                if document is not None:
                    clock[0] += min(12, timeout)
                    page = inputs["target_pdf_page"]
                    number = f"{page}(a)"
                    result["page_audit"]["visible_labels"] = [number]
                    if task == "claude_extract_questions":
                        result["parts"][0]["question_number"] = number
                    else:
                        result["entries"][0]["covered_numbers"] = [number]
                elif task in {"pairing", "matching"}:
                    clock[0] += min(60, timeout)
                return result

        files = {}
        rows = []
        for i in range(1, 11):
            files[f"paper_{i}"] = (f"paper-{i}.pdf", make_pdf(f"paper-{i}", 8), "application/pdf")
            files[f"scheme_{i}"] = (f"key-{i}.pdf", make_pdf(f"key-{i}", 8), "application/pdf")
            rows.append(dict(id=f"P{i}", paper_field=f"paper_{i}", answer_scheme_field=f"scheme_{i}"))

        fixture = SlowAnalysis()
        with (
            patch("backend.app.monotonic", side_effect=lambda: clock[0]),
            patch("backend.claude_extraction.monotonic", side_effect=lambda: clock[0]),
            patch("backend.similarity.monotonic", side_effect=lambda: clock[0]),
            TestClient(create_app(ask=fixture)) as client,
        ):
            start = client.post("/api/v1/analyses", files=files, data={"manifest": json.dumps({"papers": rows})})
            self.assertEqual(start.status_code, 202, start.text)
            self.assertGreater(start.json()["poll_timeout_seconds"], 610)
            result = completed(client, start.json()).json()

        self.assertEqual(result["status"], "completed", result)
        self.assertGreater(clock[0], 600)
        self.assertEqual(fixture.tasks[:80], ["claude_extract_questions"] * 80)
        self.assertEqual(fixture.tasks[80:160], ["claude_extract_answers"] * 80)
        output = result["result"]
        self.assertEqual([p["status"] for p in output["papers"]], ["analysed"] * 10)
        self.assertEqual(len(output["questions"]), 80)
        self.assertTrue(all(q["subject"] == "Mathematics" and q["topic"] == "Geometry" for q in output["questions"]))
        self.assertEqual(output["logic_patterns"][0]["distinct_paper_count"], 10)
        self.assertEqual(output["logic_patterns"][0]["frequency"], 80)
        self.assertIn("matching_unavailable", {w["code"] for w in output["warnings"]})
        self.assertNotIn("embeddings_incomplete", {w["code"] for w in output["warnings"]})

    def test_diagram_description_completes_a_two_page_answer(self):
        diagram = "Diagram: The line crosses the vertical axis at 1 and rises from left to right."

        class DiagramClaude(FakeClaude):
            def __call__(self, task, schema, inputs, document=None, *, timeout):
                response = super().__call__(task, schema, inputs, document, timeout=timeout)
                if task == "claude_extract_questions":
                    response["parts"][0]["question"] = "Find the equation of the line and sketch it."
                elif task == "claude_extract_answers":
                    page = inputs["target_pdf_page"]
                    response["entries"][0]["answer"] = "The line is y = x + 1." if page == 1 else diagram
                elif task == "matching":
                    candidates = inputs["parts"][0]["candidates"]
                    response["matches"][0]["answer_ids"] = [entry["id"] for entry in candidates]
                return response

        fake = DiagramClaude()
        files = {
            "paper": ("paper.pdf", make_pdf("paper-a"), "application/pdf"),
            "scheme": ("scheme.pdf", make_pdf("key-a", pages=2), "application/pdf"),
        }
        manifest = {"papers": [dict(id="P1", paper_field="paper", answer_scheme_field="scheme")]}
        with TestClient(create_app(ask=fake)) as client:
            start = client.post("/api/v1/analyses", files=files, data={"manifest": json.dumps(manifest)})
            job = completed(client, start.json()).json()

        self.assertEqual(job["status"], "completed", job)
        question, = job["result"]["questions"]
        self.assertEqual(question["answer_status"], "matched")
        self.assertEqual(question["answer"], "The line is y = x + 1.\n\n" + diagram)
        self.assertEqual(question["answer_source_pages"], [1, 2])
        self.assertFalse(any(w["code"] == "unreadable_scheme" for w in job["result"]["warnings"]))

    def test_combined_pdf_preserves_distinct_source_pages_and_uploads_once(self):
        files = {"paper": ("combined.pdf", make_pdf("combined", 2), "application/pdf")}
        rows = [dict(id="P1", paper_field="paper", answer_scheme_field=None, answers_in_paper=True)]
        fake = FakeClaude()
        with TestClient(create_app(ask=fake, ready=lambda: True)) as client:
            response = client.post("/api/v1/analyses", files=files,
                                   data={"manifest": json.dumps({"papers": rows})})
            self.assertEqual(response.status_code, 202, response.text)
            result = completed(client, response.json()).json()["result"]
        self.assertEqual(fake.tasks.count("claude_locate_sections"), 1)
        self.assertEqual(fake.document_modes, [
            ("combined", "claude_extract_questions", True, 1),
            ("combined", "claude_extract_answers", True, 2),
        ])
        self.assertEqual(result["papers"][0]["answer_section_start_page"], 2)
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

    def test_partial_extraction_does_not_make_correct_sheet_a_mismatch(self):
        class DisjointLabels(FakeClaude):
            def __call__(self, task, schema, inputs, document=None, *, timeout):
                if task in {"pairing", "matching"}:
                    raise AssertionError("Disjoint labels must not be sent for comparison.")
                result = super().__call__(task, schema, inputs, document, timeout=timeout)
                if task == "claude_extract_questions":
                    result["parts"][0]["question_number"] = "11"
                    result["page_audit"]["visible_labels"] = ["11"]
                if task == "claude_extract_answers":
                    result["entries"][0]["covered_numbers"] = ["7(a)", "8(a)"]
                    result["page_audit"]["visible_labels"] = ["7(a)", "8(a)"]
                return result

        with TestClient(create_app(ask=DisjointLabels())) as client:
            state = completed(client, submit(client, include_duplicate=False).json()).json()
        self.assertEqual(state["status"], "completed", state)
        result = state["result"]
        self.assertEqual([paper["answer_scheme_status"] for paper in result["papers"]], ["unverified"] * 2)
        warnings = [warning for warning in result["warnings"] if warning["code"] == "unverified_scheme"]
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all("do not overlap" in warning["message"] for warning in warnings))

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
                if task == "claude_extract_questions":
                    result["parts"].append({**result["parts"][0], "question_number": "2(a)"})
                if task == "claude_extract_answers":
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

    def test_per_analysis_settings_override_server_defaults(self):
        with patch("backend.app.review_candidate_templates", wraps=review_candidate_templates) as review:
            with TestClient(create_app()) as client:
                response = submit(client, similarity={"question_similarity": 0.72, "max_pairs": 8})
                self.assertEqual(response.status_code, 202, response.text)
                self.assertEqual(completed(client, response.json()).json()["status"], "completed")
            settings = review.call_args.args[2]
            self.assertEqual(settings.question_similarity, 0.72)
            self.assertEqual(settings.max_pairs, 8)

    def test_rejects_invalid_similarity_settings(self):
        with TestClient(create_app()) as client:
            for options in ({"answer_similarity": 1.01}, {"max_pairs": 2.5}, {"max_pairs": "80"}, {"extra": 1}):
                with self.subTest(options=options):
                    response = submit(client, similarity=options)
                    self.assertEqual(response.status_code, 400, response.text)
                    self.assertEqual(response.json()["error"]["code"], "invalid_manifest")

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
