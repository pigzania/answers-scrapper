"""Structured Claude Messages requests for the server-side analysis stages."""

import base64
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PROMPTS = Path(__file__).with_name("prompts")


class ClaudeError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def configured():
    return bool(os.getenv("CLAUDE_MODEL", "").strip() and os.getenv("ANTHROPIC_API_KEY", "").strip())


def ask_claude(task, schema, inputs, document=None, *, timeout=90):
    if not configured():
        raise ClaudeError("Set CLAUDE_MODEL and ANTHROPIC_API_KEY on the server.")
    content = [{"type": "text", "text": json.dumps(inputs, ensure_ascii=False)}]
    if document is not None:
        content.insert(0, {"type": "document", "source": {
            "type": "base64", "media_type": "application/pdf",
            "data": base64.b64encode(document).decode("ascii"),
        }})
    payload = {
        "model": os.environ["CLAUDE_MODEL"].strip(),
        "max_tokens": 8192,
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
    try:
        with urlopen(request, timeout=timeout) as response:
            message = json.load(response)
    except HTTPError as error:
        raise ClaudeError(f"Claude rejected the request ({error.code}).", status=error.code) from None
    except (URLError, TimeoutError, ValueError):
        raise ClaudeError("Claude was unavailable.") from None
    if not isinstance(message, dict) or message.get("stop_reason") != "end_turn":
        raise ClaudeError("Claude did not finish its structured response.")
    try:
        text = "".join(block["text"] for block in message["content"] if block["type"] == "text")
        result = json.loads(text)
    except (KeyError, TypeError, ValueError):
        raise ClaudeError("Claude returned invalid structured JSON.") from None
    if not isinstance(result, dict):
        raise ClaudeError("Claude returned an invalid structured object.")
    return result
