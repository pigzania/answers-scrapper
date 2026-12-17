"""Validate saved question banks attached to a new upload."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ArchivedRow(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)


class ArchivedPaper(ArchivedRow):
    id: str
    filename: str
    status: str
    duplicate_of: str | None = None
    paper_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class ArchivedQuestion(ArchivedRow):
    id: str
    paper_id: str
    question_number: str
    question_status: str
    question: str | None = None
    stem: str | None = None
    answer: str | None = None
    answer_status: str
    answer_kind: str | None = None
    classification_status: str
    evidence_incomplete: bool = False
    marks: int | None = None
    subject: str | None = None
    topic: str | None = None
    topic_group: str | None = None
    logic_ids: list[str]


class ArchivedMethod(ArchivedRow):
    id: str
    name: str
    description: str
    steps: list[str]
    question_ids: list[str]
    frequency: int
    distinct_paper_count: int
    topic: str | None = None


class ArchivedTemplate(ArchivedRow):
    id: str
    subject: str
    topic: str
    template: str
    question_ids: list[str]


class ArchivedWarning(ArchivedRow):
    code: str | None = None
    message: str
    paper_id: str | None = None
    question_id: str | None = None


class SavedAnalysis(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    schema_version: Literal["1.0"]
    papers: list[ArchivedPaper]
    questions: list[ArchivedQuestion]
    logic_patterns: list[ArchivedMethod]
    template_groups: list[ArchivedTemplate] | None = None
    warnings: list[ArchivedWarning]

    @model_validator(mode="after")
    def check_references(self):
        for rows in (self.papers, self.questions, self.logic_patterns, self.template_groups or []):
            if len({row.id for row in rows}) != len(rows):
                raise ValueError("Duplicate record ID in saved results.")
        paper_ids = {paper.id for paper in self.papers}
        question_ids = {q.id for q in self.questions}
        if any(q.paper_id not in paper_ids for q in self.questions):
            raise ValueError("Saved question references an unknown paper.")
        if any(not set(group.question_ids) <= question_ids
               for group in self.logic_patterns + (self.template_groups or [])):
            raise ValueError("Saved group references an unknown question.")
        return self
