"""Run an offline comparison of Claude's extraction on selected exam pages."""

import argparse
import json
from pathlib import Path

from .app import Rejected, parse_pdf
from .claude import ClaudeError, ask_claude, configured
from .claude_extraction import extract_pages, selected_pages

def extraction_report(paper, paper_pages, scheme, scheme_pages, *, ask=ask_claude):
    questions = extract_pages(paper, paper_pages, is_scheme=False, ask=ask)
    answers = extract_pages(scheme, scheme_pages, is_scheme=True, ask=ask)
    return {
        "schema_version": "2.0",
        "paper": paper.filename,
        "scheme": scheme.filename,
        "questions": questions,
        "answers": answers,
        "coverage": {
            "question_pages_needing_review": [p["pdf_page"] for p in questions if p["status"] == "needs_review"],
            "answer_pages_needing_review": [p["pdf_page"] for p in answers if p["status"] == "needs_review"],
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper", type=Path, required=True)
    parser.add_argument("--paper-pages", type=int, nargs="+", required=True)
    parser.add_argument("--scheme", type=Path, required=True)
    parser.add_argument("--scheme-pages", type=int, nargs="+", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not configured():
        parser.error("Set ANTHROPIC_API_KEY in this PowerShell window first.")
    if args.output and args.output.exists():
        parser.error("Choose a new report path so an existing extraction is preserved.")

    try:
        paper = parse_pdf(args.paper.name, args.paper.read_bytes(), "claude-pilot")
        scheme = parse_pdf(args.scheme.name, args.scheme.read_bytes(), "claude-pilot")
        selected_pages(paper, args.paper_pages)
        selected_pages(scheme, args.scheme_pages)
        report = extraction_report(paper, args.paper_pages, scheme, args.scheme_pages)
        output = json.dumps(report, indent=2, ensure_ascii=True)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
            print(f"Saved {args.output}")
            print(f"Pages needing review: {report['coverage']}")
        else:
            print(output)
    except Rejected as error:
        parser.exit(1, error.body["message"] + "\n")
    except (OSError, ValueError, ClaudeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
