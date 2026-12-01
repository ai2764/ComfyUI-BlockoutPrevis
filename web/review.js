import { app } from "../../scripts/app.js";

app.registerExtension({
  name: "previs-director.review",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (!["PDReviewLayout", "PDCompile"].includes(nodeData.name)) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      created?.apply(this, args);
      const status = document.createElement("div");
      status.textContent = "Run to inspect the validation report.";
      Object.assign(status.style, {
        color: "var(--input-text, #eee)",
        whiteSpace: "pre-wrap",
        overflow: "auto",
        fontSize: "12px",
        padding: "4px",
      });
      this.addDOMWidget("Validation", "pd_validation", status, {
        serialize: false,
        getMinHeight: () => 64,
        getMaxHeight: () => 140,
      });
      this._pdStatus = status;
      if (nodeData.name === "PDReviewLayout") {
        this.addWidget("button", "Confirm Displayed Layout", null, () => {
          const input = this.widgets.find(w => w.name === "approved_hash");
          if (input && this._pdCandidate) {
            input.value = this._pdCandidate;
            status.textContent = "Displayed layout selected. Run to continue.";
            this.setDirtyCanvas(true, true);
          }
        }, { serialize: false });
      }
    };
    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      executed?.call(this, message);
      this._pdCandidate = message.candidate?.[0];
      if (this._pdStatus) this._pdStatus.textContent = message.text?.[0] ?? "";
    };
  },
});
