"""Assign combined exam PDF pages to the question or answer extraction pass."""

import re
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError

from .analysis import INT, array, obj
from .claude import ClaudeError


SOLUTION_HEADING = re.compile(
    r"^(?:paper\s+[a-z0-9]+\s*[:\-\u2013]?\s*)?"
    r"(?:suggested\s+(?:answers|solutions)|mark(?:ing)? scheme|answer key|worked solutions)\s*:?$",
    re.I,
)
QUESTION_MARKS = re.compile(r"\[\s*\d+\s*\]")
QUESTION_HEADER = re.compile(r"^(?:paper\s+[a-z0-9]+\s+)?question paper\s*:?$", re.I)
LAYOUT_ROLES = ("questions", "answers", "both", "other", "uncertain")
LAYOUT_SCHEMA = obj(pages=array(obj(
    page=INT, role={"type": "string", "enum": list(LAYOUT_ROLES)},
)))
LAYOUT_WINDOW = 8


@dataclass(frozen=True)
class CombinedSections:
    questions: tuple[int, ...]
    answers: tuple[int, ...]
    answer_start: int | None = None
    uncertain: bool = False


def printed_answer_start(reader):
    """Accept a clear section heading after exam content, with no later question-paper header."""
    candidates = []
    question_headers = []
    marked_questions = False
    for page, source in enumerate(reader.pages, 1):
        try:
            text = source.extract_text() or ""
        except (PyPdfError, OSError, ValueError, TypeError, KeyError):
            continue
        header = [" ".join(line.split()) for line in text.splitlines() if line.strip()][:10]
        if any(QUESTION_HEADER.fullmatch(line) for line in header):
            question_headers.append(page)
        if marked_questions and any(SOLUTION_HEADING.fullmatch(line) for line in header):
            candidates.append(page)
        marked_questions |= bool(QUESTION_MARKS.search(text))
    if len(candidates) == 1 and not any(page > candidates[0] for page in question_headers):
        return candidates[0]
    return None


def locate_combined_sections(pdf, ask):
    reader = PdfReader(BytesIO(pdf.data))
    divider = printed_answer_start(reader)
    if divider is not None:
        return CombinedSections(tuple(range(1, divider)), tuple(range(divider, pdf.pages + 1)), divider)

    roles = {}
    for start in range(1, pdf.pages + 1, LAYOUT_WINDOW):
        target = list(range(start, min(start + LAYOUT_WINDOW, pdf.pages + 1)))
        window_start = max(1, start - 1)
        writer = PdfWriter()
        for number in range(window_start, target[-1] + 1):
            writer.add_page(reader.pages[number - 1])
        window = BytesIO()
        writer.write(window)
        try:
            response = ask("claude_locate_sections", LAYOUT_SCHEMA, {
                "first_page": window_start,
                "target_pages": target,
            }, window.getvalue())
        except ClaudeError as failure:
            if failure.status in {401, 403, 404}:
                raise
            continue
        rows = response.get("pages") if isinstance(response, dict) else None
        if not isinstance(rows, list):
            continue
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            number, role = row.get("page"), row.get("role")
            if type(number) is int and number in target:
                if number in seen or role not in LAYOUT_ROLES:
                    roles[number] = "uncertain"
                else:
                    roles[number] = role
                seen.add(number)

    questions, answers = [], []
    uncertain = False
    for page in range(1, pdf.pages + 1):
        role = roles.get(page, "uncertain")
        uncertain |= role == "uncertain"
        if role in {"questions", "both", "uncertain"}:
            questions.append(page)
        if role in {"answers", "both", "uncertain"}:
            answers.append(page)
    divider = min(answers) if questions and answers and max(questions) < min(answers) else None
    return CombinedSections(tuple(questions), tuple(answers), divider, uncertain)
