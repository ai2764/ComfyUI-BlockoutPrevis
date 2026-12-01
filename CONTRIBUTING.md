# Contributing

Use Python 3.10+ and run checks from the repository root:

```sh
python -m unittest discover -s tests -v
node tests/test_h3_panel.mjs
```

The unit suite uses CPU fixtures for ComfyUI and LLM integrations. Passing it does not establish browser rendering, model quality or GPU/H3 compatibility. For integration changes, describe the ComfyUI version, Node.js/browser versions and relevant model versions, then test the affected workflow in a separate ComfyUI instance.

Keep node class IDs, output order and saved workspace formats compatible with existing workflows. Add focused regressions for behavior changes. Do not commit generated media, local project data, API keys or model weights. Use portable endpoint and model placeholders in examples.

In a pull request, explain the behavior change and checks you ran. Include screenshots for UI changes, and distinguish fixture checks from actual LLM or H3 runs.
