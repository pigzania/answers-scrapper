"""Extract question and marking evidence from individual PDF pages with Claude."""

import re
from io import BytesIO
from itertools import groupby
from time import monotonic

from jsonschema import Draft202012Validator, ValidationError
from pypdf import PdfReader, PdfWriter

from .analysis import ANSWERS, NUMBER, QUESTIONS, STR, TEXT, array, number_key, obj, source_pages, text
from .claude import ClaudeError, ask_claude


PAGE_AUDIT = obj(
    kind={"type": "string", "enum": ["assessment_content", "no_assessment_content", "unreadable"]},
    visible_labels=array(STR),
)
DOCUMENT_METADATA = dict(school=TEXT, year=NUMBER, paper_number=NUMBER)
FULL_LABEL = re.compile(r"^(?:q(?:uestion)?\s*)?(\d+)((?:\s*\([a-z0-9]+\))*)$", re.I)
PART_LABEL = re.compile(r"^(?:\(\s*[a-z0-9]+\s*\)\s*)+$", re.I)
PRINTED_PART = re.compile(r"(?<!\w)\d{1,3}\s*\(\s*(?:[a-z]|[ivx]+)\s*\)", re.I)
ANSWER_RETRY_LOOKBACK = 3


def selected_pages(pdf, requested):
    pages = sorted(set(requested))
    if not pages or pages[0] < 1 or pages[-1] > pdf.pages:
        raise ValueError(f"{pdf.filename} has {pdf.pages} PDF pages. Select pages within that range.")
    return pages


def missing_labels(audit_labels, captured):
    missing = []
    parent = None
    for label in audit_labels:
        label = label.strip()
        full = FULL_LABEL.fullmatch(label)
        if full:
            parent = full[1]
            key = number_key(label)
            if key in captured or (not full[2] and any(
                part.startswith(key) and not part[len(key):len(key) + 1].isdigit()
                for part in captured
            )):
                continue
        elif PART_LABEL.fullmatch(label):
            suffix = number_key(label)
            candidates = [part for part in captured if part.endswith(suffix)]
            key = parent + suffix if parent else None
            if key in captured or (key is None and len(candidates) == 1):
                continue
        else:
            continue
        missing.append(label)
    return missing


def _extract_page(reader, task, schema, validator, field, page, start, end, ask, metadata_needed, *,
                  combined, retry=False):
    writer = PdfWriter()
    for original_page in range(start, end + 1):
        writer.add_page(reader.pages[original_page - 1])
    window = BytesIO()
    writer.write(window)
    extracted = ask(task, schema, {
        "first_page": start,
        "target_pdf_page": page,
        "target_position": page - start + 1,
        "metadata_needed": metadata_needed,
        "combined_pdf": combined,
        "retry": retry,
    }, window.getvalue())
    try:
        validator.validate(extracted)
    except ValidationError:
        raise ClaudeError(f"Claude returned invalid extraction data for PDF page {page}.") from None

    records = []
    rejected = 0
    for record in extracted[field]:
        pages = source_pages(record, start, page, page, end)
        if not pages or any(
            not start <= ref <= end for ref in record.get("stem_source_pages", ())
        ):
            rejected += 1
            continue
        record = {**record, "source_pages": pages}
        if field == "entries":
            # A suffix on its own cannot be linked by the matcher.
            record["covered_numbers"] = [
                label.strip() for label in record["covered_numbers"]
                if label.strip() and not PART_LABEL.fullmatch(label.strip())
            ]
        records.append(record)

    audit = extracted["page_audit"]
    visible_labels = [
        label.strip() for label in audit["visible_labels"]
        if audit["kind"] != "no_assessment_content"
        and (FULL_LABEL.fullmatch(label.strip()) or PART_LABEL.fullmatch(label.strip()))
    ]
    audit = {**audit, "visible_labels": visible_labels}
    captured = {
        number_key(label)
        for record in records
        for label in (record["covered_numbers"] if field == "entries" else [record["question_number"]])
    }
    missing = missing_labels(visible_labels, captured)
    return {
        "pdf_page": page,
        "context_pages": [ref for ref in range(start, end + 1) if ref != page],
        "rejected_page_references": rejected,
        "missing_visible_labels": missing,
        "page_audit": audit,
        "metadata": {key: extracted[key] for key in metadata_needed if extracted[key] is not None},
        field: records,
    }


def _complete(result, field):
    return (
        bool(result[field])
        and result["page_audit"]["kind"] == "assessment_content"
        and not result["missing_visible_labels"]
        and not result["rejected_page_references"]
        and not any(
            row.get("unreadable") or row.get("evidence_incomplete")
            or not row.get("covered_numbers" if field == "entries" else "question_number")
            or (field == "entries" and not text(row["answer"]))
            for row in result[field]
        )
    )


def _labelled_answers(page):
    return sum(
        bool(entry["covered_numbers"] and text(entry["answer"])) and not entry["unreadable"]
        for entry in page["entries"]
    )


def extract_pages(pdf, requested, *, is_scheme, ask=ask_claude, combined=False,
                  deadline=float("inf"), restrict_context=False):
    task, records_schema, field = (
        ("claude_extract_answers", ANSWERS, "entries")
        if is_scheme else ("claude_extract_questions", QUESTIONS, "parts")
    )
    schema = obj(**DOCUMENT_METADATA, **{field: records_schema["properties"][field]}, page_audit=PAGE_AUDIT)
    selected = selected_pages(pdf, requested)
    selected_set = set(selected)
    reader = PdfReader(BytesIO(pdf.data))
    validator = Draft202012Validator(schema)
    results = []
    metadata = {}
    for page in selected:
        if monotonic() >= deadline:
            break
        # An answer-only pilot page can still depend on a label on the previous physical page.
        preceding = page - 1
        start = preceding if preceding > 0 and (
            preceding in selected_set or (is_scheme and not restrict_context)
        ) else page
        needed = [key for key in DOCUMENT_METADATA if key not in metadata]

        def request(first, last, *, retry=False):
            try:
                return _extract_page(
                    reader, task, schema, validator, field, page, first, last, ask, needed,
                    combined=combined, retry=retry,
                )
            except ClaudeError as error:
                if error.status in {401, 403, 404}:
                    raise
                return {
                    "pdf_page": page, "context_pages": [ref for ref in range(first, last + 1) if ref != page],
                    "rejected_page_references": 0, "missing_visible_labels": [],
                    "page_audit": {"kind": "unreadable", "visible_labels": []},
                    "metadata": {}, field: [],
                }

        initial = request(start, page)
        result = initial
        page_metadata = initial["metadata"].copy()
        attempts = 1
        if not _complete(initial, field) and monotonic() < deadline:
            # A missed solution can depend on the preceding page even when the first pass returned nothing.
            retry_start = start if is_scheme or initial[field] else page
            if is_scheme and (
                initial["missing_visible_labels"]
                or (initial["page_audit"]["kind"] == "assessment_content"
                    and _labelled_answers(initial) < max(1, len(initial[field])))
            ):
                retry_start = max(1, page - ANSWER_RETRY_LOOKBACK)
                if restrict_context:
                    while any(previous not in selected_set for previous in range(retry_start, page)):
                        retry_start += 1
            retry_end = page + 1 if initial[field] and page + 1 in selected_set else page
            retried = request(retry_start, retry_end, retry=True)
            page_metadata = {**retried["metadata"], **page_metadata}
            attempts += 1
            if is_scheme and (retry_delta := _labelled_answers(retried) - _labelled_answers(initial)):
                if retry_delta > 0:
                    result = retried
            elif (_complete(retried, field) or len(retried[field]) > len(initial[field])
                  or not (initial[field] or retried[field])):
                result = retried

        if _complete(result, field):
            status = "extracted"
        elif (
            not result[field]
            and initial["page_audit"]["kind"] == result["page_audit"]["kind"] == "no_assessment_content"
            and not initial["missing_visible_labels"]
            and not result["missing_visible_labels"]
            and not initial["rejected_page_references"]
            and not result["rejected_page_references"]
            and not PRINTED_PART.search(reader.pages[page - 1].extract_text() or "")
        ):
            status = "no_assessment_content"
        else:
            status = "needs_review"
        metadata.update(page_metadata)
        results.append({**result, "metadata": page_metadata, "status": status, "attempts": attempts})
    return results


def extract_document(pdf, is_scheme, ask, on_failure, *, combined=False, deadline=float("inf"),
                     on_timeout=None, requested=None):
    targets = range(1, pdf.pages + 1) if requested is None else requested
    if not targets:
        return [], []
    pages = extract_pages(
        pdf, targets, is_scheme=is_scheme, ask=ask, combined=combined, deadline=deadline,
        restrict_context=requested is not None,
    )
    field = "entries" if is_scheme else "parts"
    records, metadata = [], []
    for page in pages:
        records.extend(page[field])
        metadata.append(page["metadata"])
        if page["status"] == "needs_review":
            on_failure(page["pdf_page"], page["pdf_page"])
    skipped = list(targets)[len(pages):]
    for _, run in groupby(enumerate(skipped), key=lambda item: item[1] - item[0]):
        unreached = [page for _, page in run]
        (on_timeout or on_failure)(unreached[0], unreached[-1])
    return records, metadata
