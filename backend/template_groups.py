"""Add Claude-confirmed template groups to an extracted analysis result."""

import hashlib
import json
import sys
from collections import Counter, defaultdict

from .claude import ClaudeError, ask_claude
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
            "topic": topic,
            "template": template,
            "question_ids": list(members),
        })
    return sorted(groups, key=lambda group: group["id"])


def add_template_groups(result, classify=request_claude_templates):
    """Enrich a validated result. The existing questions and logic links are unchanged."""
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
        topic = (question.get("topic") or "").strip()
        if (question["paper_id"] not in paper_ids or question["question_status"] != "readable"
                or not subject or not topic or not (question.get("question") or "").strip()
                or question["id"] in needs_evidence):
            continue
        evidence = {key: question.get(key) for key in ("id", "paper_id", "stem", "question", "marks")}
        if question.get("answer_status") == "matched":
            evidence.update(answer=question.get("answer"), answer_kind=question.get("answer_kind"))
        scopes[subject, topic][question["id"]] = evidence

    groups = []
    for (subject, topic), questions in sorted(scopes.items()):
        if len({question["paper_id"] for question in questions.values()}) < 2:
            continue
        scope = {"subject": subject, "topic": topic, "questions": list(questions.values())}
        groups.extend(validated_groups(classify(scope), questions, subject, topic))
    return {**result, "template_groups": groups}


if __name__ == "__main__":
    # Optional standalone entry point while the upload worker is being built.
    try:
        result = add_template_groups(json.load(sys.stdin.buffer))
    except TemplateClassificationError as error:
        sys.exit(str(error))
    print(json.dumps(result))
