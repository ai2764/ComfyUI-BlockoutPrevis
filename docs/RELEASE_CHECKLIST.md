# Release checklist

- [x] Owner selected MIT on 2026-12-01. LICENSE, NOTICE, Python/npm metadata and case licensing scope updated; copyright holder ai2764.
- [x] Remove the ShotWorkspace runtime dependency; bundle transport, renderer, rules and standalone config/guide nodes.
- [ ] Review ownership and licenses for source, example data and external runtime dependencies. Three.js and Playwright are npm dependencies in previs/package-lock.json; they are installed locally, not committed as node_modules.
- [x] Run the Python and JavaScript checks in CONTRIBUTING.md (2026-12-01: 123 Python tests, 122 passed and one native-ComfyUI test skipped; H3 panel JavaScript check passed).
- [x] Validate a clean isolated CPU instance with only this custom node package, local npm install, Chrome and FFmpeg. Both packaged cases preview and reuse their accepted prompts; both guides re-rendered.
- [ ] If advertising H3 support, verify the full downstream workflow with the supported model/node versions.
- [ ] Review the exact Git diff and staged files. Include all required new runtime modules and web assets; exclude local data and credentials.
- [ ] Scan the full Git history before making an existing repository public. Working-tree cleanup does not remove historical data. Coordinate any necessary history rewrite separately.
- [ ] Replace machine-specific internal notes with public documentation as needed. Historical design/verification notes under docs/superpowers are development records, not installation instructions.

The public release is exported from an explicit file allowlist without the development Git history. See the repository Releases page for source and demo-case downloads.

## Cleanup verification (2026-12-01)

All 11 example JSON files parsed successfully. `git diff --check` passed. A targeted scan of tracked and non-ignored files, and a Git history content-pattern scan, found no matches for common private-key/token formats or the identified machine paths/network addresses. This is a bounded pattern scan, not a comprehensive credential or provenance audit. No fresh-install browser/render/GPU validation was performed in this cleanup.

## Standalone runtime verification (2026-12-01)

The standalone runtime regression suite passed, and the full suite ran 131 tests: 130 passed and the native-ComfyUI preview test was skipped. A real 10-second 640x360 24fps guide rendered using this repository's npm install and local Chrome/FFmpeg. No production service was restarted. Full clean ComfyUI UI/H3 sampling and a real LLM-provider run were not repeated; the local HTTP fixture covers JSON repair. Older saved graphs require the two node replacements documented in README.

## Demo package validation

The two-case package uses standalone nodes. A clean ComfyUI 0.38.0 CPU instance loaded only this custom package; both project/take/prompt snapshots were current, native guide previews completed and the exact accepted prompt sections were reused with no LLM/H3 calls. The browser workbench showed its 3D asset preview without page errors. Both 6 s and 12 s guides re-rendered at 24 fps. H3 result audio is stripped. The source unit suite ran 131 tests (130 passed, one skipped). No GPU sampling or provider call was repeated.

## MIT release v0.2.0

The owner authorized MIT source licensing and formal publication on 2026-12-01. Code and owner-authored case materials are licensed under MIT; generated image/H3 media and external components have separate notices. The generated-media notice preserves provenance limits and does not invent third-party clearance. The historical preview remains superseded by the formal MIT release.
