import unittest
from io import BytesIO
from unittest.mock import Mock

from pypdf import PdfReader

from backend.claude_extraction import extract_document
from backend.claude_extraction_pilot import extract_pages
from backend.combined_pdf import locate_combined_sections, printed_answer_start
from backend.tests.test_gemini_extraction import pdf


def entry(number, page):
    return dict(section=None, covered_numbers=[number], anchor_text=None, answer="Worked solution",
                answer_kind="worked_solution", source_pages=[page], unreadable=False)


def answer_page(*entries, kind="assessment_content", labels=None):
    visible = labels if labels is not None else [label for item in entries for label in item["covered_numbers"]]
    return dict(school=None, paper_number=None, year=None, entries=list(entries),
                page_audit={"kind": kind, "visible_labels": visible})


class ClaudeExtractionPilotTests(unittest.TestCase):
    def test_printed_divider_and_uncertain_layout_fallback(self):
        reader = Mock(pages=[
            Mock(extract_text=Mock(return_value="Determine the gradient. [2]")),
            Mock(extract_text=Mock(return_value="2\nPaper 2 Suggested Answers\n1(a)")),
            Mock(extract_text=Mock(return_value="3\nWorked continuation.")),
        ])
        self.assertEqual(printed_answer_start(reader), 2)

        ask = Mock(return_value={"pages": [
            {"page": 1, "role": "questions"},
            {"page": 2, "role": "both"},
            {"page": 3, "role": "answers"},
        ]})
        layout = locate_combined_sections(pdf("combined.pdf", pages=4), ask)
        self.assertEqual(layout.questions, (1, 2, 4))
        self.assertEqual(layout.answers, (2, 3, 4))
        self.assertTrue(layout.uncertain)
        self.assertIsNone(layout.answer_start)

    def test_answer_retry_keeps_context_inside_the_owned_pages(self):
        blank = dict(entry("7(c)", 3), answer="")
        diagram = dict(entry("7(c)", 3), answer="Diagram: The line crosses the vertical axis at 1.")
        ask = Mock(side_effect=[answer_page(blank), answer_page(diagram)])
        failures = Mock()
        records, _ = extract_document(
            pdf("combined.pdf", pages=3), True, ask, failures, combined=True, requested=(3,),
        )
        for call in ask.call_args_list:
            self.assertEqual(call.args[2]["first_page"], 3)
            self.assertEqual(len(PdfReader(BytesIO(call.args[3])).pages), 1)
        self.assertEqual(records, [diagram])
        failures.assert_not_called()

    def test_owns_one_original_page_and_keeps_preceding_solution_context(self):
        ask = Mock(side_effect=[answer_page(entry("11(a)", 12)), answer_page(entry("11(e)", 13))])
        result = extract_pages(pdf("solutions.pdf", pages=13), [13, 12, 13], is_scheme=True, ask=ask)
        self.assertEqual([page["pdf_page"] for page in result], [12, 13])
        first, second = [call.args for call in ask.call_args_list]
        self.assertEqual(
            [request[2] for request in (first, second)],
            [
                {"first_page": 11, "target_pdf_page": 12, "target_position": 2, "retry": False,
                 "metadata_needed": ["school", "year", "paper_number"], "combined_pdf": False},
                {"first_page": 12, "target_pdf_page": 13, "target_position": 2, "retry": False,
                 "metadata_needed": ["school", "year", "paper_number"], "combined_pdf": False},
            ],
        )
        self.assertTrue(all(request[0] == "claude_extract_answers" for request in (first, second)))
        self.assertIn("page_audit", first[1]["required"])
        self.assertFalse({"education_level", "paper_code"} & set(first[1]["properties"]))
        self.assertEqual([len(PdfReader(BytesIO(request[3])).pages) for request in (first, second)], [2, 2])
        self.assertEqual(result[1]["entries"], [entry("11(e)", 13)])

    def test_retry_keeps_previous_physical_page_for_an_unlabelled_solution(self):
        continuation = entry("7(b)", 9)
        ask = Mock(side_effect=[
            answer_page(kind="no_assessment_content"),
            answer_page(continuation, entry("8(a)", 9)),
        ])
        page, = extract_pages(pdf("solutions.pdf", pages=9), [9], is_scheme=True, ask=ask)
        for call, retry in zip(ask.call_args_list, (False, True), strict=True):
            self.assertEqual(call.args[2],
                             {"first_page": 8, "target_pdf_page": 9, "target_position": 2, "retry": retry,
                              "metadata_needed": ["school", "year", "paper_number"], "combined_pdf": False})
            self.assertEqual(len(PdfReader(BytesIO(call.args[3])).pages), 2)
        self.assertEqual(page["status"], "extracted")
        self.assertEqual(page["attempts"], 2)
        self.assertEqual(page["entries"], [continuation, entry("8(a)", 9)])

    def test_retry_looks_past_an_unlabelled_previous_page(self):
        orphan = entry("( c )", 14)
        resolved = entry("7(c)", 14)
        still_ambiguous = dict(entry("unused", 14), covered_numbers=[])
        ask = Mock(side_effect=[
            answer_page(orphan, still_ambiguous),
            answer_page(resolved, still_ambiguous),
        ])
        page, = extract_pages(pdf("solutions.pdf", pages=14), [14], is_scheme=True, ask=ask)
        first, retry = ask.call_args_list
        self.assertEqual(first.args[2]["first_page"], 13)
        self.assertEqual(retry.args[2]["first_page"], 11)
        self.assertEqual(retry.args[2]["target_position"], 4)
        self.assertEqual(len(PdfReader(BytesIO(retry.args[3])).pages), 4)
        self.assertEqual(page["entries"], [resolved, still_ambiguous])
        self.assertEqual(page["status"], "needs_review")
        self.assertEqual(page["context_pages"], [11, 12, 13])

    def test_labelled_but_empty_visual_answer_is_retried_for_a_description(self):
        empty = dict(entry("7(c)", 2), answer=" ")
        diagram = dict(entry("7(c)", 2), answer="Diagram: A line crosses the vertical axis at 1.")
        ask = Mock(side_effect=[answer_page(empty), answer_page(diagram)])

        page, = extract_pages(pdf("solutions.pdf", pages=2), [2], is_scheme=True, ask=ask)

        self.assertEqual(page["entries"], [diagram])
        self.assertEqual(page["status"], "extracted")
        self.assertEqual(page["attempts"], 2)

    def test_ambiguous_continuation_keeps_evidence_without_inventing_label(self):
        continuation = entry("(c)", 2)
        ask = Mock(return_value=answer_page(continuation))
        page, = extract_pages(pdf("solutions.pdf", pages=2), [2], is_scheme=True, ask=ask)
        self.assertEqual(page["status"], "needs_review")
        self.assertEqual(page["entries"], [dict(continuation, covered_numbers=[])])
        self.assertEqual(page["context_pages"], [1])

    def test_missing_labels_and_out_of_window_records_are_flagged_after_retry(self):
        partial = answer_page(entry("11(a)", 12), entry("11(c)", 99), labels=["11(a)", "11(c)"])
        ask = Mock(return_value=partial)
        result, = extract_pages(pdf("solutions.pdf", pages=12), [12], is_scheme=True, ask=ask)
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["missing_visible_labels"], ["11(c)"])
        self.assertEqual(result["rejected_page_references"], 1)
        self.assertEqual(result["entries"], [entry("11(a)", 12)])

    def test_school_is_collected_on_cover_and_later_metadata_search_omits_it(self):
        cover = dict(answer_page(kind="no_assessment_content", labels=["School Name", "Paper 1"]),
                     school="Demo School")
        ask = Mock(side_effect=[cover, cover, answer_page(entry("11(e)", 2), labels=["11", "(e)"])])
        first, second = extract_pages(pdf("solutions.pdf", pages=2), [1, 2], is_scheme=True, ask=ask)
        self.assertEqual(first["status"], "no_assessment_content")
        self.assertEqual(first["metadata"], {"school": "Demo School"})
        self.assertEqual(first["page_audit"]["visible_labels"], [])
        self.assertEqual(second["status"], "extracted")
        self.assertEqual(ask.call_args.args[2]["metadata_needed"], ["year", "paper_number"])

    def test_empty_cover_is_recorded(self):
        ask = Mock(return_value=answer_page(kind="no_assessment_content"))
        result, = extract_pages(pdf("solutions.pdf"), [1], is_scheme=True, ask=ask)
        self.assertEqual(result["status"], "no_assessment_content")
        self.assertEqual(result["attempts"], 2)

    def test_out_of_range_page_is_rejected_before_calling_claude(self):
        ask = Mock()
        with self.assertRaisesRegex(ValueError, "2 PDF pages"):
            extract_pages(pdf("question.pdf", pages=2), [3], is_scheme=False, ask=ask)
        ask.assert_not_called()
