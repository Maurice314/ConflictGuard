"""Where Conflict Guard keeps its files.

Program files (web UI, bundled data) are read-only. User data lives in
%LOCALAPPDATA%\\ConflictGuard (or ~/.conflictguard on other systems), so the
app never needs administrator rights to save anything.
"""
import os
import sys


def resource_dir():
    """Folder holding the bundled web/ and data/ folders."""
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "conflictguard")   # PyInstaller bundle
    return os.path.dirname(os.path.abspath(__file__))


def data_dir():
    override = os.environ.get("CONFLICTGUARD_DATA_DIR")
    if override:
        path = override
    elif os.environ.get("LOCALAPPDATA"):
        path = os.path.join(os.environ["LOCALAPPDATA"], "ConflictGuard")
    else:
        path = os.path.join(os.path.expanduser("~"), ".conflictguard")
    os.makedirs(path, exist_ok=True)
    return path


def data_file(name):
    return os.path.join(data_dir(), name)


def bundled(*parts):
    return os.path.join(resource_dir(), *parts)
