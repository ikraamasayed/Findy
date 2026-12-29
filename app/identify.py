"""Ask an NVIDIA NIM-hosted LLM to identify what a post describes.

NIM serves an OpenAI-compatible chat API. The key is read from the
environment (NVIDIA_API_KEY); it is never stored in the repo. The HTTP call
is injected so tests run without the network.

The model name is taken from NIM_MODEL. The default below is a placeholder
that has NOT been checked against the live NIM catalogue.
"""

import json
import os
import urllib.request

NIM_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_MODEL = "meta/llama-3.1-8b-instruct"  # unverified placeholder
PROMPT = (
    "You help a lost-pet board. Reply with JSON only: "
    '{"species": "cat|dog|rabbit|parrot|other|unknown", "colour": "<word or unknown>", '
    '"language": "<language of the text>"}. Text may be Hindi, Marathi, Hinglish or English.'
)


class IdentifyError(RuntimeError):
    pass


def _post(url: str, body: bytes, headers: dict) -> bytes:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed https URL
        return resp.read()


def identify(text: str, *, transport=_post, api_key: str | None = None, model: str | None = None) -> dict:
    """Return {'species', 'colour', 'language'} parsed from the model's JSON reply."""
    key = api_key if api_key is not None else os.environ.get("NVIDIA_API_KEY", "")
    if not key:
        raise IdentifyError("NVIDIA_API_KEY is not set")
    payload = {
        "model": model or os.environ.get("NIM_MODEL", DEFAULT_MODEL),
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "max_tokens": 120,
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    raw = transport(NIM_URL, json.dumps(payload).encode("utf-8"), headers)
    try:
        content = json.loads(raw)["choices"][0]["message"]["content"]
        result = json.loads(content)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise IdentifyError(f"unexpected NIM reply: {raw[:200]!r}") from exc
    return {
        "species": str(result.get("species", "unknown")),
        "colour": str(result.get("colour", "unknown")),
        "language": str(result.get("language", "unknown")),
    }
