import json

import pytest

from agent_output import AgentOutputError, extract


def output(*items):
    return json.dumps({"items": list(items)})


def test_extracts_single_call():
    out = output({"type": "noop", "message": "x"}, {"type": "submit_registration", "response": '{"a":1}'})
    assert extract(out, "submit_registration", "response") == '{"a":1}'


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"type": "submit_registration", "response": "a"}, {"type": "submit_registration", "response": "b"}],
        [{"type": "submit_registration", "response": ""}],
        [{"type": "submit_registration", "response": 1}],
        [{"type": "submit_registration"}],
    ],
)
def test_rejects_missing_duplicate_or_empty(items):
    with pytest.raises(AgentOutputError):
        extract(output(*items), "submit_registration", "response")


def test_rejects_non_json():
    with pytest.raises(AgentOutputError):
        extract("not json", "submit_registration", "response")
