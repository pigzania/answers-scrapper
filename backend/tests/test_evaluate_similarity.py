import unittest

from backend.embeddings import AnalysisVectors
from backend.evaluate_similarity import candidate_pool, measure_claude, measure_retrieval, resolve_reference
from backend.similarity import CandidateSettings
from backend.tests.test_similarity import index, records


class SimilarityEvaluationTests(unittest.TestCase):
    def test_source_reference_uses_question_number_and_owned_pdf_page(self):
        reference = [{
            "id": "known", "label": "same_template",
            "left": {"paper": "a", "number": "9(ii)", "page": 6},
            "right": {"paper": "b", "number": "8(a)", "page": 4},
        }]
        questions = [
            {"id": "Q1", "paper_id": "a", "question_number": "9 (ii)", "source_pages": [6]},
            {"id": "Q2", "paper_id": "b", "question_number": "8(a)", "source_pages": [4]},
            {"id": "Q3", "paper_id": "b", "question_number": "8(a)", "source_pages": [5]},
        ]
        self.assertEqual(resolve_reference(reference, {"questions": questions}), [
            ("known", "same_template", ("Q1", "Q2")),
        ])
        self.assertEqual(resolve_reference(reference, {"questions": questions[:-2]}), [
            ("known", "same_template", None),
        ])

    def test_distinguishes_retrieval_misses_from_claude_errors(self):
        reference = [
            ("hit", "same_template", ("A", "B")),
            ("judge-miss", "same_template", ("A", "C")),
            ("retrieval-miss", "same_template", ("B", "C")),
            ("extraction-miss", "same_template", None),
            ("same-method-only", "same_method", ("B", "D")),
            ("correct-rejection", "different", ("C", "D")),
        ]
        ids = ("A", "B", "C", "D")
        vectors = AnalysisVectors(index(ids, [0, -30, 40, -20]), index((), []), 0)
        result = dict(
            questions=list(records(ids).values()),
            papers=[dict(id=qid, status="analysed") for qid in ids],
            warnings=[],
        )
        settings = CandidateSettings()
        count, candidates = candidate_pool(result, vectors, settings, {pair for _, _, pair in reference})
        retrieval = measure_retrieval(reference, candidates, candidate_count=count)
        self.assertEqual(retrieval["recall_on_resolved_matches"], 2 / 3)
        self.assertEqual(retrieval["end_to_end_retrieval_recall"], 0.5)
        self.assertEqual(retrieval["missed_by_retrieval"], ["retrieval-miss"])
        self.assertEqual(retrieval["missing_from_extraction"], ["extraction-miss"])

        def classify(payload):
            self.assertEqual({q["id"] for q in payload["questions"]}, set(ids))
            return {"groups": [{"question_ids": ["A", "B", "D"], "template": "Compare [vectors]."}]}

        verdicts = measure_claude(reference, result, vectors, settings, classify)
        self.assertEqual(verdicts["review_requests"], 1)
        self.assertEqual(verdicts["false_accepts"], ["same-method-only"])
        self.assertEqual(verdicts["false_rejects"], ["judge-miss", "retrieval-miss"])
        self.assertEqual(verdicts["precision_on_reviewed_pairs"], 0.5)
        self.assertEqual(verdicts["recall_on_reviewed_pairs"], 1 / 3)
