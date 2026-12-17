"""Evaluate threshold retrieval and Claude judgments against reviewed exam pairs."""

import argparse
import json
from functools import partial
from itertools import combinations, product
from pathlib import Path
from time import monotonic

from .analysis import Pair, analyse, number_key
from .app import parse_pdf
from .claude import ask_claude, configured as claude_configured
from .embeddings import EMBEDDING_MODEL, build_vectors
from .claude_extraction import extract_document
from .similarity import CandidateSettings, find_candidates
from .topics import consolidate_topics
from .template_groups import (
    RESPONSE_SCHEMA, review_candidate_templates, template_group_evidence, template_scopes,
)


LABELS = {"same_template", "same_method", "different", "insufficient_evidence"}


def load_corpus(reference, root):
    papers = []
    page_counts = {}
    for entry in reference["papers"]:
        paper_id = entry["id"]
        documents = []
        for role in ("paper", "scheme"):
            path = root / entry[role]
            documents.append(parse_pdf(path.name, path.read_bytes(), paper_id))
        paper, scheme = documents
        if paper_id in page_counts:
            raise ValueError(f"Duplicate reference paper ID: {paper_id}")
        page_counts[paper_id] = (paper.pages, scheme.pages)
        papers.append(Pair(paper_id, paper, scheme))
    for pair in reference["pairs"]:
        for side in ("left", "right"):
            source = pair[side]
            paper_pages, scheme_pages = page_counts[source["paper"]]
            if not (1 <= source["page"] <= paper_pages and 1 <= source["scheme_page"] <= scheme_pages):
                raise ValueError(f"Invalid PDF page reference: {pair['id']}")
    return papers


def resolve_reference(pairs, result):
    """Resolve source references against extracted parts, retaining extraction misses."""
    resolved = []
    seen = set()
    for pair in pairs:
        label = pair["label"]
        if label not in LABELS:
            raise ValueError(f"Unknown reference label: {label}")
        ids = []
        for side in ("left", "right"):
            ref = pair[side]
            matches = [
                q["id"] for q in result["questions"]
                if q["paper_id"] == ref["paper"]
                and number_key(q["question_number"]) == number_key(ref["number"])
                and ref["page"] in q["source_pages"]
            ]
            if len(matches) == 1:
                ids.append(matches[0])
        key = tuple(sorted(ids)) if len(ids) == 2 else None
        if key and (key in seen or key[0] == key[1]):
            raise ValueError(f"Duplicate or self-referential label: {pair['id']}")
        if key:
            seen.add(key)
        resolved.append((pair["id"], label, key))
    return resolved


def candidate_pool(result, vectors, settings, reviewed_keys):
    """Count production-eligible candidates, retaining evidence only for reviewed pairs."""
    count = 0
    reviewed = {}
    for scope, questions in sorted(template_scopes(result).items()):
        for pair, score in find_candidates(questions, vectors, settings):
            evidence = template_group_evidence(scope, questions, pair)
            if evidence is None:
                continue
            count += 1
            if pair in reviewed_keys:
                reviewed[pair] = (score, scope, pair, evidence)
    return count, reviewed


def measure_retrieval(reference, candidates, *, candidate_count):
    positives = [(name, pair) for name, label, pair in reference if label == "same_template"]
    retrieved = sum(pair in candidates for _, pair in positives)
    resolved = sum(pair is not None for _, pair in positives)
    return {
        "candidate_count": candidate_count,
        "known_template_matches": len(positives),
        "resolved_template_matches": resolved,
        "retrieved_template_matches": retrieved,
        "recall_on_resolved_matches": retrieved / resolved if resolved else None,
        "end_to_end_retrieval_recall": retrieved / len(positives) if positives else None,
        "missed_by_retrieval": [name for name, pair in positives if pair and pair not in candidates],
        "missing_from_extraction": [name for name, _, pair in reference if pair is None],
    }


def measure_claude(reference, result, vectors, settings, classify, *, deadline=float("inf")):
    keys = {key for _, _, key in reference if key is not None}
    reviewed = set()
    requests = 0

    def review(payload):
        nonlocal requests
        requests += 1
        response = classify(payload)
        reviewed.update(keys.intersection(combinations(sorted(q["id"] for q in payload["questions"]), 2)))
        return response

    output = {**result, "warnings": []}
    output.pop("template_groups", None)
    review_candidate_templates(output, vectors, settings, review, deadline=deadline)
    accepted = {
        pair
        for group in output.get("template_groups", ())
        for pair in combinations(group["question_ids"], 2)
        if pair in keys
    }
    decision = {key: key in accepted for key in reviewed}
    false_accepts, false_rejects = [], []
    true_accepts = true_rejects = 0
    for name, label, key in reference:
        if key not in decision or label == "insufficient_evidence":
            continue
        if label == "same_template":
            if decision[key]:
                true_accepts += 1
            else:
                false_rejects.append(name)
        elif decision[key]:
            false_accepts.append(name)
        else:
            true_rejects += 1
    predicted = true_accepts + len(false_accepts)
    actual = true_accepts + len(false_rejects)
    return {
        "review_requests": requests,
        "review_incomplete": bool(output["warnings"]),
        "evaluated_pairs": predicted + true_rejects + len(false_rejects),
        "true_accepts": true_accepts, "true_rejects": true_rejects,
        "false_accepts": false_accepts, "false_rejects": false_rejects,
        "precision_on_reviewed_pairs": true_accepts / predicted if predicted else None,
        "recall_on_reviewed_pairs": true_accepts / actual if actual else None,
    }


def prepare(papers, *, budget):
    deadline = monotonic() + budget

    def time_left():
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError("Paper extraction exceeded the evaluation time budget.")
        return min(90, remaining)

    def route(task, schema, inputs, document=None):
        return ask_claude(task, schema, inputs, document, timeout=time_left())

    result = analyse(
        papers, lambda _stage: time_left(), ask=route, review_templates=False,
        extractor=partial(extract_document, deadline=deadline - min(30, budget / 10)),
    )
    consolidate_topics(result, route)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--check-sources", type=Path, metavar="CORPUS_ROOT")
    source.add_argument("--prepare", type=Path, metavar="CORPUS_ROOT")
    source.add_argument("--analysis", type=Path, metavar="EXTRACTED_RESULT")
    parser.add_argument("--output", type=Path, help="Save extracted result or evaluation report here.")
    parser.add_argument("--thresholds", type=float, nargs="+", default=[0.55, 0.65, 0.75])
    parser.add_argument("--review-at", type=float, nargs=2, metavar=("QUESTION_MIN", "ANSWER_MIN"))
    parser.add_argument("--budget-seconds", type=int, default=600)
    args = parser.parse_args()
    cutoffs = args.thresholds + (args.review_at or [])
    if not all(-1 <= cutoff <= 1 for cutoff in cutoffs) or args.budget_seconds < 1:
        parser.error("Thresholds must be between -1 and 1 and the budget must be positive.")
    reference = json.loads(args.reference.read_text(encoding="utf-8-sig"))

    if args.check_sources is not None:
        papers = load_corpus(reference, args.check_sources)
        report = {"source_papers": len(papers), "source_pair_labels": len(reference["pairs"])}
    elif args.prepare is not None:
        if args.output is None:
            parser.error("--prepare requires --output to save the private snapshot.")
        if not claude_configured():
            parser.error("--prepare requires ANTHROPIC_API_KEY.")
        report = prepare(load_corpus(reference, args.prepare), budget=args.budget_seconds)
    else:
        if args.review_at and not claude_configured():
            parser.error("--review-at requires ANTHROPIC_API_KEY.")
        result = json.loads(args.analysis.read_text(encoding="utf-8-sig"))
        resolved = resolve_reference(reference["pairs"], result)
        keys = {pair for _, _, pair in resolved if pair is not None}
        vectors = build_vectors(
            result["questions"], result["logic_patterns"], budget_seconds=args.budget_seconds,
        )
        if not vectors.questions.question_ids and not vectors.answers.question_ids:
            parser.error("No vectors were generated. Check that the extracted result contains readable questions.")
        grid = sorted(set(product(args.thresholds, repeat=2)) | ({tuple(args.review_at)} if args.review_at else set()))
        report = {"embedding_model": EMBEDDING_MODEL, "missing_vectors": vectors.missing_count, "thresholds": []}
        for question_min, answer_min in grid:
            settings = CandidateSettings(question_min, answer_min)
            count, candidates = candidate_pool(result, vectors, settings, keys)
            row = dict(question_min=question_min, answer_min=answer_min, **measure_retrieval(
                resolved, candidates, candidate_count=count,
            ))
            if args.review_at == [question_min, answer_min]:
                row["claude"] = measure_claude(
                    resolved, result, vectors, settings,
                    lambda payload: ask_claude("template_groups", RESPONSE_SCHEMA, payload),
                    deadline=monotonic() + args.budget_seconds,
                )
            report["thresholds"].append(row)
    output = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(output + "\n")
        print(f"Saved {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()
