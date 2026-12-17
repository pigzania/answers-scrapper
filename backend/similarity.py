"""Find cross-paper candidates using exact cosine similarity."""

import os
from dataclasses import dataclass
from time import monotonic

import numpy as np


ANSWER_PRIORITY_BONUS = 0.15


def _setting(name, default, convert, low, high):
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = convert(raw)
        if low <= value <= high:
            return value
    except ValueError:
        pass
    raise ValueError(f"{name} must be between {low} and {high}.")


@dataclass(frozen=True)
class CandidateSettings:
    question_similarity: float = 0.50
    answer_similarity: float = 0.50
    max_pairs: int | None = None

    @classmethod
    def from_environment(cls):
        return cls(
            question_similarity=_setting("QUESTION_SIMILARITY_MIN", cls.question_similarity, float, -1, 1),
            answer_similarity=_setting("ANSWER_SIMILARITY_MIN", cls.answer_similarity, float, -1, 1),
            max_pairs=_setting("TEMPLATE_REVIEW_MAX_PAIRS", None, int, 1, 1000),
        )


class CandidateSearchTimeout(Exception):
    """The analysis deadline was reached while scanning similarity scores."""


def find_candidates(questions, vectors, settings, *, deadline=float("inf"), new_question_ids=None):
    """Yield qualifying unordered pairs with a ranking score that favors worked answers."""
    ids = sorted(questions)
    row_count = len(ids)
    if new_question_ids is not None:
        ids.sort(key=lambda qid: qid not in new_question_ids)
        row_count = len(new_question_ids.intersection(ids))
    papers = np.array([questions[qid]["paper_id"] for qid in ids])
    if len(set(papers)) < 2:
        return

    channels = []
    positions = {qid: i for i, qid in enumerate(ids)}
    for index, threshold, priority_bonus in (
        (vectors.questions, settings.question_similarity, 0),
        (vectors.answers, settings.answer_similarity, ANSWER_PRIORITY_BONUS),
    ):
        matches = [(positions[qid], row) for row, qid in enumerate(index.question_ids) if qid in positions]
        if len(matches) < 2:
            continue
        destinations, rows = zip(*matches)
        matrix = np.zeros((len(ids), index.values.shape[1]), dtype=np.float32)
        matrix[list(destinations)] = index.values[list(rows)]
        has_vector = np.zeros(len(ids), dtype=bool)
        has_vector[list(destinations)] = True
        channels.append((matrix, has_vector, threshold, priority_bonus))

    columns = np.arange(len(ids))
    for start in range(0, row_count, 128):
        if not channels:
            break
        if monotonic() >= deadline:
            raise CandidateSearchTimeout()
        end = min(start + 128, row_count)
        scores = np.full((end - start, len(ids)), -np.inf, dtype=np.float32)
        for matrix, has_vector, threshold, priority_bonus in channels:
            similarity = np.clip(matrix[start:end] @ matrix.T, -1, 1)
            meets_cutoff = (similarity >= threshold) & has_vector[start:end, None] & has_vector[None, :]
            # Apply the bonus after eligibility so manual cutoffs retain their meaning.
            priority = similarity + priority_bonus * (1 - similarity)
            np.maximum(scores, priority, out=scores, where=meets_cutoff)
        for left, row in enumerate(scores, start):
            if monotonic() >= deadline:
                raise CandidateSearchTimeout()
            eligible = np.flatnonzero((columns > left) & (papers != papers[left]) & np.isfinite(row))
            for right in sorted(eligible, key=lambda right: (-row[right], ids[right])):
                yield tuple(sorted((ids[left], ids[right]))), float(row[right])
