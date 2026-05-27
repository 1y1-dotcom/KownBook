import os
from pathlib import Path


ENV_FILE_PATH = Path(__file__).resolve().parents[1] / ".env"


def load_default_env_file(environ=None):
    return load_env_file(env_path=ENV_FILE_PATH, environ=environ)


def load_env_file(env_path, environ=None):
    env_path = Path(env_path)
    target = environ if environ is not None else os.environ

    if not env_path.exists():
        return {}

    loaded = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()

        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue

        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]

        if key in target:
            loaded[key] = target[key]
            continue

        target[key] = value
        loaded[key] = value

    return loaded
