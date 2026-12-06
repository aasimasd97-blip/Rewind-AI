import json
from pathlib import Path


def load_app_config() -> dict:
    with open("data/confg.json", "r", encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    print(load_app_config())
