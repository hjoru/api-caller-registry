from callers import load_callers, validate_callers


def test_repo_callers_json_is_valid():
    assert validate_callers(load_callers()) == []


def test_validation_errors():
    errors = validate_callers([
        {"id": "ok-id", "owner": "a"},
        {"id": "ok-id", "owner": "a"},
        {"id": "Bad_ID", "owner": "a"},
        {"id": "no-owner", "owner": ""},
        {"id": "has-key", "owner": "a", "public_key": "x"},
    ])
    assert len(errors) == 4
