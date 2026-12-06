from pricing import compute_total


def run_checkout() -> float:
    return compute_total([10.0, 20.0])


if __name__ == "__main__":
    print("Total:", run_checkout())
