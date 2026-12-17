import json
import math
import unittest
from itertools import combinations
from unittest.mock import patch

import numpy as np

from backend.embeddings import AnalysisVectors, VectorIndex
from backend.similarity import CandidateSettings, find_candidates
from backend.template_groups import QUESTIONS_PER_REVIEW, REQUEST_EVIDENCE_LIMIT, review_candidate_templates


def index(ids, angles):
    rows = [(math.cos(math.radians(angle)), math.sin(math.radians(angle))) for angle in angles]
    return VectorIndex(tuple(ids), np.asarray(rows, dtype=np.float32).reshape(-1, 2))


def records(ids):
    return {
        qid: dict(
            id=qid, paper_id=qid[0], subject="Math", topic="Geometry",
            question_status="readable", question=f"Find the distance in {qid}.",
            answer_status="missing",
        )
        for qid in ids
    }


class CandidateTests(unittest.TestCase):
    def test_thresholds_and_union_of_indexes_exclude_same_paper(self):
        ids = ("A1", "A2", "B1", "C1")
        vectors = AnalysisVectors(index(ids, [0, 0, 30, 90]), index(("A1", "C1"), [0, 10]), 0)
        loose = CandidateSettings(question_similarity=0.8, answer_similarity=0.95)
        strict = CandidateSettings(question_similarity=0.9, answer_similarity=0.95)
        self.assertEqual(
            [pair for pair, _ in find_candidates(records(ids), vectors, loose)],
            [("A1", "C1"), ("A1", "B1"), ("A2", "B1")],
        )
        self.assertEqual(
            [pair for pair, _ in find_candidates(records(ids), vectors, strict)],
            [("A1", "C1")],
        )

    def test_broader_defaults_retrieve_candidates_from_both_indexes(self):
        ids = ("A1", "B1", "C1")
        vectors = AnalysisVectors(index(ids, [0, 58, 180]), index(("A1", "C1"), [0, 58]), 0)
        with patch.dict("os.environ", {}, clear=True):
            defaults = CandidateSettings.from_environment()
        self.assertEqual(defaults, CandidateSettings(0.50, 0.50))
        self.assertEqual(
            {pair for pair, _ in find_candidates(records(ids), vectors, defaults)},
            {("A1", "B1"), ("A1", "C1")},
        )
        self.assertEqual(list(find_candidates(records(ids), vectors, CandidateSettings(0.55, 0.60))), [])

    def test_solution_similarity_boosts_priority_after_the_raw_cutoff(self):
        ids = ("A1", "B1", "C1")
        vectors = AnalysisVectors(index(ids, [0, 47, 90]), index(("A1", "C1"), [0, 50]), 0)
        candidates = list(find_candidates(records(ids), vectors, CandidateSettings()))
        self.assertEqual([pair for pair, _ in candidates[:2]], [("A1", "C1"), ("A1", "B1")])
        strict = CandidateSettings(question_similarity=0.50, answer_similarity=0.65)
        self.assertNotIn(("A1", "C1"), dict(find_candidates(records(ids), vectors, strict)))

    def test_reads_and_validates_server_settings(self):
        with patch.dict("os.environ", {
            "QUESTION_SIMILARITY_MIN": "0.72", "ANSWER_SIMILARITY_MIN": "0.91",
            "TEMPLATE_REVIEW_MAX_PAIRS": "30",
        }):
            self.assertEqual(CandidateSettings.from_environment(), CandidateSettings(0.72, 0.91, 30))
        with patch.dict("os.environ", {"QUESTION_SIMILARITY_MIN": "nan"}):
            with self.assertRaisesRegex(ValueError, "QUESTION_SIMILARITY_MIN"):
                CandidateSettings.from_environment()

    def test_connected_candidates_are_reviewed_together_and_claude_can_split_them(self):
        ids = ("A1", "B1", "C1", "D1")
        vectors = AnalysisVectors(index(ids, [0, 35, 70, 180]), index((), []), 0)
        result = dict(
            questions=list(records(ids).values()),
            papers=[dict(id=qid[0], status="analysed") for qid in ids],
            warnings=[],
        )
        seen = []

        def approve(payload):
            self.assertEqual(set(payload), {"subject", "topic", "questions"})
            members = sorted(question["id"] for question in payload["questions"])
            seen.append(members)
            groups = [dict(question_ids=members[:2], template="Find the distance in [figure].")]
            if len(members) > 2:
                groups.append(dict(question_ids=[members[-1], "D1"], template="Unsubmitted question."))
            return {"groups": groups}

        review_candidate_templates(result, vectors, CandidateSettings(), approve)
        self.assertEqual(seen, [["A1", "B1", "C1"]])
        self.assertEqual([group["question_ids"] for group in result["template_groups"]], [["A1", "B1"]])

        self.assertEqual(result["warnings"][0]["code"], "templates_partial")
        result["warnings"].clear()
        result.pop("template_groups")
        review_candidate_templates(result, vectors, CandidateSettings(max_pairs=1), approve)
        self.assertEqual(len(seen[-1]), 2)
        self.assertEqual(result["warnings"][0]["code"], "templates_partial")

    def test_six_matching_questions_are_reviewed_once_as_one_group(self):
        ids = ("A1", "B1", "C1", "D1", "E1", "F1")
        vectors = AnalysisVectors(index(ids, [0] * len(ids)), index((), []), 0)
        result = dict(
            questions=list(records(ids).values()),
            papers=[dict(id=qid[0], status="analysed") for qid in ids],
            warnings=[],
        )
        reviewed = []

        def approve(payload):
            members = [q["id"] for q in payload["questions"]]
            reviewed.append(members)
            return {"groups": [dict(question_ids=members, template="Find the distance in [figure].")]}

        review_candidate_templates(result, vectors, CandidateSettings(), approve)
        self.assertEqual(reviewed, [list(ids)])
        self.assertEqual(result["template_groups"][0]["question_ids"], list(ids))
        self.assertEqual(result["warnings"], [])

    def test_large_neighborhoods_overlap_and_respect_question_and_evidence_limits(self):
        for evidence_size in (100, 20 * 1024):
            with self.subTest(evidence_size=evidence_size):
                ids = tuple(f"{letter}1" for letter in "ABCDEFGHI")
                vectors = AnalysisVectors(index(ids, [0] * len(ids)), index((), []), 0)
                questions = list(records(ids).values())
                for q in questions:
                    q["stem"] = "x" * evidence_size
                result = dict(questions=questions, papers=[dict(id=qid[0], status="analysed") for qid in ids],
                              warnings=[])
                reviewed = set()

                def approve(payload):
                    members = sorted(q["id"] for q in payload["questions"])
                    self.assertLessEqual(len(members), QUESTIONS_PER_REVIEW)
                    self.assertLessEqual(len(json.dumps(payload, ensure_ascii=False).encode("utf-8")),
                                         REQUEST_EVIDENCE_LIMIT)
                    reviewed.update(combinations(members, 2))
                    return {"groups": [dict(question_ids=members, template="Find the distance.")]}

                review_candidate_templates(result, vectors, CandidateSettings(), approve)
                self.assertEqual(reviewed, set(combinations(ids, 2)))
                self.assertTrue(all(
                    len(group["question_ids"]) <= QUESTIONS_PER_REVIEW for group in result["template_groups"]
                ))
                self.assertEqual(result["warnings"], [])

    def test_large_topic_reviews_only_the_matching_neighborhood(self):
        ids = ("A1", "B1", *(f"C{i}" for i in range(40)))
        vectors = AnalysisVectors(index(ids, [0, 0] + [90] * 40), index((), []), 0)
        result = dict(
            questions=list(records(ids).values()),
            papers=[dict(id=id_, status="analysed") for id_ in ("A", "B", "C")],
            warnings=[],
        )
        sent = []

        def approve(payload):
            members = [q["id"] for q in payload["questions"]]
            sent.append(members)
            return {"groups": [dict(question_ids=members, template="Find the distance.")]}

        review_candidate_templates(result, vectors, CandidateSettings(), approve)
        self.assertEqual(sent, [["A1", "B1"]])
        self.assertEqual(result["template_groups"][0]["question_ids"], ["A1", "B1"])
        self.assertEqual(result["warnings"], [])
