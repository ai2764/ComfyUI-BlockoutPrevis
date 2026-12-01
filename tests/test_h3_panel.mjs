// CPU-only regression evidence: no browser, network, models, or GPU.
// Run from the repository root: node tests/test_h3_panel.mjs
import fs from 'node:fs';
const elements = new Map();
globalThis.document = {getElementById(id) {
  if (!elements.has(id)) elements.set(id, {
    value: '', classList: {toggle() {}, add() {}},
    replaceChildren() {}, append() {}, addEventListener() {},
  });
  return elements.get(id);
}, createElement() { return {}; }};
globalThis.window = {opener: null, addEventListener() {}};
globalThis.parent = window;
globalThis.location = {search: '', origin: 'http://fixture'};
let resolveResponse, calls = 0;
globalThis.fetch = () => {
  calls++;
  return new Promise(resolve => { resolveResponse = resolve; });
};
let project = {
  id: 'p', features: {inline_h3: true}, prompt_state: {current: false},
  h3_jobs: [{id: 'job', status: 'queued', outputs: []}],
};
const source = fs.readFileSync('web/h3-panel.js').toString('base64');
const {createH3Panel} = await import('data:text/javascript;base64,' + source);
let panel;
panel = createH3Panel({
  getProject: () => project, busy: () => false, action: async () => {},
  readiness: () => panel.render(true), status() {},
});
panel.render(true);
// action() replaces the project object while its status request is in flight.
project = JSON.parse(JSON.stringify(project));
resolveResponse({ok: true, json: async () => ({
  id: 'job', status: 'completed', outputs: [{filename: 'movie.mp4', type: 'output'}],
})});
await new Promise(resolve => setTimeout(resolve, 20));
console.log(JSON.stringify({
  currentJob: project.h3_jobs[0], display: elements.get('generationState').textContent,
  fetchCalls: calls,
}));
if (project.h3_jobs[0].status !== 'completed') {
  console.error('FAIL: completion was written into a discarded project object');
  process.exitCode = 1;
}
