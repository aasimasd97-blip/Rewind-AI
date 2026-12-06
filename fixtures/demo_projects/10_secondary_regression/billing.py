def apply_tax(amount: float, rate: float) -> float:
    return round(amount * (1.0 + rate), 2)


def calculate_invoice(items: list[float], tax_rate: float = 0.1) -> float:
    # Bug: passes string instead of float to apply_tax
    subtotal = sum(items)
    return apply_tax(subtotal, str(tax_rate))


if __name__ == "__main__":
    print("Invoice:", calculate_invoice([50.0, 50.0]))
