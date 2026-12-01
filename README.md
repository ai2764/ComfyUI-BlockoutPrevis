# ComfyUI Blockout Previs

Local-LLM asset authoring, 3D blocking and camera previs for ComfyUI. Inspect proxy models, select asset versions, generate camera takes and pass an approved guide to an existing H3 workflow.

This is an experimental ComfyUI custom node package. The workbench UI currently uses Chinese and English labels.

[Download v0.2.0 source and demo cases](https://github.com/ai2764/ComfyUI-BlockoutPrevis/releases/tag/v0.2.0). Source code is licensed under [MIT](LICENSE).

## Requirements

- Python 3.10+ and a ComfyUI installation supporting native VIDEO nodes.
- Node.js, npm and local Chrome for the bundled renderer; FFmpeg on PATH for MP4 output.
- An OpenAI-compatible endpoint with text and vision models for asset analysis and planning.
- H3 model loaders, encoders, sampler and video saver only if you want final H3 generation. Model weights are not included.

## Install

1. Extract the source ZIP into `ComfyUI/custom_nodes/ComfyUI-BlockoutPrevis`, or clone it there:

   ```sh
   git clone https://github.com/ai2764/ComfyUI-BlockoutPrevis.git ComfyUI/custom_nodes/ComfyUI-BlockoutPrevis
   ```
2. In this repository's `previs` directory run:

   ```sh
   npm ci
   ```

   Chrome is the default browser. To use Edge, set `SHOT_PREVIS_CHROME_CHANNEL=msedge` in the environment that starts ComfyUI.
3. Check that `node`, your chosen browser and `ffmpeg` are available to the ComfyUI process.
4. Restart ComfyUI and import [examples/workspace.json](examples/workspace.json).

The Python runtime dependencies come from ComfyUI. Installing this package alone with pip does not install ComfyUI, browser binaries or model weights.

ComfyUI-ShotWorkspace is no longer required. LLM transport, H3 writing rules, reference verification, model unload policy and renderer assets are included here.

## Migrating older workflows

Replace `ShotWorkspaceLLMConfig` with **Blockout Previs · LLM Config** (`PDLLMConfig`), and `ShotPrevisH3` with **Blockout Previs · H3 Guide Frames** (`PDPrevisH3`). Keep the existing connections: the config retains the compatible `SW_LLM_CONFIG` socket type, and the guide adapter retains IMAGE/length output order and last-frame padding. Old nodes remain usable while ShotWorkspace is installed, but are not registered by this package. Re-save migrated workflows before removing ShotWorkspace. Projects and approved takes retain their existing storage locations.

## Quick start

1. Add **Blockout Previs · Asset & Previs Workspace**, or import the workspace example. Open the full workspace for more room.
2. Open **模型连接** and enter your endpoint and text/vision model aliases. For authentication, supply an environment variable name and set its value in the ComfyUI process environment.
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
