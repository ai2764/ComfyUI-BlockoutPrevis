# Changelog

## 0.2.1 — 2026-12-03

- Translate the workbench, embedded workspace button, backend status/errors, documentation and example workflow labels into English.
- Request new image descriptions in English. Preserve cached source observations and existing user projects.
- Add installation, update/cache-refresh and Ollama connection troubleshooting instructions.
- Refresh demo-case UI metadata; preserve original projects, geometry, camera plans, accepted prompts, reference images and videos.
- Add release-language checks, including decoded JSON, to catch untranslated labels before packaging.

Validation: 133 Python tests ran (132 passed, one native preview test skipped). The H3 panel JavaScript test, all web module syntax checks and Git whitespace checks passed. An isolated CPU ComfyUI 0.38.0 instance loaded all 13 package nodes and served the exact release files. The actual workbench showed English settings, asset descriptions/revision controls, shot controls and H3 prompt controls, with rendered Three.js previews and no browser console errors. The in-app browser opened the unmodified service; origin protections remained enabled.

Both saved demo projects remained current and passed case checksum/link/reference checks. Twenty-one historical media/project/plan/prompt files were verified unchanged. No new LLM inference, H3 sampling or production service restart was performed for this patch. These checks do not establish compatibility with every Ollama model or provider.
