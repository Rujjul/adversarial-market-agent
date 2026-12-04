from pathlib import Path
from typing import Any

import yaml


def load_config(path: str | Path = "config/default.yaml") -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as stream:
        value = yaml.safe_load(stream)
    if not isinstance(value, dict):
        raise ValueError("Configuration root must be a mapping")
    return value


def load_scenario(name: str, directory: str | Path = "config/scenarios") -> dict[str, Any]:
    path = Path(directory) / f"{name}.yaml"
    with path.open("r", encoding="utf-8") as stream:
        value = yaml.safe_load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Scenario {name!r} must have a mapping at its root")
    return value
