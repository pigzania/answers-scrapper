"""Consolidate question-bank topics using the distinct labels for each subject."""

from collections import Counter, defaultdict

from .claude import ClaudeError


TOPIC_GROUP_SCHEMA = {
    "type": "object",
    "properties": {
        "labels": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "topic_group": {"type": "string"}},
                "required": ["id", "topic_group"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["labels"],
    "additionalProperties": False,
}
LABELS_PER_REQUEST = 48
MAX_TOPIC_LENGTH = 72


def topic_of(question):
    return (question.get("topic_group") or question.get("topic") or "").strip()


def consolidate_topics(result, ask):
    by_subject = defaultdict(lambda: defaultdict(list))
    for question in result["questions"]:
        subject = (question.get("subject") or "").strip()
        topic = (question.get("topic") or "").strip()
        if subject and topic:
            by_subject[subject][topic].append(question)

    for subject, labels in sorted(by_subject.items()):
        if len(labels) < 2:
            continue
        ordered = sorted(labels, key=str.casefold)
        known_groups = Counter(
            q["topic_group"]
            for questions in labels.values() for q in questions if q.get("topic_group")
        )
        for offset in range(0, len(ordered), LABELS_PER_REQUEST):
            ids = {
                str(i): label for i, label in enumerate(ordered[offset:offset + LABELS_PER_REQUEST], 1)
            }
            try:
                response = ask("topic_groups", TOPIC_GROUP_SCHEMA, {
                    "subject": subject,
                    "existing_topics": [label for label, _ in known_groups.most_common(LABELS_PER_REQUEST)],
                    "labels": [
                        {"id": id_, "label": label, "question_count": len(labels[label])}
                        for id_, label in ids.items()
                    ],
                })
            except ClaudeError:
                break
            mappings = response.get("labels") if isinstance(response, dict) else None
            if not isinstance(mappings, list):
                continue
            returned = Counter(row.get("id") for row in mappings
                               if isinstance(row, dict) and isinstance(row.get("id"), str))
            for row in mappings:
                if not isinstance(row, dict):
                    continue
                id_, name = row.get("id"), row.get("topic_group")
                if not (isinstance(id_, str) and id_ in ids and returned[id_] == 1 and isinstance(name, str)):
                    continue
                group = " ".join(name.split())
                if not 0 < len(group) <= MAX_TOPIC_LENGTH:
                    continue
                group = next((known for known in known_groups if known.casefold() == group.casefold()), group)
                known_groups[group] += len(labels[ids[id_]])
                for question in labels[ids[id_]]:
                    question["topic_group"] = group

    questions_by_id = {question["id"]: question for question in result["questions"]}
    for pattern in result["logic_patterns"]:
        topics = {topic_of(questions_by_id[qid]) for qid in pattern["question_ids"]}
        pattern["topic"] = next(iter(topics)) if len(topics) == 1 and "" not in topics else None
    for group in result.get("template_groups") or []:
        topics = [topic_of(questions_by_id[qid]) for qid in group["question_ids"] if qid in questions_by_id]
        counts = Counter(topic for topic in topics if topic)
        if counts:
            group["topic"] = counts.most_common(1)[0][0]
