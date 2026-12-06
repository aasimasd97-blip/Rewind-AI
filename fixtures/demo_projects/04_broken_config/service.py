import os


def get_runtime_config() -> dict:
    return {
        "env": os.environ["APP_ENV"],
        "port": int(os.getenv("APP_PORT", "8000")),
    }


if __name__ == "__main__":
    print("Config:", get_runtime_config())
