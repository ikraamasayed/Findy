import json

import pytest

from app.identify import NIM_URL, IdentifyError, identify


def _reply(content: str) -> bytes:
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


def test_identify_parses_model_json_and_sends_bearer_key():
    seen = {}

    def fake(url, body, headers):
        seen.update(url=url, body=json.loads(body), headers=headers)
        return _reply('{"species": "cat", "colour": "white", "language": "marathi"}')

    result = identify("safed billi haravli", transport=fake, api_key="test-key", model="m")

    assert result == {"species": "cat", "colour": "white", "language": "marathi"}
    assert seen["url"] == NIM_URL
    assert seen["headers"]["Authorization"] == "Bearer test-key"
    assert seen["body"]["model"] == "m"
    assert seen["body"]["messages"][1]["content"] == "safed billi haravli"


def test_missing_key_is_refused_before_any_call(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    def never(*_):
        raise AssertionError("must not call the network without a key")

    with pytest.raises(IdentifyError, match="NVIDIA_API_KEY"):
        identify("white cat", transport=never)


def test_bad_reply_raises_instead_of_guessing():
    with pytest.raises(IdentifyError):
        identify("white cat", transport=lambda *_: b'{"error": "rate limited"}', api_key="k")
