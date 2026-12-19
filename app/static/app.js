// Desk Agent front end. Plain JavaScript, no build step.
// Everything goes through the API in app/main.py.

const $ = (sel) => document.querySelector(sel);
const RISK = {
  low:    { icon: "●", text: "Low risk" },
  medium: { icon: "◆", text: "Medium risk" },
  high:   { icon: "▲", text: "High risk" },
};
const STATE_TEXT = { pending: "", done: "✓ Done", skipped: "Skipped", failed: "✗ Failed", undone: "↶ Undone", stopped: "Stopped" };
const PLANNER_TEXT = { rules: "Offline rules (no AI)", groq: "AI: Groq (online)", ollama: "AI: local model" };

let state = null;
let editing = null;   // id of the step being edited
let busy = false;

// ---------- API ----------
async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

function say(text) { $("#status").textContent = text; }

async function act(fn, doneText) {
  if (busy) return;
  busy = true;
  document.body.setAttribute("aria-busy", "true");
  try {
    const data = await fn();
    if (data && "plan" in data) { state = data; if (editing && !data.plan?.steps.some((s) => s.id === editing && s.status === "pending")) editing = null; }
    else state = await api("GET", "/api/state");
    if (doneText) say(typeof doneText === "function" ? doneText(data) : doneText);
    await render();
    return true;
  } catch (err) {
    say("⚠ " + err.message);
    return false;
  } finally {
    busy = false;
    document.body.removeAttribute("aria-busy");
  }
}

// ---------- rendering ----------
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) node.append(c);
  return node;
}

function detail(step) {
  const s = step.source, t = step.target;
  switch (step.action) {
    case "create_folder": return `create folder  ${t}`;
    case "delete": return `delete  ${s}  →  agent trash`;
    case "copy_to_sheet": return `copy  ${s}  →  ${t}`;
    default: return `${step.action}  ${s}  →  ${t}`;
  }
}

function renderStep(step, isCurrent) {
  const risk = RISK[step.risk];
  const li = el("li", {
    class: `step ${step.status}${isCurrent ? " current" : ""}`,
    "aria-current": isCurrent ? "step" : false,
    id: `step-${step.id}`,
  },
    el("span", { class: "step-num" }, String(step.id).padStart(2, "0")),
    el("span", { class: "step-text" }, step.explanation || detail(step)),
    el("span", { class: `risk risk-${step.risk}` }, `${risk.icon} ${risk.text}`),
    el("span", { class: "step-detail" }, detail(step)),
    step.risk_reason ? el("span", { class: "step-reason" }, "Why: " + step.risk_reason) : null,
    step.error ? el("span", { class: "step-error", role: "alert" }, "Problem: " + step.error) : null,
  );
  if (step.status !== "pending") {
    li.append(el("span", { class: "step-reason" }, STATE_TEXT[step.status]));
    return li;
  }
  if (editing === step.id) { li.append(editForm(step)); return li; }

  const buttons = el("div", { class: "step-buttons" });
  if (isCurrent) {
    const approve = el("button", {
      class: "btn btn-approve", type: "button", "data-approve": step.id,
      onclick: () => act(() => api("POST", `/api/steps/${step.id}/approve`), (d) => afterApprove(step.id)),
    }, step.risk === "high" ? "Approve (risky)" : "Approve");
    if (step.risk === "high") {
      // Over-trust protection: a risky step needs a clear, separate confirmation.
      approve.disabled = true;
      const id = `confirm-${step.id}`;
      const box = el("input", { type: "checkbox", id, onchange: (e) => { approve.disabled = !e.target.checked; } });
      buttons.append(el("label", { for: id, class: "small" }, box, " I understand this is risky"));
    }
    buttons.append(approve);
  }
  buttons.append(
    el("button", { class: "btn", type: "button", onclick: () => { editing = step.id; render(); } }, "Edit"),
    el("button", { class: "btn", type: "button",
      onclick: () => act(() => api("POST", `/api/steps/${step.id}/skip`), `Skipped step ${step.id}.`) }, "Skip"),
  );
  li.append(buttons);
  return li;
}

function editForm(step) {
  const fields = [];
  if (step.action !== "create_folder") fields.push(["source", "From"]);
  if (step.action !== "delete") fields.push(["target", "To"]);
  const inputs = {};
  const form = el("form", { class: "step-edit", onsubmit: (e) => {
    e.preventDefault();
    const change = {};
    for (const [k] of fields) change[k] = inputs[k].value.trim();
    act(() => api("PUT", `/api/steps/${step.id}`, change), `Step ${step.id} changed and checked again.`)
      .then((ok) => { if (ok) { editing = null; render(); } });
  }});
  for (const [key, label] of fields) {
    const id = `edit-${step.id}-${key}`;
    inputs[key] = el("input", { id, value: step[key] || "" });
    form.append(el("label", { for: id, class: "small" }, label), inputs[key]);
  }
  form.append(el("div", { class: "step-buttons" },
    el("button", { class: "btn btn-primary", type: "submit" }, "Save change"),
    el("button", { class: "btn", type: "button", onclick: () => { editing = null; render(); } }, "Cancel"),
  ));
  setTimeout(() => inputs[fields[0][0]].focus(), 0);
  return form;
}

function afterApprove(id) {
  const step = state.plan.steps.find((s) => s.id === id);
  if (!step) return "";
  if (step.status === "failed") return `Step ${id} failed: ${step.error}`;
  const next = state.current_step;
  return next ? `Done: ${step.explanation} Next is step ${next}.` : `Done: ${step.explanation} The plan is finished.`;
}

async function render() {
  const plan = state?.plan;
  $("#planner-badge").textContent = PLANNER_TEXT[state?.planner] || state?.planner || "";

  // plan header: unsure + warnings
  const meta = $("#plan-meta");
  meta.replaceChildren();
  if (plan?.unsure) meta.append(el("div", { class: "notice notice-unsure", role: "note" }, "🤔 ", plan.unsure));
  if (plan?.warnings?.length) {
    meta.append(el("div", { class: "notice notice-warn" }, "Safety check removed some steps:",
      el("ul", {}, plan.warnings.map((w) => el("li", {}, w)))));
  }
  if (plan) {
    const done = plan.steps.filter((s) => s.status === "done").length;
    meta.append(el("p", { class: "muted small" },
      `“${plan.task}”: ${plan.steps.length} step(s), ${done} done. Planner: ${plan.planner}.`));
  }

  // steps
  const list = $("#steps");
  list.replaceChildren();
  if (!plan) list.append(el("li", { class: "empty" }, "No plan yet."));
  else plan.steps.forEach((s) => list.append(renderStep(s, s.id === state.current_step)));

  // mood (Phase 2 fills this)
  const mood = $("#mood");
  mood.hidden = !state?.mood?.message;
  mood.textContent = state?.mood?.message || "";

  // suggestions (Phase 2 fills this)
  const sug = $("#suggestions");
  sug.replaceChildren();
  const items = state?.suggestions || [];
  sug.hidden = !items.length;
  if (items.length) sug.append(el("span", { class: "muted small" }, "Next you might want to: "));
  items.forEach((t) => sug.append(el("button", { class: "chip", type: "button", onclick: () => { $("#task").value = t; $("#task").focus(); } }, t)));

  // undo
  $("#undo-btn").disabled = !state?.can_undo;
  $("#undo-label").textContent = state?.undo_label ? `Will undo: ${state.undo_label}` : "Nothing to undo yet.";

  // keyboard flow: keep focus on the current step's Approve button
  const approveBtn = document.querySelector("[data-approve]");
  const target = approveBtn?.disabled ? document.querySelector(".step.current input[type=checkbox]") : approveBtn;
  if (target && document.activeElement?.tagName !== "TEXTAREA" && !editing) target.focus({ preventScroll: false });

  await Promise.all([renderLog(), renderTree()]);
}

async function renderLog() {
  const { actions } = await api("GET", "/api/log?n=25");
  const ul = $("#log");
  ul.replaceChildren();
  if (!actions.length) ul.append(el("li", { class: "empty" }, "Nothing has been done yet."));
  for (const a of actions) {
    const icon = { done: "✓", failed: "✗", undone: "↶" }[a.result] || "•";
    ul.append(el("li", {}, el("time", {}, a.ts.slice(11, 16)), `${icon} ${a.step.explanation || a.step.action}`));
  }
}

async function renderTree() {
  const { root, items } = await api("GET", "/api/workspace");
  $("#ws-root").textContent = root;
  const ul = $("#tree");
  ul.replaceChildren();
  if (!items.length) ul.append(el("li", { class: "empty" }, "(empty)"));
  for (const it of items) {
    const depth = it.path.split("/").length - 1;
    const name = it.path.split("/").pop();
    ul.append(el("li", { class: it.type === "dir" ? "dir" : "", style: `padding-left:${depth * 1}rem`, title: it.path },
      (it.type === "dir" ? "▸ " : "  ") + name));
  }
}

// ---------- wiring ----------
$("#task-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const task = $("#task").value.trim();
  if (!task) return;
  editing = null;
  say("Planning…");
  act(() => api("POST", "/api/plan", { task }), (d) => {
    const p = d.plan;
    if (!p.steps.length) return "I couldn't make a plan. See the note below.";
    return `Plan ready with ${p.steps.length} step(s). Check step 1, then approve, edit or skip it.`;
  });
});
$("#task").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#task-form").requestSubmit(); }
});
document.querySelectorAll(".examples .chip").forEach((c) =>
  c.addEventListener("click", () => { $("#task").value = c.textContent; $("#task").focus(); }));

$("#stop-btn").addEventListener("click", () =>
  act(() => api("POST", "/api/stop"), "Stopped. Nothing else will run. Finished steps can still be undone."));
$("#undo-btn").addEventListener("click", () =>
  act(() => api("POST", "/api/undo"), (d) => `Undone: ${d.undone}`));
$("#reset-btn").addEventListener("click", () => {
  if (confirm("Wipe the safe folder and refill it with demo files?"))
    act(() => api("POST", "/api/demo/reset"), "Demo files restored.");
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); $("#stop-btn").click(); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && document.activeElement?.tagName !== "TEXTAREA"
      && document.activeElement?.tagName !== "INPUT") {
    e.preventDefault();
    if (!$("#undo-btn").disabled) $("#undo-btn").click();
  }
});

(async () => {
  try { state = await api("GET", "/api/state"); await render(); }
  catch (err) { say("⚠ Can't reach the app server. Is run.py running?"); }
})();
