# ArtCraft CLI Scoop Bucket

[Scoop](https://scoop.sh) bucket for the command-line interfaces of the
[ArtCraft](https://github.com/storytold) Crafting Apps.

Works on **Windows** 10 and 11 (x86_64 and ARM64).

Every manifest tracks the app's upstream GitHub release **one-to-one**: the
installed CLI version always matches the app release version (e.g.
`deckcraft-cli` 0.20.0 comes from `storytold/deckcraft` tag `v0.20.0`).

## Install

```powershell
scoop bucket add artcraft https://github.com/01Joseph-Hwang10/scoop-artcraft
scoop install artcraft/deckcraft-cli
```

## Upgrade

```powershell
scoop update
scoop update *
```

Or upgrade a single CLI:

```powershell
scoop update artcraft/deckcraft-cli
```

Because every manifest is generated in lockstep with the upstream release (the
version comes from the release asset filename), `scoop update *` always lands
the CLI on the exact version of the latest app release — never a stale or
mismatched build.

## Available CLIs

<!-- generated:available-clis:start -->
| Manifest | App | Latest |
|---|---|---|
| `figcraft-cli` | [FigCraft](https://github.com/storytold/figcraft) — interface design & prototyping | 0.21.0 |
| `deckcraft-cli` | [DeckCraft](https://github.com/storytold/deckcraft) — presentations & slideshows | 0.20.0 |
| `photocraft-cli` | [PhotoCraft](https://github.com/storytold/photocraft) — photo editor | 0.24.6 |
| `pdfcraft-cli` | [PdfCraft](https://github.com/storytold/pdfcraft) — PDF reader & editor | 0.23.2 |
| `filmcraft-cli` | [FilmCraft](https://github.com/storytold/filmcraft) — nonlinear video editor | 0.21.1 |
| `vectorcraft-cli` | [VectorCraft](https://github.com/storytold/vectorcraft) — vector art tool | 0.27.0 |
| `lightcraft-cli` | [LightCraft](https://github.com/storytold/lightcraft) — non-destructive photo editor | 0.23.0 |
| `designcraft-cli` | [DesignCraft](https://github.com/storytold/designcraft) — page & layout design | 0.23.0 |
| `effectcraft-cli` | [EffectCraft](https://github.com/storytold/effectcraft) — motion graphics & compositing | 0.27.0 |
| `gridcraft-cli` | [GridCraft](https://github.com/storytold/gridcraft) — spreadsheet | 0.20.0 |
| `cadcraft-cli` | [CadCraft](https://github.com/storytold/cadcraft) — CAD & drafting | 0.22.1 |
| `soundcraft-cli` | [SoundCraft](https://github.com/storytold/soundcraft) — audio workstation | 0.21.0 |
| `wordcraft-cli` | [WordCraft](https://github.com/storytold/wordcraft) — word processor | 0.21.0 |
| `anicraft-cli` | [AniCraft](https://github.com/storytold/anicraft) — 2D vector animation | 0.3.0 |
| `texturecraft-cli` | [TextureCraft](https://github.com/storytold/texturecraft) — PBR texture painting | 0.7.4 |
| `materialcraft-cli` | [MaterialCraft](https://github.com/storytold/materialcraft) — PBR material design | 0.5.0 |
| `craft-anything-cli` | [Craft Anything](https://github.com/storytold/craft-anything) — understand & rebuild software | 0.7.0 |
<!-- generated:available-clis:end -->

## Notes

- **CLI only.** Manifests expose `<app>-cli.exe` on PATH. The release zips also
  contain the GUI binary; it stays inside the app directory and no shortcut is
  created (out of scope, see `specs/constitution.md` §6).
- **Portable-mode markers are removed at install time.** Some upstream zips
  carry a portable-mode marker (`portable`, `portable.txt`, `<app>-portable`).
  Left in place it would store settings inside the app directory — which
  `scoop update` replaces, losing them. The manifest's `post_install` removes
  the marker, so settings follow the upstream default location in the user
  profile (upstream ADR 0094).
- **Checksums** come from the release's `SHA256SUMS.txt`; manifests declare
  x86_64 (`64bit`) and ARM64 (`arm64`) assets.

## License

This repository's own content is dual-licensed MIT OR Apache-2.0 — see
`LICENSE-MIT`, `LICENSE-APACHE`, and `NOTICE.md`. The CLIs installed by the
manifests keep their own licenses, shipped inside the upstream release assets.
