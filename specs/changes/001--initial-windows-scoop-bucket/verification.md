# Verification: 001 — Initial Windows Scoop bucket

## Environment

- Windows 11, ARM64
- Scoop v0.6.0, git 2.56.1
- Install scope: the 10 CLIs the maintainer also tracks via the Homebrew tap —
  deckcraft, figcraft, photocraft, pdfcraft, filmcraft, vectorcraft, gridcraft,
  lightcraft, wordcraft, effectcraft.

## Generator checks (host, macOS)

- `python3 script/update.py` generated all 17 manifests; re-run produced zero
  diffs (idempotent).
- `python3 script/update.py --check` exits 0 on the committed tree.
- All manifests parse as JSON; `bin` matches `<app>-cli.exe` per manifest;
  64bit/arm64 hashes differ; `extract_dir` present exactly for the 15
  strip-class apps and absent for the flat pair (photocraft, anicraft).

## Windows install smoke test

Installed via `scoop install <path-to-manifest>` for all 10 scoped apps; every
download passed Scoop's hash check against the manifest hashes (sourced from
upstream `SHA256SUMS.txt`).

| CLI | Manifest | `--version` observed | Markers in app dir |
|---|---|---|---|
| deckcraft-cli | 0.20.0 | deckcraft-cli 0.20.0 | none |
| figcraft-cli | 0.21.0 | figcraft-cli 0.21.0 | none |
| photocraft-cli | 0.24.6 | photocraft-cli 0.24.6 (3d66f4ef4, 2026-12-10) | none |
| pdfcraft-cli | 0.23.2 | pdfcraft-cli 0.23.2 (+info lines) | none |
| filmcraft-cli | 0.21.1 | filmcraft-cli 0.21.1 | none |
| vectorcraft-cli | 0.26.0 | vectorcraft-cli 0.26.0 | none |
| gridcraft-cli | 0.20.0 | gridcraft-cli 0.20.0 | none |
| lightcraft-cli | 0.23.0 | lightcraft-cli 0.23.0 | none |
| wordcraft-cli | 0.21.0 | wordcraft-cli 0.21.0 | none |
| effectcraft-cli | 0.27.0 | effectcraft-cli 0.27.0 | none |

- Every manifest version equals the installed CLI version (§3 lockstep).
- `post_install` ran for every marker-carrying app; no portable-marker files
  (`portable`, `portable.txt`, `<app>-portable`) remain in any app directory.

## Bucket UX

- `scoop bucket add artcraft <git-url>` against a local clone: "Checking
  repo... OK", bucket registered with 17 manifests.
- `scoop search deckcraft-cli` resolves through the bucket.
- `scoop status`: "Everything is ok!".

## Publication and re-point (completes rollout)

- Published as https://github.com/01Joseph-Hwang10/scoop-artcraft (public,
  default branch `main`); raw manifest URLs serve correctly.
- CI `workflow_dispatch` run passed in 34s: generator ran on ubuntu-latest,
  confirmed no drift, committed nothing (expected no-op).
- Test environment re-pointed from the local clone to the published URL:
  `scoop bucket rm artcraft` + `scoop bucket add artcraft
  https://github.com/01Joseph-Hwang10/scoop-artcraft` — 17 manifests
  registered, `scoop search` resolves through the GitHub-sourced bucket.
- End-to-end user path: `scoop uninstall deckcraft-cli` then `scoop install
  artcraft/deckcraft-cli` from the published bucket — installed 0.20.0, hash
  verified, `deckcraft-cli 0.20.0`, no portable markers in the app dir.

## Issues found and fixed during verification

1. Scoop extracts archives verbatim and does not flatten a single top-level
   directory (unlike Homebrew staging). Fixed in 5cfdeac by emitting a
   per-architecture `extract_dir` pointing at the versioned top directory;
   flat archives carry no `extract_dir`. Constitution §6 and plan updated.

## Observation notes (upstream CLI behavior, no action needed)

- `photocraft-cli --version` appends build metadata (`(3d66f4ef4, 2026-12-10)`)
  after the semver.
- `pdfcraft-cli --version` prints community/link lines after the version.
- The installer ran elevated (SSH session), so Scoop was installed with its
  documented `-RunAsAdmin` flag; bucket add/installs behave identically.
