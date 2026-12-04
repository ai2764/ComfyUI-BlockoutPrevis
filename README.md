# ComfyUI Blockout Previs

Local-LLM asset authoring, 3D blocking and camera previs for ComfyUI. Inspect proxy models, select asset versions, generate camera takes and pass an approved guide to an existing H3 workflow.

This is an experimental ComfyUI custom node package. The workbench UI, bundled instructions and examples are in English.

[Download source and demo cases](https://github.com/ai2764/ComfyUI-BlockoutPrevis/releases/latest). Source code is licensed under [MIT](LICENSE).

## Requirements

- Python 3.10+ and a ComfyUI installation supporting native VIDEO nodes.
- Node.js, npm and local Chrome for the bundled renderer; FFmpeg on PATH for MP4 output.
- An OpenAI-compatible endpoint with text and vision models for asset analysis and planning.
- H3 model loaders, encoders, sampler and video saver only if you want final H3 generation. Model weights are not included.

## Install

1. From your **ComfyUI root directory**, clone the repository:

   ```sh
   git clone https://github.com/ai2764/ComfyUI-BlockoutPrevis.git custom_nodes/ComfyUI-BlockoutPrevis
   ```

   Alternatively, extract the ZIP's top-level `ComfyUI-BlockoutPrevis` folder into `ComfyUI/custom_nodes`. The package's `__init__.py` must be directly inside `ComfyUI/custom_nodes/ComfyUI-BlockoutPrevis`, not another nested ZIP directory. Keep only one installed copy; remove any older `ComfyUI-PrevisDirector` copy from `custom_nodes` to avoid duplicate node IDs.
2. From the ComfyUI root, install the renderer dependencies:

   ```sh
   cd custom_nodes/ComfyUI-BlockoutPrevis/previs
   npm ci
   ```

   Chrome is the default browser. To use Edge, set `SHOT_PREVIS_CHROME_CHANNEL=msedge` in the environment that starts ComfyUI.
3. Check `node --version`, `npm --version` and `ffmpeg -version` in the environment used to start ComfyUI. Install Chrome or configure Edge as above. If you changed PATH, restart the terminal or launcher as well.
4. Restart ComfyUI and import [examples/workspace.json](examples/workspace.json).

The Python runtime dependencies come from ComfyUI. Installing this package alone with pip does not install ComfyUI, browser binaries or model weights.

ComfyUI-ShotWorkspace is no longer required. LLM transport, H3 writing rules, reference verification, model unload policy and renderer assets are included here.

### Update to the English workbench

Run `git pull` inside `custom_nodes/ComfyUI-BlockoutPrevis`, or replace that package folder with the latest source ZIP. Restart ComfyUI, then hard-refresh its browser page and any open workspace tab (Ctrl+Shift+R on Windows/Linux). The English interface does not depend on your browser language or LLM prompt. Version 0.2.1 also requests new image descriptions in English. Existing user-written descriptions and saved projects are preserved; they are not translated automatically.

### Connect a local model

This node calls an **OpenAI-compatible HTTP API**. It does not load a `.safetensors` or GGUF file directly. Run the model with a compatible inference backend first. Image analysis requires a vision-capable model; text-only planning can use the same model or a separate text model served by that endpoint.

For Ollama running on the same host as the ComfyUI backend:

- Endpoint: `http://127.0.0.1:11434/v1` (not `/api` or the complete `/chat/completions` path).
- Text Model and Vision Model: use the exact installed model tags returned by `ollama list`; the vision tag must support images.
- API Key Environment Variable: leave blank for an unauthenticated local server.
- Click **Save Connection** and reopen the panel to confirm the values persisted. Other nodes' connection settings are independent.

From the same machine/container running ComfyUI, test `curl http://127.0.0.1:11434/v1/models`. A JSON model list confirms the endpoint is reachable; it does not by itself verify image support. If ComfyUI runs in Docker/WSL or on another machine, `127.0.0.1` refers to that environment; use an address reachable from there. See [Ollama's OpenAI compatibility documentation](https://docs.ollama.com/api/openai-compatibility).

Keep **Share GPU Between LLM and Video** off unless your server provides the supported same-origin unload endpoint. This option does not start Ollama or configure its network access.

### Troubleshooting

| Symptom | Check |
| --- | --- |
| Node missing or `IMPORT FAILED` | Confirm the folder layout above and inspect the ComfyUI startup traceback. Restart after installation. |
| Chinese labels after updating | Confirm only one package copy is installed, restart the correct ComfyUI backend and hard-refresh both UI tabs. Updating an LLM does not update the workbench. |
| `WinError 10061` / connection refused | Test `/v1/models` from the backend's environment. Check the server, saved host and port first; this error happens before model or image processing. |
| HTTP 404 | Check the `/v1` base URL and whether the server supports `/chat/completions`. |
| Model not found / image unsupported | Use the exact model tag and confirm that model can read an image directly in your inference app. |
| Renderer fails | Run `npm ci` in this package's `previs` directory and verify Node.js, Chrome/Edge and FFmpeg are available to ComfyUI. |

For an issue report, include the package version, exact terminal error, OS, whether ComfyUI uses Docker/WSL, and a connection-settings screenshot with secrets removed. Do not post API keys or full private LLM logs.

## Migrating older workflows

Replace `ShotWorkspaceLLMConfig` with **Blockout Previs · LLM Config** (`PDLLMConfig`), and `ShotPrevisH3` with **Blockout Previs · H3 Guide Frames** (`PDPrevisH3`). Keep the existing connections: the config retains the compatible `SW_LLM_CONFIG` socket type, and the guide adapter retains IMAGE/length output order and last-frame padding. Old nodes remain usable while ShotWorkspace is installed, but are not registered by this package. Re-save migrated workflows before removing ShotWorkspace. Projects and approved takes retain their existing storage locations.

## Quick start

1. Add **Blockout Previs · Asset & Previs Workspace**, or import the workspace example. Open the full workspace for more room.
2. Open **LLM Connection** and enter your endpoint and text/vision model aliases. For authentication, supply an environment variable name and set its value in the ComfyUI process environment.
3. Upload a person, prop or scene reference. Generate its description and proxy, inspect the 3D preview, then select the model version.
4. Select your assets, enter the complete shot description and duration, and generate a previs. Review the camera and choose a take. Manual camera editing can record and export another take without an LLM call.
5. Connect `selected_video` to **Blockout Previs · Video Preview** and queue to inspect the MP4. The workspace needs a downstream output node for queue execution.

For H3 wiring, reference ordering, version selection and camera editing, see the [user guide](docs/USER_GUIDE.md). H3 generation uses your existing downstream graph and installed models.

## Examples

| File | Purpose |
| --- | --- |
| [workspace.json](examples/workspace.json) | Recommended asset/previs workbench with optional video preview |
| [starter.json](examples/starter.json) | Classic staged layout review and guide rendering, using hand-authored data |
| [local-llm.json](examples/local-llm.json) | Classic local-LLM layout and camera planning |
| [scene-anchors.api.json](examples/scene-anchors.api.json) | Extract visual scene anchors; upload your own `courtyard.png` |
| [workspace-h3.api.json](examples/workspace-h3.api.json) | H3 prompt/reference bridge for an existing H3 graph |

Files ending in `.api.json` use ComfyUI's API prompt format. Set endpoint/model names and upload your own images before running. Reference images and generated films are not bundled.

## Limits and data

Proxies are simple primitives, not reconstructed meshes. Image-based dimensions are estimates. Geometry checks do not guarantee visibility, physical correctness or that H3 follows a guide. Complex plans can fail after bounded repair. There is one active shot per workspace.

Projects are stored in the ComfyUI user directory under `previs_director`; rendered media is stored under the ComfyUI output directory. LLM calls send reference images and/or descriptions to your configured endpoint. The local LLM call ledger and response snapshots are stored under `previs_director` in the ComfyUI user directory. Review workflows, projects, logs and media before sharing them.

## Development

```sh
python -m unittest discover -s tests -v
node tests/test_h3_panel.mjs
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution and validation guidance and [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) for remaining release requirements.

## Demo case source package

A separate demo-cases ZIP accompanies this release: Qwen-authored motorcycle arrival and agent-operated manual-camera orbit/push. It contains references, saved projects, original guides, geometry/camera JSON and standalone workflows. See [the case guide](docs/DEMO_CASES.md). H3 reference results are video-only; the guide-following deviations are documented. No LLM/H3 rerun is needed to inspect the saved cases.

Source code is licensed under [MIT](LICENSE). Case scripts/workflows/plans use MIT; generated reference images and historical H3 media have separate provenance and rights notes. See [NOTICE.md](NOTICE.md). Models, binaries and their licenses remain separate.
