"""Small, safe JSON storage helpers (atomic writes, tolerant reads)."""
import json
import os
import tempfile

from .paths import data_file


def read_json(name, default):
    path = data_file(name)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(name, value):
    """Write atomically so a crash mid-write never leaves a corrupt file."""
    path = data_file(name)
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(value, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
