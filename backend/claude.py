"""Structured Claude Messages requests for the server-side analysis stages."""

import base64
import json
import logging
import os
import re
from pathlib import Path
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PROMPTS = Path(__file__).with_name("prompts")
LOG = logging.getLogger("uvicorn.error.claude")
DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_MAX_TOKENS = 16_384
STOP_REASONS = {
    "end_turn", "max_tokens", "model_context_window_exceeded", "refusal",
    "stop_sequence", "tool_use", "pause_turn",
}


class ClaudeError(RuntimeError):
    def __init__(self, message, status=None, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def configured():
    return bool(os.getenv("ANTHROPIC_API_KEY", "").strip())


def ask_claude(task, schema, inputs, document=None, *, timeout=90):
    if not configured():
        raise ClaudeError("Set ANTHROPIC_API_KEY on the server.")
    model = os.getenv("CLAUDE_MODEL", "").strip() or DEFAULT_MODEL
    try:
        max_tokens = int(os.getenv("CLAUDE_MAX_TOKENS", str(DEFAULT_MAX_TOKENS)))
        if max_tokens < 1:
            raise ValueError
    except ValueError:
        LOG.error("CLAUDE_MAX_TOKENS must be a positive integer.")
        raise ClaudeError("Invalid Claude output limit on the server.") from None
    content = [{"type": "text", "text": json.dumps(inputs, ensure_ascii=False)}]
    if document is not None:
        content.insert(0, {"type": "document", "source": {
            "type": "base64", "media_type": "application/pdf",
            "data": base64.b64encode(document).decode("ascii"),
        }})
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": (PROMPTS / f"{task}.md").read_text(encoding="utf-8"),
        "messages": [{"role": "user", "content": content}],
        "output_config": {"format": {"type": "json_schema", "schema": schema}},
    }
    request = Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode(),
        headers={
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": os.environ["ANTHROPIC_API_KEY"].strip(),
        },
    )
    started = monotonic()
    status, request_id = None, None
    stop_reason, usage = None, {}
    outcome = "transport_error"
    try:
        with urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            request_id = getattr(response, "headers", {}).get("request-id")
            outcome = "invalid_response_json"
            message = json.load(response)
        if isinstance(message, dict):
            reason = message.get("stop_reason")
            if isinstance(reason, str):
                stop_reason = reason if reason in STOP_REASONS else "other"
            if isinstance(message.get("usage"), dict):
                usage = message["usage"]
        if stop_reason != "end_turn":
            outcome = "incomplete_response"
            raise ClaudeError("Claude did not finish its structured response.")
        outcome = "invalid_structured_output"
        try:
            text = "".join(block["text"] for block in message["content"] if block["type"] == "text")
            result = json.loads(text)
        except (KeyError, TypeError, ValueError):
            raise ClaudeError("Claude returned invalid structured JSON.") from None
        if not isinstance(result, dict):
            raise ClaudeError("Claude returned an invalid structured object.")
        outcome = "ok"
        return result
    except HTTPError as error:
        status, outcome = error.code, "http_error"
        request_id = error.headers.get("request-id") if error.headers else None
        delay = error.headers.get("retry-after", "") if error.headers else ""
        # Anthropic sends a delay in seconds for rate limits.
        retry_after = int(delay) if delay.isascii() and delay.isdecimal() and len(delay) <= 9 else None
        error.close()
        raise ClaudeError(
            f"Claude rejected the request ({error.code}).", status=error.code,
            retry_after=retry_after,
        ) from None
    except (URLError, TimeoutError) as error:
        cause = error.reason if isinstance(error, URLError) else error
        outcome = "timeout" if isinstance(cause, TimeoutError) else "transport_error"
        raise ClaudeError("Claude was unavailable.") from None
    except ValueError:
        raise ClaudeError("Claude returned invalid response JSON.") from None
    finally:
        def tokens(field):
            count = usage.get(field)
            return count if type(count) is int and count >= 0 else None

        if not isinstance(request_id, str) or not re.fullmatch(r"[\w-]{1,128}", request_id, re.ASCII):
            request_id = None
        questions = inputs.get("questions")
        LOG.log(
            logging.INFO if outcome == "ok" else logging.WARNING,
            "Claude request stage=%s model=%s questions=%s status=%s outcome=%s stop_reason=%s "
            "max_tokens=%s input_tokens=%s output_tokens=%s elapsed=%.2fs request_id=%s",
            task, model, len(questions) if isinstance(questions, list) else None,
            status, outcome, stop_reason, max_tokens, tokens("input_tokens"), tokens("output_tokens"),
            monotonic() - started, request_id,
        )
