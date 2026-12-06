import yaml


def load_settings(raw_yaml: str) -> dict:
    return yaml.safe_load(raw_yaml)


if __name__ == "__main__":
    cfg = load_settings("service: payments\nport: 8080\n")
    print("Loaded config:", cfg)
