from models import HealthPayload


def test_health_payload():
    p = HealthPayload(service="api")
    assert p.ok is True
