from billing import apply_tax, calculate_invoice


def test_apply_tax():
    assert apply_tax(100.0, 0.2) == 120.0


def test_calculate_invoice():
    assert calculate_invoice([50.0, 50.0], tax_rate=0.1) == 110.0
