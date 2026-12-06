from src.server import start_service


def test_start_service():
    assert "started" in start_service()
