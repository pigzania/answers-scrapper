import unittest

import numpy as np

from backend.embeddings import DIMENSIONS, build_vectors


def record(id_, *, answer=None, kind=None, status="missing"):
    return {
        "id": id_,
        "stem": "A particle moves along a straight line.",
        "question": f"Find the acceleration for {id_}.",
        "question_status": "readable",
        "answer": answer,
        "answer_kind": kind,
        "answer_status": status,
    }


class EmbeddingTests(unittest.TestCase):
    def test_local_indexes_keep_normalized_records_and_skip_bare_answers(self):
        worked = "Differentiate the velocity with respect to time."
        records = [
            record("worked", answer=worked, kind="worked_solution", status="matched"),
            record("scalar", answer="9.8 m/s\u00b2", kind="worked_solution", status="matched"),
            record("display", answer=r"\[42\]", kind="worked_solution", status="matched"),
            record("missing"),
            record("uncertain", answer=worked, kind="rubric", status="uncertain"),
        ]
        result = build_vectors(records, [], budget_seconds=10)
        self.assertEqual(result.questions.question_ids, ("worked", "scalar", "display", "missing", "uncertain"))
        self.assertEqual(result.answers.question_ids, ("worked",))
        self.assertEqual(result.questions.values.dtype, np.float32)
        self.assertFalse(result.questions.values.flags.writeable)
        np.testing.assert_allclose(np.linalg.norm(result.questions.values, axis=1), 1, atol=1e-6)
        self.assertEqual(result.missing_count, 0)

    def test_parameter_changes_preserve_similarity_and_deadline_preserves_shape(self):
        records = [record("a"), record("b"), record("c")]
        for row, question in zip(records, ["Find the area for length 3.", "Find the area for length 14.",
                                           "Convert radians to degrees at 4.5."]):
            row.update(stem=None, question=question)
        result = build_vectors(records, [], budget_seconds=10)
        a, b, c = result.questions.values
        self.assertAlmostEqual(float(a @ b), 1)
        self.assertLess(float(a @ c), 0.65)
        timed_out = build_vectors(records, [], budget_seconds=0)
        self.assertEqual(timed_out.questions.values.shape, (0, DIMENSIONS))
        self.assertEqual(timed_out.missing_count, 3)
