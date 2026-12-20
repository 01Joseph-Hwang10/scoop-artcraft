#!/usr/bin/env python3
"""Regenerate bucket/*.json Scoop manifests from apps.json and upstream GitHub releases.

Constitution (specs/constitution.md):
- Manifests are generated artifacts; never edit them by hand.
- `version` is derived from the release asset FILENAME (source of truth).
  The windows-x64 portable zip is authoritative; the arm64 portable zip must
  carry the same version, and the git tag is verified against it. If the
  expected asset / checksum is missing, that app fails loudly and its existing
  manifest is left untouched.
- Checksums come only from the release's SHA256SUMS.txt.
- Layout probe: the generator reads each zip's central directory (ranged HTTP
  fetch — never a full download) and requires `<app>-cli.exe` at the archive
  root after stripping the single top-level versioned directory when present.
  Portable-mode markers are recorded and later removed by the manifest's
  `post_install`; unknown marker-like files fail generation.

Usage:
  python3 script/update.py           # regenerate manifests + README CLI table
  python3 script/update.py --check   # CI drift check: exit 1 if any manifest or
                                     # the README table would change; writes nothing
"""

import argparse
import json
import re
import shutil
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
APPS_JSON = REPO_ROOT / "apps.json"
BUCKET_DIR = REPO_ROOT / "bucket"
README_PATH = REPO_ROOT / "README.md"

README_SECTION_RE = re.compile(
    r"<!-- generated:available-clis:start -->\n(?P<table>.*?)\n<!-- generated:available-clis:end -->",
    re.DOTALL,
)

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
# The windows-x64 portable zip is the version source of truth (constitution §3);
# the arm64 zip must carry the same version.
X64_ASSET_RE_TMPL = r"^{app}-(.+)-windows-x64-portable\.zip$"
X64_ASSET_TMPL = "{app}-{version}-windows-x64-portable.zip"
ARM64_ASSET_TMPL = "{app}-{version}-windows-arm64-portable.zip"

SCHEMA_URL = "https://raw.githubusercontent.com/ScoopInstaller/Scoop/master/schema.json"
LICENSE_SPDX = "MIT OR Apache-2.0"

# Portable-mode marker forms observed upstream. The generator records which are
# present per app and emits post_install cleanup for exactly those; any other
# marker-like root file fails generation loudly (constitution §6).
MARKER_KNOWN_FORMS = ("portable", "portable.txt", "{app}-portable", "{app}-portable.txt")
MARKER_SUBSTRING = "portable"

EOCD_SIGNATURE = b"PK\x05\x06"
CENTRAL_DIR_SIGNATURE = b"PK\x01\x02"
CD_TAIL_BYTES = 262144

# Transient upstream failures (e.g. release CDN 504s) are retried instead of
# failing the whole run; see fetch_with_retries.
MAX_FETCH_ATTEMPTS = 3
FETCH_BACKOFF_SECONDS = 2.0
RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}


def fail(msg: str) -> None:
    raise RuntimeError(msg)


def fetch_with_retries(fetch, description: str):
    """Run a network fetch, retrying transient upstream failures with backoff."""
    for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
        try:
            return fetch()
        except urllib.error.HTTPError as error:
            retryable = error.code in RETRYABLE_HTTP_STATUSES
        except urllib.error.URLError as error:  # timeouts, DNS hiccups, etc.
            retryable = True
        except subprocess.CalledProcessError as error:
            retryable = any(
                str(status) in (error.stderr or "") for status in RETRYABLE_HTTP_STATUSES
            )
        if not retryable or attempt == MAX_FETCH_ATTEMPTS:
            raise
        delay = FETCH_BACKOFF_SECONDS * (2 ** (attempt - 1))
        print(
            f"{description}: transient error ({error}); retrying in {delay:g}s "
            f"(attempt {attempt + 1}/{MAX_FETCH_ATTEMPTS})",
            file=sys.stderr,
        )
        time.sleep(delay)


def gh_api(path: str) -> dict:
    """GitHub API GET. Prefers authenticated `gh`, falls back to unauthenticated."""
    if shutil.which("gh"):
        def fetch_via_gh() -> dict:
            result = subprocess.run(
                ["gh", "api", path],
                capture_output=True, text=True, check=True, timeout=60,
            )
            return json.loads(result.stdout)

        return fetch_with_retries(fetch_via_gh, f"gh api {path}")

    def fetch_via_urllib() -> dict:
        request = urllib.request.Request(f"https://api.github.com/{path}")
        request.add_header("Accept", "application/vnd.github+json")
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode())

    return fetch_with_retries(fetch_via_urllib, f"GitHub API {path}")


def download_text(url: str) -> str:
    def fetch() -> str:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read().decode()

    return fetch_with_retries(fetch, f"download {url}")


def download_range(url: str, first_byte: int, last_byte: int) -> bytes:
    """Fetch one byte range. Explicit 'bytes=A-B' headers are used because some
    networks mangle suffix-range requests."""

    def fetch() -> bytes:
        request = urllib.request.Request(url)
        request.add_header("Range", f"bytes={first_byte}-{last_byte}")
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()

    return fetch_with_retries(fetch, f"range fetch {url}")


def remote_size(url: str) -> int:
    """Total file size via a 1-byte range request's Content-Range response."""

    def fetch() -> int:
        request = urllib.request.Request(url)
        request.add_header("Range", "bytes=0-0")
        with urllib.request.urlopen(request, timeout=60) as response:
            content_range = response.headers.get("Content-Range")
            if not content_range:
                fail(f"{url}: no Content-Range on ranged response")
            return int(content_range.rsplit("/", 1)[1])

    return fetch_with_retries(fetch, f"size probe {url}")


def zip_central_directory_names(url: str) -> list:
    """List a zip's entry names via ranged fetches of its central directory."""
    size = remote_size(url)
    data = download_range(url, max(0, size - CD_TAIL_BYTES), size - 1)
    eocd_offset = data.rfind(EOCD_SIGNATURE)
    if eocd_offset < 0:
        fail(f"{url}: EOCD not found in ranged tail")
    (_, _, _, _, entry_total, cd_size, _, _) = struct.unpack(
        "<IHHHHIIH", data[eocd_offset:eocd_offset + 22]
    )

    if cd_size + 22 > len(data):  # refetch a tail guaranteed to cover the CD
        size = remote_size(url)
        data = download_range(url, size - (cd_size + 22 + 4096), size - 1)
        eocd_offset = data.rfind(EOCD_SIGNATURE)
        if eocd_offset < 0:
            fail(f"{url}: EOCD not found in ranged tail")
        (_, _, _, _, entry_total, cd_size, _, _) = struct.unpack(
            "<IHHHHIIH", data[eocd_offset:eocd_offset + 22]
        )

    central_dir = data[eocd_offset - cd_size:eocd_offset]
    names, position = [], 0
    while position + 46 <= len(central_dir) and \
            central_dir[position:position + 4] == CENTRAL_DIR_SIGNATURE:
        name_len = struct.unpack_from("<H", central_dir, position + 28)[0]
        extra_len = struct.unpack_from("<H", central_dir, position + 30)[0]
        comment_len = struct.unpack_from("<H", central_dir, position + 32)[0]
        names.append(central_dir[position + 46:position + 46 + name_len].decode("utf-8"))
        position += 46 + name_len + extra_len + comment_len
    if len(names) != entry_total:
        fail(f"{url}: parsed {len(names)} central-directory entries, EOCD declares {entry_total}")
    return names


def analyze_layout(names: list, app: str, version: str, arch: str) -> dict:
    """Derive the archive root layout and portable markers, fail-closed.

    Scoop strips a single top-level directory when the archive has exactly one,
    so the CLI is expected at the archive root either way.
    """
    top_dir = f"{app}-{version}-windows-{arch}-portable"
    top_entries = {name.split("/", 1)[0] for name in names}
    if top_entries == {top_dir} and all(name.startswith(top_dir + "/") for name in names):
        root_names = [name[len(top_dir) + 1:] for name in names]
        strips_top_dir = True
    elif all("/" not in name for name in names):
        root_names = list(names)
        strips_top_dir = False
    else:
        fail(f"{app}/{arch}: unexpected mixed archive layout (top entries: {sorted(top_entries)})")

    cli_exe = f"{app}-cli.exe"
    if cli_exe not in root_names:
        fail(f"{app}/{arch}: '{cli_exe}' not at archive root")

    root_files = [name for name in root_names if "/" not in name]
    markers = sorted(name for name in root_files if MARKER_SUBSTRING in name.lower())
    known = {form.format(app=app) for form in MARKER_KNOWN_FORMS}
    unknown = [marker for marker in markers if marker not in known]
    if unknown:
        fail(f"{app}/{arch}: unknown portable-marker-like files {unknown} at archive root")

    return {"strips_top_dir": strips_top_dir, "top_dir": top_dir, "markers": markers}


def sha256_from_sums(sums_text: str, filename: str, app: str, tag: str) -> str:
    """Look up one filename's sha256 in a SHA256SUMS.txt body, fail-closed."""
    for line in sums_text.splitlines():
        line = line.strip()
        if not line:
            continue
        digest, _, name = line.partition("  ")
        if name.strip() == filename:
            digest = digest.strip()
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                fail(f"{app}: invalid sha256 for '{filename}' in SHA256SUMS.txt")
            return digest
    fail(f"{app}: no sha256 for '{filename}' in release {tag}'s SHA256SUMS.txt")


def fetch_release(app: str, org: str) -> dict:
    """Return release info for the app's latest release, fail-closed."""
    release = gh_api(f"repos/{org}/{app}/releases/latest")
    tag = release.get("tag_name", "")
    assets = release.get("assets", [])

    pattern = re.compile(X64_ASSET_RE_TMPL.format(app=re.escape(app)))
    matching = [a for a in assets if pattern.fullmatch(a.get("name", ""))]
    if not matching:
        fail(f"{app}: no asset matching {X64_ASSET_RE_TMPL.format(app=app)} in release {tag}")

    asset = matching[0]
    version = pattern.fullmatch(asset["name"]).group(1)
    if not SEMVER_RE.fullmatch(version):
        fail(f"{app}: version '{version}' parsed from asset name is not semver")

    # Tag is advisory; asset filename is the source of truth (constitution §3).
    if tag.lstrip("vV") != version:
        fail(f"{app}: tag '{tag}' disagrees with asset version '{version}' — refusing to generate")

    x64_name = X64_ASSET_TMPL.format(app=app, version=version)
    arm64_name = ARM64_ASSET_TMPL.format(app=app, version=version)
    asset_urls = {a["name"]: a["browser_download_url"] for a in assets}
    for required in (x64_name, arm64_name):
        if required not in asset_urls:
            fail(f"{app}: release {tag} has no '{required}' asset for the x64 version {version}")

    sums_url = asset_urls.get("SHA256SUMS.txt")
    if not sums_url:
        fail(f"{app}: release {tag} has no SHA256SUMS.txt")
    sums_text = download_text(sums_url)

    x64_sha256 = sha256_from_sums(sums_text, x64_name, app, tag)
    arm64_sha256 = sha256_from_sums(sums_text, arm64_name, app, tag)

    x64_layout = analyze_layout(
        zip_central_directory_names(asset_urls[x64_name]), app, version, "x64"
    )
    arm64_layout = analyze_layout(
        zip_central_directory_names(asset_urls[arm64_name]), app, version, "arm64"
    )
    if x64_layout["markers"] != arm64_layout["markers"] or \
            x64_layout["strips_top_dir"] != arm64_layout["strips_top_dir"]:
        fail(f"{app}: x64 and arm64 archive layouts disagree: {x64_layout} vs {arm64_layout}")

    return {
        "app": app, "org": org, "version": version, "tag": tag,
        "x64_url": asset_urls[x64_name], "arm64_url": asset_urls[arm64_name],
        "x64_sha256": x64_sha256, "arm64_sha256": arm64_sha256,
        "markers": x64_layout["markers"], "strips_top_dir": x64_layout["strips_top_dir"],
    }


def render_manifest(info: dict, desc: str) -> str:
    app = info["app"]
    version = info["version"]

    def arch_entry(arch: str, url: str, sha256: str) -> dict:
        entry = {"url": url, "hash": sha256}
        if info["strips_top_dir"]:
            # Scoop extracts archives verbatim (it does not flatten a single
            # top-level directory like Homebrew does), so point extract_dir at
            # the versioned top directory to land the CLI at the app root.
            entry["extract_dir"] = f"{app}-{version}-windows-{arch}-portable"
        return entry

    manifest = {
        "$schema": SCHEMA_URL,
        "version": version,
        "description": desc,
        "homepage": f"https://github.com/{info['org']}/{app}",
        "license": LICENSE_SPDX,
        "architecture": {
            "64bit": arch_entry("x64", info["x64_url"], info["x64_sha256"]),
            "arm64": arch_entry("arm64", info["arm64_url"], info["arm64_sha256"]),
        },
        "bin": f"{app}-cli.exe",
    }
    if info["markers"]:
        # Portable-mode markers would store settings inside the app directory,
        # which scoop update replaces — remove them to keep the upstream
        # default mode (settings in the user profile config directory, §6).
        manifest["post_install"] = [
            f'Remove-Item -LiteralPath "$dir\\{marker}" -Force -ErrorAction SilentlyContinue'
            for marker in info["markers"]
        ]
    manifest["checkver"] = "github"
    return json.dumps(manifest, indent=2) + "\n"


def validate_readme_meta(app: str, meta) -> dict:
    """Validate one app's apps.json `readme` entry, fail-closed."""
    if not isinstance(meta, dict):
        fail(f"{app}: apps.json 'readme' entry is missing or not an object")
    for field in ("display_name", "tagline"):
        value = meta.get(field)
        if not isinstance(value, str) or not value.strip():
            fail(f"{app}: apps.json 'readme.{field}' is missing or empty")
        if "|" in value or "\n" in value:
            fail(f"{app}: apps.json 'readme.{field}' must not contain '|' or newlines")
    return meta


def render_readme_table(infos: list, readme_meta: dict) -> str:
    """Render the generated `## Available CLIs` table (deterministic output)."""
    lines = ["| Manifest | App | Latest |", "|---|---|---|"]
    for info in infos:
        app = info["app"]
        meta = validate_readme_meta(app, readme_meta.get(app))
        lines.append(
            f"| `{app}-cli` | [{meta['display_name']}]"
            f"(https://github.com/{info['org']}/{app}) — {meta['tagline']}"
            f" | {info['version']} |"
        )
    return "\n".join(lines)


def update_readme(infos: list, readme_meta: dict, check: bool) -> bool:
    """Rewrite (or, in check mode, diff-verify) the README generated section.

    Fail-closed per constitution §2: missing or duplicated markers abort with
    no write. Returns True if the committed section drifts from generator
    output (only meaningful in check mode).
    """
    text = README_PATH.read_text()
    matches = list(README_SECTION_RE.finditer(text))
    if not matches:
        fail("README.md: no 'generated:available-clis' start/end markers found")
    if len(matches) > 1:
        fail(f"README.md: found {len(matches)} 'generated:available-clis' marker pairs; expected exactly 1")

    match = matches[0]
    table = render_readme_table(infos, readme_meta)
    new_text = text[: match.start("table")] + table + text[match.end("table") :]

    drift = new_text != text
    if not check and drift:
        README_PATH.write_text(new_text)
    return drift


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="CI mode: exit 1 if any manifest would change; write nothing")
    args = parser.parse_args()

    config = json.loads(APPS_JSON.read_text())
    org = config["github_org"]
    descriptions = config.get("descriptions", {})
    readme_meta = config.get("readme", {})

    BUCKET_DIR.mkdir(exist_ok=True)

    statuses, errors = [], []
    successful = []  # release infos for apps that fetched cleanly, in apps.json order
    for app in config["apps"]:
        try:
            info = fetch_release(app, org)
            successful.append(info)
            desc = descriptions.get(app)
            if not desc:
                fail(f"{app}: no description in apps.json")
            if len(desc) > 100:
                fail(f"{app}: description longer than 100 chars")

            manifest_path = BUCKET_DIR / f"{app}-cli.json"
            rendered = render_manifest(info, desc)

            if args.check:
                current = manifest_path.read_text() if manifest_path.exists() else ""
                drift = current != rendered
                statuses.append(f"{'DRIFT ' if drift else 'OK    '} {app}-cli {info['version']} ({info['tag']})")
                if drift:
                    errors.append(f"{app}: committed manifest drifts from generator output")
            else:
                if manifest_path.exists() and manifest_path.read_text() == rendered:
                    statuses.append(f"OK     {app}-cli {info['version']} ({info['tag']}) (unchanged)")
                else:
                    manifest_path.write_text(rendered)
                    statuses.append(f"WROTE  {app}-cli {info['version']} ({info['tag']})")
        except Exception as error:  # noqa: BLE001 — fail closed per app, keep going
            errors.append(str(error))
            statuses.append(f"FAILED {app}: {error}")

    print("\n".join(statuses))

    # README's generated region is rewritten only when every app succeeded, so
    # the table can never advertise a version without a matching manifest
    # (constitution §2/§7 fail-closed rule).
    if not errors:
        try:
            drift = update_readme(successful, readme_meta, args.check)
            if args.check:
                statuses.append("OK     README.md (available CLIs table)" if not drift
                                else "DRIFT  README.md (available CLIs table)")
                if drift:
                    errors.append("README.md generated section drifts from generator output")
            elif drift:
                statuses.append("WROTE  README.md (available CLIs table)")
            else:
                statuses.append("OK     README.md (available CLIs table) (unchanged)")
        except Exception as error:  # noqa: BLE001 — fail closed, no partial write
            errors.append(str(error))
            statuses.append(f"FAILED README.md: {error}")

    if errors:
        print(f"\n{len(errors)} app(s) failed:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
