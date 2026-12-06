from module_b import format_greeting


def get_prefix() -> str:
    return "Hello"


def greet(name: str) -> str:
    return format_greeting(get_prefix(), name)


if __name__ == "__main__":
    print(greet("Rewind"))
