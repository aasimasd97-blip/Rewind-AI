from app import load_settings


def test_load_settings():
    res = load_settings("env: prod\nretries: 3\n")
    assert res["env"] == "prod"
    assert res["retries"] == 3
