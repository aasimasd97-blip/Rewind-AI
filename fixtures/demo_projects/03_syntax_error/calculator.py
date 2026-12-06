def calculate_discount(price: float, rate: float) -> float
    if rate < 0 or rate > 1:
        raise ValueError("rate must be between 0 and 1")
    return round(price * (1.0 - rate), 2)


if __name__ == "__main__":
    print("Discounted:", calculate_discount(100.0, 0.2))
