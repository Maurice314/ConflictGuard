# Security

## Reporting a vulnerability

Please don't open a public issue for security problems. Use GitHub's **Report a vulnerability** button (Security tab > Advisories). We aim to reply within 7 days.

## Design

Conflict Guard runs as your normal user, without administrator rights.

**Local API.** The window talks to a small HTTP server inside the app:

- It listens on `127.0.0.1` only, on a random port.
- A random 256-bit token is created at every launch and passed to the window in the URL fragment (fragments aren't sent over the network). Every API call must include it in the `X-CG-Token` header, compared in constant time.
- The `Host` header must be exactly `127.0.0.1:<port>`, which blocks DNS-rebinding attacks. Any `Origin` header must match too.
- API calls must be `POST` with `Content-Type: application/json`, which plain web forms can't send. Bodies are limited to 64 KB, and every field is validated.
- Only a fixed list of static files is served, with a strict Content-Security-Policy (`script-src 'self'`, no inline scripts).

**Changing the PC.** The only change Conflict Guard can make is closing a program (`conflictguard/actions.py`):

1. Only products marked closable in the conflict database, matched by exact process name.
2. A hard-coded deny list always wins: Windows core processes, security software, Conflict Guard itself and its window.
3. Only processes owned by the signed-in user. Services and SYSTEM processes are never touched.
4. You see a plan of exactly what will close, with a warning for programs that also control fans or pumps, and must confirm. Plans are single-use, expire after two minutes, and the process is re-checked (same PID, same start time) before it's closed.
5. Closing is a normal terminate request, logged so Undo can reopen the same program.

Conflict Guard never stops services, edits the registry, uninstalls software or changes settings.

**Network.** No network access unless you turn on community updates. Then it only downloads one JSON file over HTTPS, limited to 1 MB, and validates it before use.

**Supply chain.** Dependencies are pinned to exact versions. Release builds run on GitHub Actions with SHA-256 checksums and build-provenance attestations. See [docs/signing-and-reproducible-builds.md](docs/signing-and-reproducible-builds.md).
