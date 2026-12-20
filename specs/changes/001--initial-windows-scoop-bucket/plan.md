# Plan: 001 — Initial Windows Scoop bucket

Windows distribution channel for the ArtCraft CLIs, equivalent to
`01Joseph-Hwang10/homebrew-artcraft` (Homebrew tap for macOS/Linux).

## Goal

A self-hosted [Scoop](https://scoop.sh) bucket — a plain git repository, the
direct Windows analog of a Homebrew tap — exposing every ArtCraft app CLI as
`scoop install artcraft/<app>-cli`, generated from upstream releases with the
same fail-closed discipline as the tap.

## Why a Scoop bucket

- Scoop buckets are git repos registered by URL: same self-hosted, unmoderated
  model as a Homebrew tap. winget has no self-hostable tap (its community repo
  is moderated, one PR per version — unsustainable for 17 fast-moving apps);
  Chocolatey requires NuGet packaging and community moderation.
- Scoop auto-shims `bin` entries onto PATH, supports x86_64 + ARM64, and
  verifies sha256 hashes from the manifest.

## Upstream asset evidence (probed across all 17 tap apps)

Probe method: GitHub API for the latest release + ranged HTTP fetch of each
zip's central directory (no full downloads). All 17 apps ship:

- `<app>-<ver>-windows-x64-portable.zip` and
  `<app>-<ver>-windows-arm64-portable.zip`
- entries for both in `SHA256SUMS.txt`
- `<app>-cli.exe` at the archive root after stripping the single top-level
  versioned directory (present in 15/17 apps; `photocraft` and `anicraft` ship
  flat archives), identically on x64 and arm64.
- Windows-VM smoke testing surfaced one Scoop semantic: Scoop extracts archives
  verbatim and does NOT flatten a single top-level directory (unlike Homebrew's
  staging). Manifests therefore carry a per-architecture `extract_dir` pointing
  at the versioned top directory when one exists.

Portable-mode markers observed at the archive root:

| Marker form | Apps |
|---|---|
| `portable` | figcraft |
| `portable.txt` | photocraft, pdfcraft, filmcraft, vectorcraft, designcraft, effectcraft, cadcraft, soundcraft, craft-anything |
| `<app>-portable` | anicraft |
| (none) | deckcraft, lightcraft, gridcraft, wordcraft, texturecraft, materialcraft |

A marker switches the CLI into portable mode: settings land inside the app
directory, which `scoop update` replaces — silent settings loss. The
generator therefore probes layout at generation time and emits `post_install`
cleanup for the exact markers observed; any unknown marker-like file fails
generation loudly. This restores the upstream default (settings in the user
profile config directory, upstream ADR 0094), matching the tap's Linux rule
that never installs the `<app>-portable` marker into the keg.

## Design

- Repo layout mirrors the tap 1:1: `apps.json` (copied verbatim) →
  `script/update.py` → `bucket/<app>-cli.json` + generated README table; daily
  cron regeneration, PR drift check, mechanical commits only.
- Version source of truth: the x64 portable zip filename (§3); arm64 must
  carry the same version; tag advisory but verified; hashes only from
  `SHA256SUMS.txt`.
- MSI assets are out of scope (§6): no installers, no elevation.
- `checkver: github` allowed (read-only `scoop status` detection); no
  `autoupdate` (§6) — manifests are generated artifacts.
- Manifest exposes `bin: <app>-cli.exe` only; the GUI binary riding along in
  the zip stays unexposed (§6).

## Verification plan

1. `python3 script/update.py` generates 17 manifests; re-run is a zero diff;
   `--check` is clean.
2. Windows smoke test: `scoop install` from the manifest path for at least one
   no-marker app (deckcraft) and one marker app (figcraft / photocraft);
   `<app>-cli --version` output matches the manifest version; markers absent
   from the installed app directory.

## Non-goals

- GUI shortcuts, MSI, winget/Chocolatey channels.
- Any CI install job: smoke tests stay a human/VM gate per §4 (mirrors the tap,
  whose CI is drift-check only).
