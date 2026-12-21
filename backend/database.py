"""SQLite access for the pilot."""

import os
import sqlite3
from pathlib import Path

DEFAULT_DATABASE = Path(__file__).resolve().parent.parent / "undercover.sqlite3"


def connect() -> sqlite3.Connection:
    """Open the configured pilot database."""
    path = os.environ.get("UNDERCOVER_DB_PATH", str(DEFAULT_DATABASE))
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection
