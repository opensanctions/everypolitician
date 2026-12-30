"""Locate the reference data that several jobs read or write."""

import os
from pathlib import Path, PurePath

ENV = "PEPKIT_REFDATA_PATH"


class MissingRefData(FileNotFoundError):
    """The reference data directory or a file in it does not exist."""


def refdata_root() -> Path:
    """Return the reference data directory.

    Set `PEPKIT_REFDATA_PATH` to read from another checkout or a mounted copy;
    otherwise this is the `data/` directory of the monorepo pepkit runs from.
    """
    configured = os.environ.get(ENV)
    root = Path(configured) if configured else Path(__file__).parents[2] / "data"
    if not root.is_dir():
        raise MissingRefData(f"No reference data at {root}, set {ENV}")
    return root


def refdata_path(*parts: str) -> Path:
    """Return an existing file or directory inside the reference data."""
    relative = PurePath(*parts)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Reference data path must stay inside the root: {relative}")
    path = refdata_root() / relative
    if not path.exists():
        raise MissingRefData(f"No reference data at {path}, set {ENV}")
    return path
