"""Single-process local/demo analysis API. Uploaded PDFs expire with the job."""

import asyncio
import hmac
import logging
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict, dataclass, replace
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import monotonic, sleep

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from .analysis import MAX_PDF_PAGES, METHOD_RATE_LIMIT_WAIT, NoReadablePapers, Pair, Pdf, analyse, deduplicate
from .claude import ClaudeError, ask_claude, configured
from .claude_extraction import extract_document
from .combined_pdf import locate_combined_sections
from .embeddings import AnalysisVectors, build_vectors
from .saved_analysis import SavedAnalysis
from .similarity import CandidateSettings
from .template_groups import RESPONSE_SCHEMA as TEMPLATE_RESPONSE_SCHEMA, review_candidate_templates
from .topics import consolidate_topics

LOG = logging.getLogger(__name__)
MAX_PAPERS = 20
FILE_MIB = 10
BATCH_MIB = 200
FILE_LIMIT = FILE_MIB * 1024**2
BATCH_LIMIT = BATCH_MIB * 1024**2
SAVED_RESULT_LIMIT = 50 * 1024**2
PUBLISH_SECONDS = 15
RESULT_SECONDS = 1800
MAX_PENDING = 4
MAX_JOBS = 64
DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def error(code, message, paper_id=None, retryable=False):
    return dict(code=code, message=message, paper_id=paper_id, retryable=retryable)


class Rejected(Exception):
    def __init__(self, status, code, message, paper_id=None, retryable=False):
        self.status = status
        self.body = error(code, message, paper_id, retryable)


class InputPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    paper_field: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    answer_scheme_field: str | None = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    answers_in_paper: bool = Field(default=False, strict=True)


class SimilarityOverrides(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    question_similarity: float | None = Field(default=None, ge=-1, le=1)
    answer_similarity: float | None = Field(default=None, ge=-1, le=1)
    max_pairs: int | None = Field(default=None, ge=1, le=1000)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    papers: list[InputPair] = Field(min_length=1, max_length=MAX_PAPERS)
    similarity: SimilarityOverrides = Field(default_factory=SimilarityOverrides)


def parse_pdf(name, data, paper_id):
    if not data.startswith(b"%PDF-"):
        raise Rejected(415, "invalid_pdf", "Choose a valid PDF.", paper_id)
    try:
        pdf = PdfReader(BytesIO(data))
        if pdf.is_encrypted:
            raise Rejected(422, "encrypted_pdf", "Replace the encrypted PDF with an unlocked copy.", paper_id)
        pages = len(pdf.pages)
    except (PyPdfError, OSError, ValueError, KeyError, TypeError, RecursionError):
        raise Rejected(422, "corrupt_pdf", "This PDF could not be read.", paper_id) from None
    if not 1 <= pages <= MAX_PDF_PAGES:
        raise Rejected(422, "page_limit", f"Each PDF must contain between 1 and {MAX_PDF_PAGES} pages.", paper_id)
    return Pdf(name, data, pages)


async def read_pairs(request):
    # Require a fixed-length multipart upload so parsing cannot spool an unbounded body.
    length = request.headers.get("content-length", "")
    if not length.isascii() or not length.isdecimal() or len(length) > 12:
        raise Rejected(411, "length_required", "Submit a fixed-length multipart upload.")
    if int(length) > BATCH_LIMIT + SAVED_RESULT_LIMIT + 128 * 1024:
        raise Rejected(413, "upload_limit", f"Select at most {BATCH_MIB} MiB of PDFs and a saved result of up to 50 MiB.")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise Rejected(415, "upload_type", "Submit paired PDFs as multipart form data.")
    try:
        async with request.form(max_files=2 * MAX_PAPERS + 1, max_fields=1, max_part_size=16384) as form:
            manifests = form.getlist("manifest")
            if len(manifests) != 1 or not isinstance(manifests[0], str):
                raise Rejected(400, "invalid_manifest", "A single JSON upload manifest is required.")
            manifest = Manifest.model_validate_json(manifests[0])
            for row in manifest.papers:
                if row.answers_in_paper and row.answer_scheme_field is not None:
                    raise Rejected(
                        422, "invalid_pairing",
                        "Choose either answers in the question PDF or a separate answer sheet.", row.id,
                    )
            ids = [row.id for row in manifest.papers]
            names = [
                name for row in manifest.papers for name in (row.paper_field, row.answer_scheme_field)
                if name is not None
            ]
            saved_files = form.getlist("base_result")
            if (len(set(ids)) != len(ids) or len(set(names)) != len(names)
                    or {"manifest", "base_result"}.intersection(names)
                    or set(form.keys()) != {"manifest", *names, *(["base_result"] if saved_files else [])}
                    or any(len(form.getlist(name)) != 1 or not isinstance(form[name], UploadFile) for name in names)):
                raise Rejected(422, "invalid_pairing", "Each paper and optional scheme must reference a unique uploaded PDF.")

            prior = None
            if saved_files:
                if len(saved_files) != 1 or not isinstance(saved_files[0], UploadFile):
                    raise Rejected(400, "invalid_saved_result", "Attach one saved analysis JSON file.")
                raw = await saved_files[0].read(SAVED_RESULT_LIMIT + 1)
                if len(raw) > SAVED_RESULT_LIMIT:
                    raise Rejected(413, "saved_result_limit", "Choose a saved result of up to 50 MiB.")
                try:
                    archive = await run_in_threadpool(SavedAnalysis.model_validate_json, raw)
                    prior = archive.model_dump()
                except ValidationError:
                    raise Rejected(400, "invalid_saved_result", "The saved result is invalid or uses an unsupported format.") from None

            batch_bytes = 0

            async def read_pdf(field_name, paper_id):
                nonlocal batch_bytes
                upload = form[field_name]
                data = await upload.read(FILE_LIMIT + 1)
                batch_bytes += len(data)
                if len(data) > FILE_LIMIT or batch_bytes > BATCH_LIMIT:
                    raise Rejected(
                        413, "upload_limit",
                        f"Use at most {FILE_MIB} MiB per PDF and {BATCH_MIB} MiB total.",
                        paper_id,
                    )
                filename = re.split(r"[/\\]", upload.filename or "")[-1]
                filename = re.sub(r"[\x00-\x1f\x7f]", "", filename).strip()[:180] or "paper.pdf"
                return await run_in_threadpool(parse_pdf, filename, data, paper_id)

            pairs = []
            for row in manifest.papers:
                paper = await read_pdf(row.paper_field, row.id)
                scheme = await read_pdf(row.answer_scheme_field, row.id) if row.answer_scheme_field else None
                pairs.append(Pair(row.id, paper, paper if row.answers_in_paper else scheme, row.answers_in_paper))
            if prior is not None:
                # Separate the new batch's P1, P2, etc. from IDs already issued in the archive.
                namespace = secrets.token_hex(8)
                pairs = [replace(pair, id=f"{namespace}-P{i}") for i, pair in enumerate(pairs, 1)]
            return pairs, manifest.similarity, prior
    except HTTPException:
        raise Rejected(400, "invalid_upload", "The PDF upload could not be parsed.") from None
    except ValidationError:
        raise Rejected(400, "invalid_manifest", "Check the paper IDs, pairing fields and similarity settings.") from None


def processing_budgets(pairs, prior=None):
    canonical, _, conflicts = deduplicate(pairs)
    question_pages = sum(pair.paper.pages for pair in canonical.values())
    combined_pages = sum(pair.paper.pages for pair in canonical.values() if pair.answers_in_paper)
    schemes = [pair.scheme for pair in canonical.values() if pair.scheme and pair.id not in conflicts]
    scheme_pages = sum(pdf.pages for pdf in schemes)
    archive_questions = len(prior["questions"]) if prior else 0
    return {
        "locating_sections": 60 + 4 * combined_pages if combined_pages else 0,
        "extracting": 60 + 24 * question_pages,
        "extracting_schemes": 30 + 24 * scheme_pages,
        "matching": 30 + 45 * len(schemes) + 2 * scheme_pages,
        "classifying": 90 + 8 * question_pages,
        "grouping_topics": 45 + question_pages + archive_questions // 20,
        "embedding": 45 + 2 * question_pages + archive_questions // 20,
        "reviewing_templates": 45 + 4 * question_pages + archive_questions // 2,
    }


@dataclass
class Job:
    id: str
    token: str
    budget_seconds: int
    deadline: float | None = None
    status: str = "queued"
    stage: str | None = None
    result: dict | None = None
    error: dict | None = None
    expires: float | None = None
    vectors: AnalysisVectors | None = None


def create_app(ask=ask_claude, ready=configured):
    candidate_settings = CandidateSettings.from_environment()
    jobs = {}
    lock = Lock()
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")
    pending = 0

    def prune(now):
        for key, stored in list(jobs.items()):
            if stored.expires is not None and stored.expires + RESULT_SECONDS <= now:
                del jobs[key]
            elif stored.expires is not None and stored.expires <= now:
                stored.result = None
                stored.vectors = None

    async def sweep():
        while True:
            await asyncio.sleep(15)
            with lock:
                prune(monotonic())

    @asynccontextmanager
    async def lifespan(_app):
        cleanup = asyncio.create_task(sweep())
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
            executor.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def cache_control(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Rejected)
    async def rejected(_request, exc):
        headers = {"Retry-After": "3"} if exc.status == 429 else None
        return JSONResponse({"error": exc.body}, status_code=exc.status, headers=headers)

    def finish(job, *, result=None, failure=None, vectors=None):
        job.status = "failed" if failure else "completed"
        job.stage = None
        job.result, job.error = result, failure
        job.vectors = vectors
        job.expires = monotonic() + RESULT_SECONDS

    def work(job, pairs, settings, budgets, prior):
        nonlocal pending
        try:
            with lock:
                job.deadline = monotonic() + job.budget_seconds
            stage_deadline = job.deadline
            extraction_timeouts = []

            def progress(stage):
                nonlocal stage_deadline
                now = monotonic()
                if stage in budgets:
                    stage_deadline = min(now + budgets[stage], job.deadline - PUBLISH_SECONDS)
                with lock:
                    job.status = "processing"
                    job.stage = stage

            def request_claude(task, schema, inputs, document=None, *, deadline):
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise ClaudeError("Analysis stage ran out of time.", status=408)
                try:
                    timeout = min(90, remaining)
                    if document is not None:
                        return ask(task, schema, inputs, document, timeout=timeout)
                    return ask(task, schema, inputs, timeout=timeout)
                except ClaudeError as failure:
                    delay = failure.retry_after if failure.retry_after is not None else 1
                    if failure.status == 429 and deadline - monotonic() <= delay + 5:
                        # Stop retrying methods if the stage cannot wait and make another request.
                        failure.retry_after = max(METHOD_RATE_LIMIT_WAIT + 1, delay)
                    raise

            def route(task, schema, inputs, document=None):
                return request_claude(task, schema, inputs, document, deadline=stage_deadline)

            def extract_pdf(pdf, is_scheme, _route, on_failure, *, combined=False, requested=None):
                # Limit one slow document so later PDFs can still receive requests.
                target_count = len(requested) if requested is not None else pdf.pages
                deadline = min(stage_deadline, monotonic() + 30 + 24 * target_count)

                def ask_for_page(task, schema, inputs, document):
                    try:
                        return request_claude(task, schema, inputs, document, deadline=deadline)
                    except ClaudeError as failure:
                        delay = failure.retry_after if failure.retry_after is not None else 1
                        if failure.status != 429 or delay > 15 or deadline - monotonic() <= delay + 5:
                            raise
                        sleep(delay)
                        return request_claude(task, schema, inputs, document, deadline=deadline)

                def timed_out(first, last):
                    page_range = str(first) if first == last else f"{first}–{last}"
                    extraction_timeouts.append(error(
                        "extraction_timeout",
                        f"{pdf.filename} · Pages {page_range} were not reached before extraction time expired.",
                    ))

                return extract_document(
                    pdf, is_scheme, ask_for_page, on_failure, combined=combined,
                    deadline=deadline, on_timeout=timed_out, requested=requested,
                )

            result = analyse(
                pairs, progress, ask=route, review_templates=False, extractor=extract_pdf,
                prior=prior, combined_planner=locate_combined_sections,
            )
            result["warnings"].extend(extraction_timeouts)

            progress("grouping_topics")
            consolidate_topics(result, route)

            progress("embedding")
            vectors = build_vectors(
                result["questions"], result["logic_patterns"],
                budget_seconds=max(0, stage_deadline - monotonic()),
            )
            if vectors.missing_count:
                result["warnings"].append(error(
                    "embeddings_incomplete",
                    f"Similarity vectors could not be prepared for {vectors.missing_count} question or answer records.",
                ))
            progress("reviewing_templates")
            new_questions = None
            if prior is not None:
                new_paper_ids = {pair.id for pair in pairs}
                new_questions = {q["id"] for q in result["questions"] if q["paper_id"] in new_paper_ids}
            review_candidate_templates(
                result, vectors, settings,
                lambda payload: route("template_groups", TEMPLATE_RESPONSE_SCHEMA, payload),
                deadline=stage_deadline, new_question_ids=new_questions,
            )
            with lock:
                finish(job, result=result, vectors=vectors)
        except ClaudeError as failure:
            with lock:
                configuration_error = failure.status in {401, 403, 404}
                finish(job, failure=error(
                    "claude_credentials" if configuration_error else "analysis_unavailable",
                    "Claude rejected the server API key or model. Check both settings."
                    if configuration_error else "Claude could not complete the analysis. Try again.",
                    retryable=not configuration_error,
                ))
        except NoReadablePapers:
            with lock:
                finish(job, failure=error("analysis_unavailable", "No readable questions were returned. Check the PDFs and server configuration.", retryable=True))
        except Exception as failure:
            LOG.error("Analysis failed: %s", type(failure).__name__)
            with lock:
                finish(job, failure=error("analysis_failed", "Analysis could not finish. Try again.", retryable=True))
        finally:
            with lock:
                pending -= 1

    def check_provider_configuration():
        if not ready():
            raise Rejected(503, "claude_not_configured", "Configure Claude on the server to analyse uploaded PDFs.")

    @app.get("/api/v1/health")
    def health():
        check_provider_configuration()
        return {"status": "ok"}

    @app.get("/api/v1/similarity-defaults")
    def similarity_defaults():
        return asdict(candidate_settings)

    @app.post("/api/v1/analyses", status_code=202)
    async def start(request: Request):
        nonlocal pending
        check_provider_configuration()
        with lock:
            if pending >= MAX_PENDING:
                raise Rejected(429, "queue_full", "The analysis queue is full. Try again shortly.", retryable=True)
            pending += 1
        try:
            pairs, overrides, prior = await read_pairs(request)
            settings = replace(candidate_settings, **overrides.model_dump(exclude_none=True))
            budgets = processing_budgets(pairs, prior)
            budget_seconds = sum(budgets.values()) + PUBLISH_SECONDS
            with lock:
                now = monotonic()
                prune(now)
                if len(jobs) >= MAX_JOBS:
                    raise Rejected(429, "queue_full", "The analysis queue is full. Try again shortly.", retryable=True)
                queue_seconds = sum(
                    stored.budget_seconds if stored.deadline is None else max(0, stored.deadline - now)
                    for stored in jobs.values() if stored.expires is None
                )
                job = Job(secrets.token_urlsafe(18), secrets.token_urlsafe(32), budget_seconds)
                jobs[job.id] = job
            executor.submit(work, job, pairs, settings, budgets, prior)
        except BaseException:
            with lock:
                pending -= 1
            raise
        return {
            "analysis_id": job.id, "access_token": job.token, "status": "queued",
            "poll_timeout_seconds": int(queue_seconds + budget_seconds) + 30,
        }

    @app.get("/api/v1/analyses/{analysis_id}")
    def status(analysis_id: str, request: Request):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token or not token.isascii():
            raise Rejected(401, "token_required", "An analysis access token is required.")
        with lock:
            job = jobs.get(analysis_id)
            if job is None or not hmac.compare_digest(job.token, token):
                raise Rejected(404, "unknown_analysis", "Analysis not found.")
            now = monotonic()
            if job.expires is not None and job.expires <= now:
                job.result = None
                job.vectors = None
                raise Rejected(410, "analysis_expired", "Analysis expired. Please submit again.")
            if job.expires is None and job.deadline is not None and job.deadline <= now:
                return dict(analysis_id=job.id, status="failed", stage=None, result=None,
                            error=error("analysis_timeout", "Analysis timed out. Try fewer pages.", retryable=True))
            return dict(analysis_id=job.id, status=job.status, stage=job.stage, result=job.result, error=job.error)

    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
    return app


app = create_app()
