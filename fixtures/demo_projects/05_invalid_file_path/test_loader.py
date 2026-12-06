from loader import load_app_config


def test_load_app_config():
    cfg = load_app_config()
    assert cfg["service_name"] == "rewind-demo-loader"
