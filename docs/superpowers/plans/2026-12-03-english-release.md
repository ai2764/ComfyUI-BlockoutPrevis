# English Release Implementation Plan

**Goal:** Ship an English-only workbench, documentation and reusable examples, and identify the new YouTube installation report.

**Scope:** Translate product-owned text and default image-description instructions. Keep node IDs, sockets, JSON schemas, existing user data, geometry and saved guide media compatible. Do not start LLM or H3 generation or restart production services.

1. Read the latest video comments and distinguish installation failures from connection or language problems.
2. Work in an independent release checkout. Translate the workbench, node buttons, backend messages, writing-rule example and documentation. Change new vision descriptions to English; preserve cached source observations.
3. Add a release-text check, confirm the image-analysis language contract and run the existing Python and JavaScript checks. Verify module syntax separately.
4. Load the package in an isolated CPU ComfyUI instance. Check English asset creation controls, connection settings, shot controls and H3 status text in the actual UI.
5. Repackage the unchanged historical demo media with translated workflow widget metadata. Verify case checksums and JSON, scan source and decoded examples for Chinese text, and publish a patch release only after these checks pass.

**Review focus:** No missing controls caused by longer English labels; no JavaScript quoting errors; no silent translation of user projects; no changes to historical guides or accepted prompt prose; documented model URLs must refer to a server reachable from the ComfyUI backend.
