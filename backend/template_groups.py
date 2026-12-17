"""Add Claude-confirmed template groups to an extracted analysis result."""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from heapq import nsmallest
from itertools import combinations
from time import monotonic

from .claude import ClaudeError, ask_claude
from .similarity import CandidateSearchTimeout, find_candidates
from .topics import topic_of

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "groups": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "template": {"type": "string"},
                    "question_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["template", "question_ids"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["groups"],
    "additionalProperties": False,
}


class TemplateClassificationError(RuntimeError):
    """Claude template data was unavailable, so a completed empty list would be misleading."""


def request_claude_templates(scope):
    """Use the deployment's Claude model and the Messages API's JSON schema mode."""
    try:
        return ask_claude("template_groups", RESPONSE_SCHEMA, scope)
    except ClaudeError as error:
        raise TemplateClassificationError(str(error)) from None


def validated_groups(response, questions, subject, topic):
    if not isinstance(response, dict) or not isinstance(response.get("groups"), list):
        raise TemplateClassificationError("Claude returned an invalid template result.")
    candidates = []
    for entry in response["groups"]:
        if not isinstance(entry, dict):
            continue
        template = entry.get("template")
        ids = entry.get("question_ids")
        if not isinstance(template, str) or not 0 < len(template.strip()) <= 320:
            continue
        if not isinstance(ids, list) or not all(isinstance(qid, str) and qid in questions for qid in ids):
            continue
        members = tuple(sorted(set(ids)))
        if len(members) != len(ids) or len({questions[qid]["paper_id"] for qid in members}) < 2:
            continue
        candidates.append((template.strip(), members))

    membership = Counter(qid for _, members in candidates for qid in members)
    groups = []
    for template, members in candidates:
        if any(membership[qid] != 1 for qid in members):
            continue
        digest = hashlib.sha256(json.dumps(members).encode()).hexdigest()[:24]
        groups.append({
            "id": f"template_{digest}",
            "subject": subject,
            "topic": topic or questions[members[0]].get("topic") or "Unclassified",
            "template": template,
            "question_ids": list(members),
        })
    return sorted(groups, key=lambda group: group["id"])


def template_scopes(result, *, across_topics=False):
    """Collect the original evidence eligible for repeated-template review."""
    paper_ids = {
        paper["id"] for paper in result["papers"]
        if paper["status"] == "analysed" and not paper.get("duplicate_of")
    }
    needs_evidence = {
        warning["question_id"] for warning in result.get("warnings", [])
        if warning.get("question_id") and warning.get("code") in {"diagram_unavailable", "unreadable_page"}
    }
    scopes = defaultdict(dict)
    for question in result["questions"]:
        subject = (question.get("subject") or "").strip()
        topic = topic_of(question)
        if (question["paper_id"] not in paper_ids or question["question_status"] != "readable"
                or not subject or (not topic and not across_topics) or not (question.get("question") or "").strip()
                or question["id"] in needs_evidence):
            continue
        evidence = {key: question.get(key) for key in ("id", "paper_id", "stem", "question", "marks")}
        if question.get("answer_status") == "matched":
            evidence.update(answer=question.get("answer"), answer_kind=question.get("answer_kind"))
        if across_topics:
            evidence["topic"] = topic
        scopes[subject, "" if across_topics else topic][question["id"]] = evidence
    return scopes


def add_template_groups(result, classify=request_claude_templates):
    """Enrich a validated result using the standalone topic review."""
    groups = []
    for (subject, topic), questions in sorted(template_scopes(result).items()):
        if len({question["paper_id"] for question in questions.values()}) < 2:
            continue
        scope = {"subject": subject, "topic": topic, "questions": list(questions.values())}
        groups.extend(validated_groups(classify(scope), questions, subject, topic))
    return {**result, "template_groups": groups}


QUESTIONS_PER_REVIEW = 8
REQUEST_EVIDENCE_LIMIT = 48 * 1024


def template_group_evidence(scope, questions, members):
    evidence = dict(subject=scope[0], topic=scope[1], questions=[questions[qid] for qid in members])
    if len(json.dumps(evidence, ensure_ascii=False).encode("utf-8")) <= REQUEST_EVIDENCE_LIMIT:
        return evidence
    return None


def _review_neighborhoods(scopes, ranked, prior_groups):
    """Group strong neighbors once and retain uncovered links for overlapping requests."""
    confirmed_neighbors = defaultdict(set)
    for group in prior_groups:
        for qid in group["question_ids"]:
            confirmed_neighbors[qid].update(group["question_ids"])
    neighbors = defaultdict(lambda: defaultdict(dict))
    for score, scope, (left, right) in ranked:
        neighbors[scope][left][right] = neighbors[scope][right][left] = score

    for _, scope, (left, right) in ranked:
        links = neighbors[scope]
        if right not in links[left]:
            continue
        questions = scopes[scope]
        members = [left, right]
        payload = template_group_evidence(scope, questions, members)
        while len(members) < QUESTIONS_PER_REVIEW:
            candidates = defaultdict(list)
            for member in members:
                for qid, score in links[member].items():
                    if qid not in members:
                        candidates[qid].append(score)
            context = {
                qid for member in members for qid in confirmed_neighbors[member]
                if qid in questions and qid not in members and qid not in candidates
            }
            strongest = sorted(candidates, key=lambda qid: (-len(candidates[qid]), -max(candidates[qid]), qid))
            for qid in [*strongest, *sorted(context)]:
                expanded = template_group_evidence(scope, questions, [*members, qid])
                if expanded is not None:
                    members.append(qid)
                    payload = expanded
                    break
            else:
                break

        for a, b in combinations(members, 2):
            links[a].pop(b, None)
            links[b].pop(a, None)
        yield scope, members, payload


def review_candidate_templates(result, vectors, settings, classify, *, deadline=float("inf"), new_question_ids=None):
    """Review groups of threshold neighbors and retain only explicit Claude matches."""
    prior_groups = result.get("template_groups") or []
    scopes = template_scopes(result, across_topics=new_question_ids is not None)
    incomplete = vectors.missing_count > 0

    def candidates():
        nonlocal incomplete
        try:
            for scope, questions in sorted(scopes.items()):
                for pair, score in find_candidates(
                    questions, vectors, settings, deadline=deadline, new_question_ids=new_question_ids,
                ):
                    if template_group_evidence(scope, questions, pair) is None:
                        incomplete = True
                        continue
                    yield score, scope, pair
        except CandidateSearchTimeout:
            incomplete = True

    def priority(item):
        return -item[0], item[1], item[2]

    if settings.max_pairs is None:
        ranked = sorted(candidates(), key=priority)
    else:
        ranked = nsmallest(settings.max_pairs + 1, candidates(), key=priority)
        incomplete |= len(ranked) > settings.max_pairs
        ranked = ranked[:settings.max_pairs]

    confirmed = {group["id"]: group for group in prior_groups}
    for (subject, topic), members, payload in _review_neighborhoods(scopes, ranked, prior_groups):
        if monotonic() >= deadline:
            incomplete = True
            break
        questions = scopes[subject, topic]
        try:
            response = classify(payload)
            groups = validated_groups(response, {qid: questions[qid] for qid in members}, subject, topic)
            incomplete |= len(groups) != len(response["groups"])
        except (ClaudeError, TemplateClassificationError):
            incomplete = True
            break
        for group in groups:
            # An append may reconfirm a historical group while reviewing a new neighbor.
            if new_question_ids is None or new_question_ids.intersection(group["question_ids"]):
                confirmed.setdefault(group["id"], group)

    # An overlapping batch can confirm a subset of an already verified group.
    # Keep maximal confirmations without inferring a union across separate reviews.
    groups = []
    memberships = defaultdict(list)
    for group in sorted(confirmed.values(), key=lambda item: (-len(item["question_ids"]), item["id"])):
        members = frozenset(group["question_ids"])
        anchor = min(members, key=lambda qid: (len(memberships[qid]), qid))
        if any(members <= prior for prior in memberships[anchor]):
            continue
        groups.append(group)
        for qid in members:
            memberships[qid].append(members)
    if incomplete:
        result["warnings"].append(dict(
            code="templates_partial" if groups else "templates_unavailable",
            message="Repeated-template review covered only part of this analysis."
            if groups else "Repeated-template review could not complete for this analysis.",
            paper_id=None, question_id=None,
        ))
    if groups or not incomplete:
        result["template_groups"] = groups


if __name__ == "__main__":
    # Optional standalone entry point while the upload worker is being built.
    try:
        result = add_template_groups(json.load(sys.stdin.buffer))
    except TemplateClassificationError as error:
        sys.exit(str(error))
    print(json.dumps(result))
