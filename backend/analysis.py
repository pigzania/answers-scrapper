"""Extract source evidence, match paired schemes, and aggregate revision groups."""

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from io import BytesIO
from time import sleep

from pypdf import PdfReader, PdfWriter
from jsonschema import Draft202012Validator, ValidationError

from .claude import ClaudeError, ask_claude
from .embeddings import worked_answer
from .template_groups import RESPONSE_SCHEMA, TemplateClassificationError, add_template_groups


def obj(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def array(items):
    return {"type": "array", "items": items}


STR = {"type": "string"}
TEXT = {"type": ["string", "null"]}
INT = {"type": "integer"}
NUMBER = {"type": ["integer", "null"]}
BOOL = {"type": "boolean"}
MAX_PDF_PAGES = 100
KINDS = ["worked_solution", "model_response", "answer_key", "rubric"]
EXAM_ID = dict(paper_code=TEXT, paper_number=NUMBER, year=NUMBER)
QUESTIONS = obj(
    school=TEXT, education_level=TEXT, **EXAM_ID,
    parts=array(obj(
        section=TEXT, question_number=TEXT, stem=TEXT, question=TEXT, marks=NUMBER,
        source_pages=array(INT), stem_source_pages=array(INT), evidence_incomplete=BOOL,
    )),
)
ANSWERS = obj(school=TEXT, **EXAM_ID, entries=array(obj(
    section=TEXT, covered_numbers=array(STR), anchor_text=TEXT, answer=TEXT,
    answer_kind={"type": "string", "enum": KINDS}, source_pages=array(INT), unreadable=BOOL,
)))
MATCHES = obj(matches=array(obj(
    question_id=STR, answer_ids=array(STR),
    status={"type": "string", "enum": ["matched", "mismatched", "uncertain", "missing", "unreadable"]},
)))
PAIRING = obj(
    status={"type": "string", "enum": ["compatible", "mismatched", "uncertain"]},
    question_ids=array(STR),
    answer_ids=array(STR),
)
METHODS = obj(
    labels=array(obj(question_id=STR, subject=TEXT, topic=TEXT)),
    methods=array(obj(name=STR, description=STR, steps=array(STR), question_ids=array(STR))),
)
# Claude may confirm that a method matches a supplied catalogue entry.
METHODS["properties"]["methods"]["items"]["properties"]["canonical_id"] = TEXT
METHOD_BATCH_COUNT = 16
METHOD_BATCH_BYTES = 24 * 1024
CATALOGUE_SIZE = 24


@dataclass(frozen=True)
class Pdf:
    filename: str
    data: bytes
    pages: int


@dataclass(frozen=True)
class Pair:
    id: str
    paper: Pdf
    scheme: Pdf | None
    answers_in_paper: bool = False


class NoReadablePapers(RuntimeError):
    pass


def text(value):
    return value.strip() or None if isinstance(value, str) else None


def normalized(value):
    return re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", value or "").casefold())


def number_key(value):
    return re.sub(r"^(?:question|q)(?=\d)", "", normalized(value))


def page_windows(pdf, size=8):
    """Send original PDF windows with one adjacent page on each side for context."""
    if pdf.pages <= size:
        yield pdf.data, 1, 1, pdf.pages, pdf.pages
        return
    reader = PdfReader(BytesIO(pdf.data))
    for first in range(1, pdf.pages + 1, size):
        last = min(first + size - 1, pdf.pages)
        window_start, window_end = max(1, first - 1), min(last + 1, pdf.pages)
        writer = PdfWriter()
        for index in range(window_start - 1, window_end):
            writer.add_page(reader.pages[index])
        output = BytesIO()
        writer.write(output)
        yield output.getvalue(), window_start, first, last, window_end


def source_pages(entry, window_start, first, last, window_end):
    pages = entry.get("source_pages")
    if not isinstance(pages, list) or not pages:
        return []
    if any(type(page) is not int or not window_start <= page <= window_end for page in pages):
        return []
    return sorted(set(pages)) if first <= min(pages) <= last else []


def extract(pdf, is_scheme, ask, on_failure, *, combined=False):
    task, schema, field = ("answer_scheme", ANSWERS, "entries") if is_scheme else ("questions", QUESTIONS, "parts")
    records, metadata = [], []
    for document, start, first, last, end in page_windows(pdf):
        try:
            response = ask(task, schema, {
                "first_page": start, "owned_pages": [first, last],
                "document_mode": "combined" if combined else ("answer_sheet" if is_scheme else "question_paper"),
            }, document)
        except ClaudeError as exc:
            if exc.status in {401, 403, 404}:
                raise
            on_failure(first, last)
            continue
        metadata.append(response)
        # Gemini may recover part of a failed PDF window with smaller requests.
        for failed_first, failed_last in response.get("_failed_ranges", ()):
            on_failure(failed_first, failed_last)
        for record in response[field]:
            pages = source_pages(record, start, first, last, end)
            if pages:
                stem_pages = [
                    page for page in record.get("stem_source_pages", [])
                    if type(page) is int and start <= page <= end
                ]
                records.append({**record, "source_pages": pages, "stem_source_pages": sorted(set(stem_pages))})
    return records, metadata


def agreed_metadata(rows, key):
    values = [row.get(key) for row in rows if row.get(key) is not None]
    return values[0] if values and all(value == values[0] for value in values) else None


def exam_metadata(rows):
    return {key: agreed_metadata(rows, key) for key in (*EXAM_ID, "school")}


def pairing_status(questions, entries, paper_exam, scheme_exam, ask):
    # Only compare printed identifiers, never filenames or missing metadata.
    for key in EXAM_ID:
        left, right = paper_exam.get(key), scheme_exam.get(key)
        if left is None or right is None:
            continue
        if key == "paper_code":
            if normalized(left) and normalized(right) and normalized(left) != normalized(right):
                return "mismatched"
        elif type(left) is int and type(right) is int and left != right:
            return "mismatched"

    def sample(items):
        if len(items) <= 10:
            return items
        return [items[i * (len(items) - 1) // 9] for i in range(10)]

    prompts = [{
        "id": q["id"], "section": q["section"], "number": q["question_number"],
        "question": q["question"][:1000], "stem": (q["stem"] or "")[:1000],
    } for q in questions if q["question_status"] == "readable" and not q["evidence_incomplete"]]
    answers = [{
        "id": f"S{i}", "section": entry["section"], "numbers": entry["covered_numbers"],
        "anchor_text": (entry["anchor_text"] or "")[:1000],
        "answer_excerpt": entry["answer"][:1000],
    } for i, entry in enumerate(entries, 1) if not entry["unreadable"] and text(entry["answer"])]
    if not prompts or not answers:
        return "uncertain"
    required_for_mismatch = min(2, len(prompts))
    question_numbers = {number_key(question["number"]) for question in prompts} - {""}
    shared_numbers = question_numbers & {
        number_key(number) for answer in answers for number in answer["numbers"]
    }
    if not shared_numbers:
        return "insufficient_overlap"
    prompts = sample([question for question in prompts if number_key(question["number"]) in shared_numbers])
    sampled_numbers = {number_key(question["number"]) for question in prompts}
    answers = sample([
        answer for answer in answers
        if any(number_key(number) in sampled_numbers for number in answer["numbers"])
    ])
    decision = ask("pairing", PAIRING, {
        "paper_identifiers": paper_exam, "scheme_identifiers": scheme_exam,
        "questions": prompts, "answers": answers,
    })
    question_ids, answer_ids = set(decision["question_ids"]), set(decision["answer_ids"])
    # A single conflicting entry in a multi-part paper belongs in the per-question review.
    required = required_for_mismatch if decision["status"] == "mismatched" else 1
    cited_question_numbers = {number_key(q["number"]) for q in prompts if q["id"] in question_ids}
    cited_answer_numbers = {
        number_key(number) for a in answers if a["id"] in answer_ids for number in a["numbers"]
    }
    if (decision["status"] in {"compatible", "mismatched"}
            and cited_question_numbers and cited_question_numbers <= cited_answer_numbers
            and len(question_ids) >= required and len(answer_ids) >= required
            and question_ids <= {q["id"] for q in prompts}
            and answer_ids <= {a["id"] for a in answers}):
        return decision["status"]
    return "uncertain"


def deduplicate(pairs):
    groups = defaultdict(list)
    for pair in pairs:
        groups[hashlib.sha256(pair.paper.data).digest()].append(pair)
    canonical, duplicates, conflicts = {}, {}, set()
    for copies in groups.values():
        primary = next((pair for pair in copies if pair.scheme), copies[0])
        schemes = {hashlib.sha256(pair.scheme.data).digest() for pair in copies if pair.scheme}
        canonical[primary.id] = primary
        duplicates.update({pair.id: primary.id for pair in copies if pair.id != primary.id})
        if len(schemes) > 1:
            conflicts.add(primary.id)
    return canonical, duplicates, conflicts


def question_records(parts, paper_id):
    seen = set()
    questions = []
    for part in parts:
        number = text(part.get("question_number"))
        section = text(part.get("section"))
        pages = part["source_pages"]
        question = text(part.get("question"))
        # Keep unlabeled subparts distinct when their wording differs.
        identity = (normalized(section), number_key(number), None if number else (pages[0], question))
        if identity in seen:
            continue
        seen.add(identity)
        marks = part.get("marks")
        questions.append({
            "id": f"{paper_id}-Q{len(questions) + 1}", "paper_id": paper_id,
            "question_number": number or "", "section": section,
            "stem": text(part.get("stem")), "question": question,
            "question_status": "readable" if question else "unreadable",
            "source_page": pages[0], "source_pages": pages, "stem_source_pages": part["stem_source_pages"],
            "marks": marks if type(marks) is int and marks >= 0 else None,
            "evidence_incomplete": bool(part.get("evidence_incomplete")),
            "subject": None, "topic": None, "answer": None, "answer_kind": None,
            "answer_status": "missing", "answer_source_page": None, "answer_source_pages": [],
            "classification_status": "unclassified", "logic_ids": [],
        })
    return questions


def match_answers(questions, answers, ask):
    entries = {f"S{i}": entry for i, entry in enumerate(answers, 1)}
    by_number = defaultdict(list)
    for entry_id, entry in entries.items():
        for number in set(map(number_key, entry["covered_numbers"])) - {""}:
            by_number[number].append(entry_id)
    eligible = {}
    jobs = []
    for q in questions:
        if q["question_status"] != "readable":
            continue
        label = number_key(q["question_number"])
        candidates = [
            entry_id for entry_id in by_number[label]
            if not q["section"] or not entries[entry_id]["section"]
            or normalized(q["section"]) == normalized(entries[entry_id]["section"])
        ]
        if candidates:
            eligible[q["id"]] = set(candidates)
            jobs.append({
                "question_id": q["id"], "number": q["question_number"], "section": q["section"],
                "question": q["question"], "stem": q["stem"],
                "candidates": [{"id": entry_id, **entries[entry_id]} for entry_id in candidates],
            })
    by_id = {q["id"]: q for q in questions}
    failures = 0
    for start in range(0, len(jobs), 16):
        batch = jobs[start:start + 16]
        batch_ids = {item["question_id"] for item in batch}
        try:
            decisions = ask("matching", MATCHES, {"parts": batch})["matches"]
        except ClaudeError:
            failures += 1
            for id_ in batch_ids:
                by_id[id_]["answer_status"] = "uncertain"
            continue
        counts = Counter(item["question_id"] for item in decisions)
        for id_ in batch_ids:
            by_id[id_]["answer_status"] = "uncertain"
        for decision in decisions:
            qid = decision["question_id"]
            if qid not in batch_ids or counts[qid] != 1:
                continue
            question = by_id[qid]
            status, ids = decision["status"], decision["answer_ids"]
            if status != "matched":
                if not ids and status in {"mismatched", "uncertain", "missing", "unreadable"}:
                    question["answer_status"] = status
                continue
            if not ids or len(set(ids)) != len(ids) or not set(ids) <= eligible[qid]:
                continue
            matched = [entries[id_] for id_ in ids]
            if any(entry["unreadable"] or not text(entry["answer"]) for entry in matched):
                question["answer_status"] = "unreadable"
                continue
            pages = sorted({page for entry in matched for page in entry["source_pages"]})
            kind = matched[0]["answer_kind"]
            if kind not in KINDS or any(entry["answer_kind"] != kind for entry in matched):
                continue
            question.update(
                answer="\n\n".join(entry["answer"].strip() for entry in matched),
                answer_status="matched", answer_kind=kind,
                answer_source_page=pages[0], answer_source_pages=pages,
            )
    return failures


def method_batches(evidence, failed):
    """Keep each request small without silently trimming question evidence."""
    batch, size = [], 0
    for question in evidence:
        length = len(json.dumps(question, ensure_ascii=False).encode("utf-8")) + 2
        if length > METHOD_BATCH_BYTES:
            failed.add(question["id"])
            continue
        if batch and (len(batch) == METHOD_BATCH_COUNT or size + length > METHOD_BATCH_BYTES):
            yield batch
            batch, size = [], 0
        batch.append(question)
        size += length
    if batch:
        yield batch


METHOD_RATE_LIMIT_WAIT = 30


def method_catalogue(patterns, batch):
    def terms(value):
        return set(re.findall(r"[^\W\d_]{3,}", value.casefold()))

    question_terms = terms(" ".join(q["question"] or "" for q in batch))
    solution_terms = terms(" ".join(worked_answer(q) or "" for q in batch))

    def relevance(item):
        name_terms = terms(item["name"])
        step_terms = terms(" ".join(item["steps"]))
        return len(question_terms & name_terms) + 2 * len(solution_terms & (name_terms | step_terms))

    entries = sorted(reversed(patterns.values()), key=relevance, reverse=True)
    return [
        {"id": item["id"], "name": item["name"][:180], "description": item["description"][:250],
         "steps": [step[:160] for step in item["steps"][:6]]}
        for item in entries[:CATALOGUE_SIZE]
    ]


def classify_methods(questions, ask, *, failed=None, prior=None):
    """Keep batch state private to one analysis and retry failed batches once."""
    if failed is None:
        failed = set()
    new_questions = {q["id"]: q for q in questions if q["question_status"] == "readable"}
    by_id = {q["id"]: q for q in prior["questions"]} if prior else {}
    by_id.update(new_questions)
    fields = ("id", "question", "stem", "answer", "answer_kind", "answer_status", "evidence_incomplete")
    batches = list(method_batches(
        ({key: q.get(key) for key in fields} for q in new_questions.values()), failed,
    ))
    patterns = {
        entry["id"]: {**entry, "members": set(entry["question_ids"])}
        for entry in (prior["logic_patterns"] if prior else [])
    }
    identities = {
        (normalized(entry["name"]), tuple(normalized(step) for step in entry["steps"])): entry["id"]
        for entry in patterns.values()
    }
    next_method_id = len(patterns) + 1
    validator = Draft202012Validator(METHODS)

    def run(batch):
        nonlocal next_method_id
        ids = {item["id"] for item in batch}
        catalogue = method_catalogue(patterns, batch)
        offered = {item["id"] for item in catalogue}
        response = ask("methods", METHODS, {"questions": batch, "canonical_methods": catalogue})
        validator.validate(response)
        if Counter(item["question_id"] for item in response["labels"]) != Counter(ids):
            raise ClaudeError("Claude did not label every question in the batch.")
        if any(not set(method["question_ids"]) <= ids for method in response["methods"]):
            raise ClaudeError("Claude returned a question ID outside its batch.")

        for label in response["labels"]:
            by_id[label["question_id"]].update(subject=text(label["subject"]), topic=text(label["topic"]))
        for method in response["methods"]:
            name, description = text(method["name"]), text(method["description"])
            steps = [step.strip() for step in method["steps"] if step.strip()]
            members = set(method["question_ids"])
            if not name or not description or not steps or not members:
                continue
            if any(by_id[qid]["evidence_incomplete"] for qid in members):
                continue
            identity = (normalized(name), tuple(normalized(step) for step in steps))
            canonical = method.get("canonical_id")
            pattern_id = identities.get(identity)
            if pattern_id is None:
                if canonical in offered:
                    pattern_id = canonical
                else:
                    while f"L{next_method_id}" in patterns:
                        next_method_id += 1
                    pattern_id = f"L{next_method_id}"
                    next_method_id += 1
            identities[identity] = pattern_id
            if pattern_id not in patterns:
                patterns[pattern_id] = dict(
                    id=pattern_id, name=name, description=description, steps=steps, members=set(),
                )
            patterns[pattern_id]["members"].update(members)

    for attempt in range(2):
        retry = []
        for i, batch in enumerate(batches):
            try:
                run(batch)
            except ClaudeError as error:
                if error.status in {401, 403, 404}:
                    failed.update(item["id"] for pending in retry + batches[i:] for item in pending)
                    retry = []
                    break
                if error.status == 429:
                    wait = error.retry_after if error.retry_after is not None else 1
                    if attempt == 0 and wait <= METHOD_RATE_LIMIT_WAIT:
                        retry.extend(batches[i:])
                        sleep(wait)
                    else:
                        failed.update(item["id"] for pending in retry + batches[i:] for item in pending)
                        retry = []
                    break
                if attempt == 0 and (error.status is None or error.status >= 500):
                    retry.append(batch)
                else:
                    failed.update(item["id"] for item in batch)
            except ValidationError:
                if attempt == 0:
                    retry.append(batch)
                else:
                    failed.update(item["id"] for item in batch)
        batches = retry

    for entry in patterns.values():
        members = sorted(entry.pop("members"))
        topic = {by_id[id_]["topic"] for id_ in members}
        entry.update(
            question_ids=members, frequency=len(members),
            distinct_paper_count=len({by_id[id_]["paper_id"] for id_ in members}),
            topic=next(iter(topic)) if len(topic) == 1 else None,
        )
        for id_ in members:
            if id_ in new_questions:
                new_questions[id_]["logic_ids"].append(entry["id"])
                new_questions[id_]["classification_status"] = "confirmed"
    for q in new_questions.values():
        if q["evidence_incomplete"] or q["id"] in failed:
            q["classification_status"] = "uncertain"
    return list(patterns.values())


def analyse(pairs, stage, ask=ask_claude, *, review_templates=True, extractor=extract,
            prior=None, combined_planner=None):
    warnings, questions, papers, schemes = [], [], [], {}
    _, duplicates, conflicts = deduplicate(pairs)
    prior_fingerprints = {
        paper["paper_sha256"]: paper["id"]
        for paper in (prior["papers"] if prior else [])
        if paper["status"] == "analysed" and paper.get("paper_sha256")
    }

    def warn(code, message, paper_id=None, question_id=None):
        warnings.append(dict(code=code, message=message, paper_id=paper_id, question_id=question_id))

    fingerprints = {pair.id: hashlib.sha256(pair.paper.data).hexdigest() for pair in pairs}
    sections = {}
    combined = [
        pair for pair in pairs if pair.answers_in_paper
        and pair.id not in duplicates and fingerprints[pair.id] not in prior_fingerprints
    ]
    if combined_planner and combined:
        stage("locating_sections")
        for pair in combined:
            sections[pair.id] = layout = combined_planner(pair.paper, ask)
            if layout.uncertain:
                warn("combined_layout_uncertain", "The question and answer sections could not be separated on some pages. Those pages were checked for both.", pair.id)

    def extract_section(pair, is_scheme, on_failure):
        options = {"combined": pair.answers_in_paper}
        layout = sections.get(pair.id)
        if layout is not None:
            options["requested"] = layout.answers if is_scheme else layout.questions
        return extractor(pair.scheme if is_scheme else pair.paper, is_scheme, ask, on_failure, **options)

    stage("extracting")
    answer_sources = []
    for pair in pairs:
        fingerprint = fingerprints[pair.id]
        paper = dict(
            id=pair.id, filename=pair.paper.filename, answer_scheme_filename=pair.scheme.filename if pair.scheme else None,
            status="failed", duplicate_of=prior_fingerprints.get(fingerprint) or duplicates.get(pair.id), school=None,
            paper_sha256=fingerprint,
            year=None, subject=None,
            answer_scheme_status="unverified" if pair.scheme else "missing",
            answers_in_paper=pair.answers_in_paper,
        )
        layout = sections.get(pair.id)
        if layout is not None and layout.answer_start is not None:
            paper["answer_section_start_page"] = layout.answer_start
        papers.append(paper)
        if paper["duplicate_of"]:
            paper["status"] = "duplicate"
            warn("duplicate_paper", "An identical question paper was excluded from counts.", pair.id)
            continue
        parts, metadata = extract_section(pair, False, lambda a, b: warn(
            "unreadable_page", f"Question pages {a}–{b} could not be extracted.", pair.id,
        ))
        if not parts:
            warn("unreadable_paper", "No question parts were extracted from this paper.", pair.id)
            continue
        paper.update(status="analysed", **{
            k: agreed_metadata(metadata, k) for k in ("school", "year")
        })
        records = question_records(parts, pair.id)
        questions.extend(records)
        for q in records:
            if q["evidence_incomplete"]:
                warn("unreadable_page", "A source page or diagram may be incomplete.", pair.id, q["id"])
        if pair.id in conflicts:
            warn("conflicting_schemes", "Identical papers have different answer schemes. Answers were withheld.", pair.id)
        elif not pair.scheme:
            warn("missing_scheme", "This paper has no uploaded answer scheme.", pair.id)
        elif any(q["question_status"] == "readable" for q in records):
            answer_sources.append((pair, exam_metadata(metadata)))
    if (not any(q["question_status"] == "readable" for q in questions)
            and not (prior and all(paper["status"] == "duplicate" for paper in papers))):
        raise NoReadablePapers("No readable questions were extracted from the uploaded PDFs.")

    stage("extracting_schemes")
    for pair, paper_exam in answer_sources:
        entries, scheme_metadata = extract_section(pair, True, lambda a, b: warn(
            "unreadable_scheme", f"Answer scheme pages {a}–{b} could not be extracted.", pair.id,
        ))
        schemes[pair.id] = (entries, paper_exam, exam_metadata(scheme_metadata))

    stage("matching")
    for paper in papers:
        paper_id = paper["id"]
        if paper_id not in schemes:
            continue
        entries, paper_exam, scheme_exam = schemes[paper_id]
        records = [q for q in questions if q["paper_id"] == paper_id]
        readable = [q for q in records if q["question_status"] == "readable"]
        try:
            verdict = pairing_status(records, entries, paper_exam, scheme_exam, ask)
        except ClaudeError:
            verdict = "uncertain"
        failures = 0 if verdict == "mismatched" else match_answers(records, entries, ask)
        mismatches = [q for q in readable if q["answer_status"] == "mismatched"]
        if verdict == "mismatched" or (readable and len(mismatches) == len(readable)):
            paper["answer_scheme_status"] = "mismatched"
            for q in readable:
                q.update(answer_status="mismatched", answer=None, answer_kind=None,
                         answer_source_page=None, answer_source_pages=[])
            warn("mismatched_scheme", "This answer sheet does not match the question paper. Its answers were withheld.", paper_id)
        elif mismatches:
            warn("partially_mismatched_scheme", "Some entries in this answer sheet conflict with the questions. Those answers were withheld.", paper_id)
        elif any(q["answer_status"] == "matched" for q in readable):
            paper["answer_scheme_status"] = "matched"
        elif verdict == "insufficient_overlap":
            warn(
                "unverified_scheme",
                "Couldn’t verify this answer sheet because the extracted question numbers do not overlap.",
                paper_id,
            )
        elif failures:
            warn("unverified_scheme", "Answer matching could not finish, so this sheet is still unverified.", paper_id)
        else:
            warn(
                "unverified_scheme",
                "No matching answer entries could be verified in this PDF. Check that it contains the correct answer sheet."
                if paper["answers_in_paper"] else
                "No answers could be verified from this sheet. Check that it belongs to this paper and is readable.",
                paper_id,
            )
        if failures:
            warn("matching_unavailable", "Answer matching could not finish for some questions.", paper_id)

    stage("classifying")
    failed = set()
    patterns = classify_methods(questions, ask, failed=failed, prior=prior)
    classified_count = sum(q["question_status"] == "readable" and q["id"] not in failed for q in questions)
    if failed:
        if classified_count:
            warn("classification_partial", f"Classification finished for {classified_count} questions. {len(failed)} could not be classified.")
        elif prior:
            warn("classification_partial", "Subject, topic, and method classification could not finish for the new batch.")
        else:
            warn("classification_unavailable", "Subject, topic, and method classification could not finish.")

    for paper in papers:
        subjects = {q["subject"] for q in questions if q["paper_id"] == paper["id"] and q["subject"]}
        if len(subjects) == 1:
            paper["subject"] = next(iter(subjects))

    result = dict(schema_version="1.0", papers=papers, questions=questions, logic_patterns=patterns, warnings=warnings)
    if prior:
        for key in ("papers", "questions", "warnings"):
            result[key] = prior[key] + result[key]
        if prior.get("template_groups") is not None:
            result["template_groups"] = prior["template_groups"]
    if classified_count and review_templates:
        def classify_templates(scope):
            if (len(scope["questions"]) > 32
                    or len(json.dumps(scope, ensure_ascii=False).encode("utf-8")) > 64 * 1024):
                raise TemplateClassificationError("The template scope is too large for one request.")
            return ask("template_groups", RESPONSE_SCHEMA, scope)

        try:
            result = add_template_groups(result, classify_templates)
        except (ClaudeError, TemplateClassificationError):
            warn("templates_unavailable", "Repeated-template classification could not finish.")
    stage("aggregating")
    return result
