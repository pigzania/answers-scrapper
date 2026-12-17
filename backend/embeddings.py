"""Build local lexical similarity vectors from Claude-extracted evidence."""

import re
from collections import Counter
from dataclasses import dataclass
from hashlib import blake2b
from time import monotonic

import numpy as np


EMBEDDING_MODEL = "local-hashed-word-ngrams"
DIMENSIONS = 4096
TOKENS = re.compile(r"\\[a-zA-Z]+|[^\W\d_]+|\d+(?:\.\d+)?|[+−*/^=<>∫√π×÷-]")
BARE_VALUE = re.compile(
    r"[+\-−]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+\-]?\d+)?"
    r"(?:\s*/\s*\d+|\s*[%°]|\s*[a-zA-Zµμ]+(?:[²³]|\s*/\s*[a-zA-Z]+[²³]?)?)?"
    r"[.!]?"
)


@dataclass(frozen=True)
class VectorIndex:
    question_ids: tuple[str, ...]
    values: np.ndarray


@dataclass(frozen=True)
class AnalysisVectors:
    questions: VectorIndex
    answers: VectorIndex
    missing_count: int


def worked_answer(question):
    answer = (question.get("answer") or "").strip()
    if (
        question.get("answer_status") != "matched"
        or question.get("answer_kind") not in {"worked_solution", "rubric", "model_response"}
        or not answer
    ):
        return None
    plain = answer.strip("$ ")
    if (plain.startswith(r"\(") and plain.endswith(r"\)")) or (
        plain.startswith(r"\[") and plain.endswith(r"\]")
    ):
        plain = plain[2:-2].strip()
    return None if BARE_VALUE.fullmatch(plain) else answer


def _local_vector(text):
    tokens = [token if not token[0].isdigit() else "<number>" for token in TOKENS.findall(text.casefold())]
    vector = np.zeros(DIMENSIONS, dtype=np.float32)
    # Keep operators and word order while treating changed numerical values as parameters.
    features = Counter(tokens)
    features.update(f"{left} {right}" for left, right in zip(tokens, tokens[1:]))
    for feature, count in features.items():
        digest = blake2b(feature.encode("utf-8"), digest_size=4).digest()
        column = int.from_bytes(digest, "little") % DIMENSIONS
        vector[column] += 1 + np.log(count)
    norm = np.linalg.norm(vector)
    return vector / norm if norm else None


def build_vectors(questions, logic_patterns, *, budget_seconds):
    deadline = monotonic() + budget_seconds
    question_inputs, answer_inputs = [], []
    methods = {
        pattern["id"]: " ".join([pattern["name"], *pattern["steps"]])
        for pattern in logic_patterns
    }
    for question in questions:
        if question["question_status"] != "readable":
            continue
        wording = "\n".join(part for part in (question["stem"], question["question"]) if part)
        if not wording.strip():
            continue
        question_inputs.append((question["id"], wording))
        answer = worked_answer(question)
        if answer:
            method_text = [methods[id_] for id_ in question.get("logic_ids", []) if id_ in methods]
            answer_inputs.append((question["id"], "\n".join([answer, *method_text])))

    def build_index(inputs):
        ids, rows = [], []
        for question_id, text in inputs:
            if monotonic() >= deadline:
                break
            vector = _local_vector(text)
            if vector is not None:
                ids.append(question_id)
                rows.append(vector)
        matrix = np.stack(rows) if rows else np.empty((0, DIMENSIONS), dtype=np.float32)
        matrix.setflags(write=False)
        return VectorIndex(tuple(ids), matrix)

    question_index = build_index(question_inputs)
    answer_index = build_index(answer_inputs)
    missing_count = (
        len(question_inputs) + len(answer_inputs)
        - len(question_index.question_ids) - len(answer_index.question_ids)
    )
    return AnalysisVectors(question_index, answer_index, missing_count)
