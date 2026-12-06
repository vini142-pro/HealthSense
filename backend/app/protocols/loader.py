"""Loader and validator for YAML complaint protocols."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from app.protocols.schema import ComplaintProtocol

PROTOCOLS_DIR = Path(__file__).resolve().parent


def load_protocol_file(path: Path) -> ComplaintProtocol:
    """Load and validate a single YAML protocol file against ComplaintProtocol schema."""
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)
    if not isinstance(raw, dict):
        raise ValueError(f"Protocol file '{path.name}' must contain a YAML mapping.")
    return ComplaintProtocol.model_validate(raw)


def load_all_protocols(protocols_dir: str | Path | None = None) -> dict[str, ComplaintProtocol]:
    """Load and validate all *.yaml complaint protocols in `protocols_dir`."""
    directory = Path(protocols_dir) if protocols_dir else PROTOCOLS_DIR
    loaded: dict[str, ComplaintProtocol] = {}
    for path in sorted(directory.glob("*.yaml")):
        protocol = load_protocol_file(path)
        if protocol.complaint in loaded:
            raise ValueError(f"Duplicate complaint key '{protocol.complaint}' in '{path.name}'.")
        loaded[protocol.complaint] = protocol
    return loaded


@lru_cache
def get_protocol_bank() -> dict[str, ComplaintProtocol]:
    """Return cached validated complaint protocols."""
    return load_all_protocols()
