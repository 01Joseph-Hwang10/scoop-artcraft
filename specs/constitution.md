# Constitution — artcraft-cli-scoop-bucket

Governing principles for every change in this repository. Amendments require a
new entry in `specs/changes/`.

## 1. Spec-driven workflow

- No implementation starts without a plan under `specs/changes/<NNN>--<slug>/plan.md`.
- Each change gets its own numbered directory; completed changes are never edited
  retroactively — corrections go into a new change directory.
- This constitution lives in `specs/constitution.md` and outranks any plan.

## 2. Generated, not hand-edited

- `bucket/*.json` manifests are build artifacts produced by `script/update.py` from
  `apps.json` + upstream GitHub releases. Never edit a manifest by hand; fix the
  generator, then regenerate.
- The `## Available CLIs` table in `README.md`, between the
  `generated:available-clis:start` / `:end` markers, is likewise a generated
  artifact of `script/update.py`. Never hand-edit inside the markers; fix the
  generator (or `apps.json` `readme` metadata), then regenerate. Prose outside
  the markers stays hand-edited.
- The update script must be idempotent: re-running it on unchanged upstream
  releases produces zero diffs.

## 3. Version lockstep (fail closed)

- A manifest's `version` must equal the app release version embedded in the
  Windows x64 asset filename (`<app>-<ver>-windows-x64-portable.zip`), which is
  the single source of truth. The arm64 asset
  (`<app>-<ver>-windows-arm64-portable.zip`) must carry the same version. The
  git tag (`v<ver>`) is advisory but verified.
- If the tag and asset version disagree, if the expected asset is missing, or if
  a sha256 cannot be obtained from the release's `SHA256SUMS.txt`, the script
  fails loudly for that app and leaves the existing manifest untouched. It must
  never guess, fall back to partial data, or publish a broken manifest.
- Checksums come only from the upstream `SHA256SUMS.txt`; the script does not
  compute checksums itself.

## 4. Integrity gates

- A change is done only when `python3 script/update.py --check` is clean and a
  Windows install smoke test (`scoop install <path-to-manifest>` +
  `<app>-cli --version`) succeeds.
- CI must reproduce the generation step and fail if committed manifests — or the
  README's generated region — drift from what the generator would produce.

## 5. Upstream respect

- Only apps that ship the tracked release assets for every supported Windows
  architecture (x86_64 + ARM64 portable zips, plus `SHA256SUMS.txt`) are
  tracked. New apps are added by appending to `apps.json` — never by
  special-casing in the generator.
- Apps that stop publishing the expected assets are reported, not silently
  dropped: their last-known-good manifest stays pinned until a human decides.

## 6. Scope discipline

- This bucket installs CLIs only. GUI shortcuts (the `<app>.exe` binaries that
  ride along in the release zips) are out of scope: nothing is exposed on PATH
  except `<app>-cli.exe`, and no shortcuts are created.
- The tracked asset is the portable zip only — never the MSI. No installers, no
  elevation, no install scripts beyond `post_install` marker cleanup.
- Layout probe at generation time: the generator reads each zip's central
  directory (ranged HTTP fetch, no full download) and requires `<app>-cli.exe`
  at the archive root — flat archives are extracted as-is; archives with a
  single top-level versioned directory carry a per-architecture `extract_dir`
  pointing at it (Scoop, unlike Homebrew, does not flatten that directory
  itself). The x64 and arm64 archives must agree on layout, or generation
  fails.
- Portable-mode markers (`portable`, `portable.txt`, `<app>-portable`, and
  `<app>-portable.txt`) switch the CLI into portable mode, storing settings
  inside the app directory — which `scoop update` replaces, losing settings.
  Manifests must remove every observed marker via `post_install`, restoring the
  upstream default mode with settings in the user profile config directory
  (upstream ADR 0094). Any unknown marker-like file fails generation loudly.
- License metadata: manifests declare `MIT OR Apache-2.0` per the NOTICE
  shipped inside the release assets. If a future NOTICE changes terms, that is
  a human-reviewed template change, never an automated one.
- No `autoupdate`: manifests are generated artifacts (§2, §3). `checkver:
  github` is allowed — it is read-only version detection for `scoop status`
  and never mutates manifests.

## 7. Automation safety

- CI automation may commit and push only mechanical generator output (manifest
  regeneration and the regenerated README `## Available CLIs` table). Any
  behavioral change to the generator, template, `apps.json` (including its
  `readme` metadata), or the markers/row shape requires a reviewed pull request.
- The README generation must fail closed: markers missing or malformed → no
  write; any app failing → no README rewrite, so the table can never advertise
  a version without a matching manifest.
