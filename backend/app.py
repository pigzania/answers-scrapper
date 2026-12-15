"""Single-process local/demo analysis API. Uploaded PDFs expire with the job."""

import asyncio
import hmac
import logging
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from .analysis import NoReadablePapers, Pair, Pdf, analyse
from .claude import ClaudeError, ask_claude, configured
from .gemini_extraction import (
    GEMINI_TASKS,
    GeminiConfigurationError,
    GeminiExtractionTimeout,
    configured as gemini_configured,
    gemini_session,
)

LOG = logging.getLogger(__name__)
MAX_PAPERS = 12
FILE_MIB = 10
BATCH_MIB = 80
FILE_LIMIT = FILE_MIB * 1024**2
BATCH_LIMIT = BATCH_MIB * 1024**2
JOB_SECONDS = 600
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


class Deadline(Exception):
    pass


class InputPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    paper_field: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    answer_scheme_field: str | None = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    answers_in_paper: bool = Field(default=False, strict=True)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    papers: list[InputPair] = Field(min_length=1, max_length=MAX_PAPERS)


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
    if not 1 <= pages <= 50:
        raise Rejected(422, "page_limit", "Each PDF must contain between 1 and 50 pages.", paper_id)
    return Pdf(name, data, pages)


async def read_pairs(request):
    # Require a fixed-length multipart upload so parsing cannot spool an unbounded body.
    length = request.headers.get("content-length", "")
    if not length.isascii() or not length.isdecimal() or len(length) > 12:
        raise Rejected(411, "length_required", "Submit a fixed-length multipart upload.")
    if int(length) > BATCH_LIMIT + 128 * 1024:
        raise Rejected(413, "upload_limit", f"Select at most {BATCH_MIB} MiB of PDFs.")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise Rejected(415, "upload_type", "Submit paired PDFs as multipart form data.")
    try:
        async with request.form(max_files=2 * MAX_PAPERS, max_fields=1, max_part_size=16384) as form:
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
            if (len(set(ids)) != len(ids) or len(set(names)) != len(names)
                    or sorted(form.keys()) != sorted(["manifest", *names])
                    or any(len(form.getlist(name)) != 1 or not isinstance(form[name], UploadFile) for name in names)):
                raise Rejected(422, "invalid_pairing", "Each paper and optional scheme must reference a unique uploaded PDF.")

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
            return pairs
    except HTTPException:
        raise Rejected(400, "invalid_upload", "The PDF upload could not be parsed.") from None
    except ValidationError:
        raise Rejected(400, "invalid_manifest", "Check the paper IDs and pairing fields.") from None


@dataclass
class Job:
    id: str
    token: str
    deadline: float
    status: str = "queued"
    stage: str | None = None
    result: dict | None = None
    error: dict | None = None
    expires: float | None = None


def create_app(ask=ask_claude, ready=configured, *,
               extraction_session=gemini_session, extraction_ready=gemini_configured):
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

    def finish(job, *, result=None, failure=None):
        job.status = "failed" if failure else "completed"
        job.stage = None
        job.result, job.error = result, failure
        job.expires = monotonic() + RESULT_SECONDS

    def work(job, pairs):
        nonlocal pending

        def check():
            remaining = job.deadline - monotonic()
            if remaining <= 0:
                raise Deadline()
            return remaining

        def progress(stage):
            with lock:
                check()
                job.status = "processing"
                job.stage = stage

        try:
            with extraction_session(budget_seconds=check()) as gemini:
                def route(task, schema, inputs, document=None):
                    if task in GEMINI_TASKS:
                        check()
                        return gemini.ask(task, schema, inputs, document)
                    if document is not None:
                        raise ValueError("Claude classification expects extracted evidence.")
                    remaining = job.deadline - monotonic()
                    # Keep time to aggregate and publish completed batches.
                    if remaining <= 5:
                        raise ClaudeError("Classification ran out of time.", status=408)
                    try:
                        return ask(task, schema, inputs, timeout=min(90, remaining - 5))
                    except ClaudeError as failure:
                        delay = failure.retry_after if failure.retry_after is not None else 1
                        if failure.status == 429 and job.deadline - monotonic() <= delay + 5:
                            # Leave this batch pending in the partial result.
                            failure.retry_after = max(6, delay)
                        raise

                result = analyse(pairs, progress, ask=route)
            with lock:
                check()
                finish(job, result=result)
        except (Deadline, GeminiExtractionTimeout):
            with lock:
                finish(job, failure=error("analysis_timeout", "Analysis timed out. Try fewer pages.", retryable=True))
        except GeminiConfigurationError:
            with lock:
                finish(job, failure=error("gemini_credentials", "Check the Gemini API key and model on the server."))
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
        if not extraction_ready():
            raise Rejected(503, "gemini_not_configured", "Configure Gemini on the server to enable PDF extraction.")
        if not ready():
            raise Rejected(503, "claude_not_configured", "Configure Claude on the server to enable classification.")

    @app.get("/api/v1/health")
    def health():
        check_provider_configuration()
        return {"status": "ok"}

    @app.post("/api/v1/analyses", status_code=202)
    async def start(request: Request):
        nonlocal pending
        check_provider_configuration()
        with lock:
            if pending >= MAX_PENDING:
                raise Rejected(429, "queue_full", "The analysis queue is full. Try again shortly.", retryable=True)
            pending += 1
        try:
            pairs = await read_pairs(request)
            with lock:
                now = monotonic()
                prune(now)
                if len(jobs) >= MAX_JOBS:
                    raise Rejected(429, "queue_full", "The analysis queue is full. Try again shortly.", retryable=True)
                job = Job(secrets.token_urlsafe(18), secrets.token_urlsafe(32), now + JOB_SECONDS)
                jobs[job.id] = job
            executor.submit(work, job, pairs)
        except BaseException:
            with lock:
                pending -= 1
            raise
        return {"analysis_id": job.id, "access_token": job.token, "status": "queued"}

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
                raise Rejected(410, "analysis_expired", "Analysis expired. Please submit again.")
            if job.expires is None and job.deadline <= now:
                return dict(analysis_id=job.id, status="failed", stage=None, result=None,
                            error=error("analysis_timeout", "Analysis timed out. Try fewer pages.", retryable=True))
            return dict(analysis_id=job.id, status=job.status, stage=job.stage, result=job.result, error=job.error)

    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
    return app


app = create_app()
