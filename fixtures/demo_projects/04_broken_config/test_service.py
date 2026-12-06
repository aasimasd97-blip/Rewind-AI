from service import get_runtime_config


def test_runtime_config():
    cfg = get_runtime_config()
    assert "env" in cfg
    assert cfg["port"] == 8000
