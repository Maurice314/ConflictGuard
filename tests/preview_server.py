"""Developer tool: run the UI against the SAMPLE test PC (not your real PC).

    python tests/preview_server.py   -> prints a URL to open in a browser
Useful for working on the interface on any OS. Never used by the app itself.
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("CONFLICTGUARD_DATA_DIR", tempfile.mkdtemp(prefix="cg-preview-"))

import conftest  # noqa: E402
from conflictguard import server as srv  # noqa: E402
from conflictguard.actions import Actions  # noqa: E402
from conflictguard.rules import load_db  # noqa: E402
from conflictguard.scan import full_scan  # noqa: E402


class _MP:
    def setitem(self, d, k, v):
        d[k] = v


def main(port=8790):
    conftest.install_fake_openrgb(_MP(), conftest.sample_devices())
    Actions._terminate = staticmethod(lambda pid, ct: "closed")
    db = load_db()
    app = srv.App(db=db, scan_fn=lambda: full_scan(db, probe_fn=conftest.sample_probe,
                                                   process_fn=conftest.sample_processes, now=conftest.NOW),
                  actions=Actions(db, process_lister=conftest.sample_processes))
    app.token = "preview-token"
    server, port = srv.make_server(app, port)
    print(f"http://127.0.0.1:{port}/#token={app.token}", flush=True)
    app.last_ping = time.time() + 10 ** 9
    server.serve_forever()


if __name__ == "__main__":
    main()
