"""Compare Gemini PDF extraction with Mathpix OCR on the same exam pair."""

import argparse
import json
import os
import re
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path
from time import monotonic, sleep

import httpx
from pypdf import PdfReader

from .analysis import Pair, number_key
from .app import parse_pdf
from .gemini_extraction import (
    GeminiConfigurationError, GeminiExtractionTimeout, GeminiWindowError,
    _extract_pair, configured, gemini_session,
)


MATHPIX_PDF_URL = "https://api.mathpix.com/v3/pdf"


class MathpixError(RuntimeError):
    pass


def _response_json(response):
    if not response.is_success:
        raise MathpixError(f"Mathpix returned HTTP {response.status_code}.")
    try:
        body = response.json()
    except ValueError:
        raise MathpixError("Mathpix returned invalid JSON.") from None
    if not isinstance(body, dict):
        raise MathpixError("Mathpix returned an unexpected response.")
    return body


def _page_text(payload, page_count):
    output = {}
    for page in payload.get("pages", ()):
        number = page["page"]
        if type(number) is not int or not 1 <= number <= page_count or number in output:
            raise MathpixError("Mathpix returned invalid or duplicate PDF page numbers.")
        lines = []
        for line in page["lines"]:
            # Include searchable headers even when the Markdown renderer omits them.
            text = line.get("text_display") or line.get("text")
            if isinstance(text, str) and text.strip():
                lines.append(text.strip())
        output[number] = "\n".join(lines)
    if not any(output.values()):
        raise MathpixError("Mathpix returned no readable page text.")
    return output


def transcribe(client, pdf, *, budget_seconds):
    deadline = monotonic() + budget_seconds

    def timeout():
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise MathpixError("Mathpix PDF processing exceeded the pilot time budget.")
        return min(remaining, 30)

    job_url = None
    try:
        submitted = _response_json(client.post(
            MATHPIX_PDF_URL,
            data={"options_json": json.dumps({"metadata": {"improve_mathpix": False}})},
            files={"file": (pdf.filename, pdf.data, "application/pdf")},
            timeout=timeout(),
        ))
        job = submitted.get("pdf_id")
        if not isinstance(job, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", job):
            raise MathpixError("Mathpix did not accept the submitted PDF.")
        job_url = f"{MATHPIX_PDF_URL}/{job}"
        while True:
            status = _response_json(client.get(job_url, timeout=timeout())).get("status")
            if status == "completed":
                break
            if status not in {"received", "loaded", "split"}:
                raise MathpixError("Mathpix could not process the submitted PDF.")
            sleep(min(2, timeout()))
        payload = _response_json(client.get(job_url + ".lines.json", timeout=timeout()))
        try:
            return _page_text(payload, pdf.pages)
        except (KeyError, TypeError):
            raise MathpixError("Mathpix returned an invalid page transcript.") from None
    except httpx.RequestError:
        raise MathpixError("Could not reach Mathpix or the request timed out.") from None
    finally:
        if job_url:
            try:
                removed = client.delete(job_url, timeout=5)
                if not removed.is_success:
                    print("Mathpix did not confirm deletion of a pilot PDF.", file=sys.stderr)
            except httpx.RequestError:
                print("Could not confirm deletion of a pilot PDF from Mathpix.", file=sys.stderr)


class TranscriptSession:
    """Use Mathpix page text for extraction and the ordinary Gemini matcher."""

    def __init__(self, gemini, paper_pages, scheme_pages):
        self.gemini = gemini
        self.pages = {"questions": paper_pages, "answer_scheme": scheme_pages}

    def ask(self, task, schema, inputs, document=None):
        if document is None:
            return self.gemini.ask(task, schema, inputs)
        start = inputs["first_page"]
        end = start + len(PdfReader(BytesIO(document)).pages) - 1
        first, last = inputs["owned_pages"]
        source = self.pages[task]
        pages = [{"source_page": page, "text": source[page]} for page in range(start, end + 1) if source.get(page)]
        if not any(first <= page["source_page"] <= last for page in pages):
            raise GeminiWindowError("Mathpix supplied no transcript for the extraction window.")
        result = self.gemini.ask_transcript(task, inputs, pages, window_end=end)
        result["_failed_ranges"] = [(page, page) for page in range(first, last + 1) if not source.get(page)]
        return result


def summarize(result, inspect):
    questions = result["questions"]
    readable = [q for q in questions if q["question_status"] == "readable"]
    counts = Counter(q["answer_status"] for q in readable)
    return {
        "sheet_status": result["paper"]["answer_scheme_status"],
        "readable_question_parts": len(readable),
        "answer_status_counts": dict(counts),
        "warnings": result["warnings"],
        "question_parts": [{
            "question_number": q["question_number"],
            "question_pages": q["source_pages"],
            "answer_status": q["answer_status"],
            "answer_pages": q["answer_source_pages"],
            **({"question": q["question"], "answer": q["answer"]}
               if any(
                   number_key(q["question_number"]) == number
                   or (number.isdigit() and re.match(fr"{number}[^0-9]", number_key(q["question_number"])))
                   for number in inspect
               ) else {}),
        } for q in questions],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper", required=True, type=Path)
    parser.add_argument("--scheme", required=True, type=Path)
    parser.add_argument("--inspect", nargs="+", default=[], metavar="QUESTION")
    parser.add_argument("--budget-seconds", type=int, default=180, help="Time budget per provider run.")
    args = parser.parse_args()
    if args.budget_seconds < 1:
        parser.error("--budget-seconds must be positive.")
    inspect = [number_key(number) for number in args.inspect]
    if not all(inspect):
        parser.error("--inspect requires question numbers.")
    headers = {name: os.getenv("MATHPIX_" + name.upper(), "").strip() for name in ("app_id", "app_key")}
    if not all(headers.values()) or not configured():
        parser.error("Set MATHPIX_APP_ID, MATHPIX_APP_KEY, and GEMINI_API_KEY first.")

    def read(path):
        return parse_pdf(path.name, path.read_bytes(), "pilot")

    pair = Pair("pilot", read(args.paper), read(args.scheme))
    try:
        with gemini_session(budget_seconds=args.budget_seconds) as gemini:
            baseline = _extract_pair(pair, pair.scheme, gemini)
        with httpx.Client(headers=headers, follow_redirects=False) as mathpix:
            paper_pages = transcribe(mathpix, pair.paper, budget_seconds=args.budget_seconds)
            scheme_pages = transcribe(mathpix, pair.scheme, budget_seconds=args.budget_seconds)
        with gemini_session(budget_seconds=args.budget_seconds) as gemini:
            alternative = _extract_pair(pair, pair.scheme, TranscriptSession(gemini, paper_pages, scheme_pages))
    except (MathpixError, GeminiConfigurationError, GeminiExtractionTimeout) as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps({
        "gemini_pdf": summarize(baseline, inspect),
        "mathpix_ocr_and_gemini_matching": summarize(alternative, inspect),
    }, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
