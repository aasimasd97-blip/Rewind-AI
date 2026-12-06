from module_a import get_prefix


def format_greeting(prefix: str, name: str) -> str:
    return f"{prefix}, {name}!"


def default_greeting(name: str) -> str:
    return format_greeting(get_prefix(), name)
