# Code signing and reproducible builds

_Researched 3 December 2026. Check the providers' current terms before applying._

## Why it matters

Unsigned Windows programs trigger SmartScreen's "Windows protected your PC" warning, and people are right to be careful about unknown downloads. Signing proves who published a file and that it hasn't been changed.

## Options

| Option | Cost | Fit for Conflict Guard |
|---|---|---|
| **SignPath Foundation** (free code signing for open-source projects) | Free | **Recommended.** Requires an OSI-approved license (GPL-3.0 qualifies), a public repository, builds that run in CI (the release workflow does), multi-factor authentication for team members, and a published code signing policy. The certificate is issued to SignPath Foundation, which appears as the publisher, and signed releases should say "Free code signing provided by SignPath.io, certificate by SignPath Foundation". The project must also **already be released** in the form to be signed, be actively maintained, and for downloadable programs have "a certain verifiable reputation", so apply after the first unsigned release on GitHub. Every signed release needs manual approval. Apply at signpath.org/apply. |
| **Microsoft Store** | Developer account required | Store-distributed apps are installed through the Store, which most users trust. Packaging as MSIX lets Microsoft sign the package. A good second channel. |
| **Azure Artifact Signing** (formerly Trusted Signing) | Basic plan $9.99/month | Microsoft-managed certificates. Identity validation is required, and availability for individuals has been limited by country; reports in 2025 said it was only open to organisations in the USA and Canada. Check eligibility first. |
| Commercial OV/EV certificate | Typically hundreds of dollars a year | Works anywhere, but requires identity checks and usually an adult or registered business. |

New certificates still build SmartScreen reputation gradually; warnings fade as more people install signed releases.

## What the project already does

- **CI builds.** `.github/workflows/release.yml` builds the app and installer on GitHub's servers from a tagged commit, so the source of every release is public.
- **Build provenance attestations.** Each release file gets a signed attestation linking it to the workflow run and commit. Anyone can verify it: `gh attestation verify <file> --repo Maurice314/ConflictGuard`.
- **Checksums.** `SHA256SUMS.txt` is published with every release.
- **Pinned dependencies.** `requirements.txt` and `requirements-build.txt` pin exact versions; each build records everything installed in `requirements-lock.txt`.
- **No UPX packing.** Compressed executables trigger more antivirus false positives, so it's turned off.
- **File details.** The executable carries version information (`packaging/version_info.txt`).

## Reproducible builds

A reproducible build means anyone building the same source with the same tools gets byte-for-byte identical files, proving the release wasn't tampered with. The build sets `PYTHONHASHSEED=0` and `SOURCE_DATE_EPOCH`, and uses pinned tools in a clean virtual environment.

PyInstaller output isn't guaranteed to be byte-identical across machines (paths, timestamps in some files, the Python installation). Steps toward full reproducibility, in order:

1. Pin hashes too: generate `requirements-build.txt` with `pip-compile --generate-hashes` and install with `--require-hashes`.
2. Always build releases in CI from a pinned runner image and Python version.
3. Compare two independent builds with a diff tool and remove the remaining differences.
4. Document the result here.

Until then, checksums and CI attestations are the strongest guarantee available.
