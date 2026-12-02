"use strict";
const $ = id => document.getElementById(id);
const terminal = run => !["queued", "running"].includes(run.status);
const node = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (cls) n.className = cls; return n; };
const measured = seconds => `${Number(seconds).toFixed(2)} s`;
const buildName = mode => mode === "D01" ? "Faulty build (D01)" : "Good build";
let history = [], selected = location.hash.slice(1), detail = null, lastCases = "", polling = false, startError = "";

async function request(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status}).`);
  return body;
}

function renderHistory() {
  const focused = document.activeElement?.dataset.run;
  $("history").replaceChildren(...history.map(run => {
    const button = node("button"); button.type = "button"; button.dataset.run = run.id;
    button.className = run.id === selected ? "selected" : "";
    button.setAttribute("aria-pressed", String(run.id === selected));
    button.append(node("strong", `${buildName(run.mode)} · ${run.gate}`), node("small", `${new Date(run.created_at).toLocaleString()} · ${run.status}`));
    button.addEventListener("click", () => { selected = run.id; location.hash = selected; lastCases = ""; refresh(); });
    return button;
  }));
  if (!history.length) $("history").append(node("p", "No saved runs.", "empty"));
  if (focused) [...$("history").children].find(n => n.dataset.run === focused)?.focus();
}

function renderComparison() {
  const anchor = history.find(r => r.id === selected && terminal(r));
  const same = r => !anchor || (r.suite === anchor.suite && r.source_digest === anchor.source_digest && r.policy_digest === anchor.policy_digest);
  const baseline = anchor?.mode === "baseline" ? anchor : history.find(r => r.mode === "baseline" && terminal(r) && same(r));
  const faulty = anchor?.mode === "D01" ? anchor : baseline && history.find(r => r.mode === "D01" && terminal(r) && r.suite === baseline.suite && r.source_digest === baseline.source_digest && r.policy_digest === baseline.policy_digest);
  const box = $("comparison"); box.replaceChildren();
  if (!baseline || !faulty) { box.append(node("p", "Run both the good build and the faulty build (same code and rules) to compare them here.", "empty")); return; }
  for (const run of [baseline, faulty]) {
    const item = node("article");
    item.append(node("p", `${buildName(run.mode)} · recorded run`), node("strong", run.gate), node("p", `${run.counts.passed} passed · ${run.counts.failed} failed · ${run.counts.error} errors`), node("p", `${measured(run.elapsed_seconds)} · cleanup ${run.cleanup_verified ? "verified" : "unverified"}`));
    const button = node("button", "View this run", "quiet");
    button.addEventListener("click", () => { selected = run.id; location.hash = selected; lastCases = ""; refresh(); });
    item.append(button); box.append(item);
  }
}

// Plain-English names so a viewer can read the suite without knowing the test IDs.
const SCENARIOS = {
  T01: "Real login reaches the API", T02: "Roles decide access (403)", T03: "Bad tokens are rejected (401)",
  T04: "New HQ person provisioned once", R02: "Removed at HQ, disabled at edge",
  T05: "Edge login works during an outage", T06: "Offline: admin and unknown users denied",
  T07: "Stale data stops being trusted", T08: "Revoked admin can't come back",
  T09: "Disabled at HQ, locked out at edge", "R06 subset": "Survives latency and a flapping link",
  T11: "Only fixed reference builds accepted",
};
const RANK = {failed: 4, error: 4, running: 3, skipped: 2, passed: 1};
const prettyName = check => check.nodeid.split("::").pop().replace(/^test_/, "").replaceAll("_", " ");

// Who performed a step, guessed from its recorded description (display only).
function actorOf(text) {
  // Order matters: many steps merely happen "during outage"; only cable actions are Network.
  if (/\bcut\b|reconnect|proxy|latency|interrupt|probe/i.test(text)) return ["🔌", "Network"];
  if (/\bhq\b|enterprise|revoke|disabl|provision|delete/i.test(text)) return ["🏢", "Headquarters"];
  if (/login|token|api|admin|edge|access/i.test(text)) return ["🛡️", "Edge"];
  return ["🤖", "QA harness"];
}

// Readable "key: value" lines instead of raw JSON.
function readable(value) {
  if (value === null || value === undefined) return "—";
  if (typeof value !== "object") return String(value);
  if (Array.isArray(value)) return value.map(readable).join(", ") || "none";
  return Object.entries(value).map(([key, v]) => `${key.replaceAll("_", " ")}: ${typeof v === "object" && v !== null ? JSON.stringify(v) : v}`).join("\n");
}

// ✓/✗ only where expected and observed share a field; otherwise the step is descriptive.
function stepVerdict(expected, actual) {
  if (!expected || !actual || typeof expected !== "object" || typeof actual !== "object") return null;
  const keys = Object.keys(expected).filter(key => key in actual);
  if (!keys.length) return null;
  return keys.every(key => JSON.stringify(expected[key]) === JSON.stringify(actual[key]));
}

function timelineItem(index, icon, actor, title, when, rows, verdict) {
  const item = node("li", undefined, `tl-item ${verdict === true ? "ok" : verdict === false ? "bad" : "info"}`);
  const dot = node("span", verdict === true ? "✓" : verdict === false ? "✗" : String(index), "tl-dot");
  dot.setAttribute("aria-hidden", "true");
  const head = node("div", undefined, "tl-head");
  const who = node("span", undefined, "tl-actor");
  const emoji = node("span", icon); emoji.setAttribute("aria-hidden", "true");
  who.append(emoji, ` ${actor}`);
  head.append(who, node("strong", title));
  if (when) head.append(node("time", when));
  item.append(dot, head);
  if (rows.length) {
    const grid = node("div", undefined, "tl-compare");
    for (const [label, text, cls] of rows) { const cell = node("div", undefined, cls); cell.append(node("span", label), node("pre", text)); grid.append(cell); }
    item.append(grid);
  }
  if (verdict !== null) item.append(node("span", verdict ? "Matched the expectation" : "Did not match the expectation", "sr-only"));
  return item;
}

function timeline(check) {
  const list = node("ol", undefined, "timeline");
  const steps = check.steps || [];
  steps.forEach((step, i) => {
    const [icon, actor] = actorOf(step.action);
    const verdict = stepVerdict(step.expected, step.actual);
    list.append(timelineItem(i + 1, icon, actor, step.action, new Date(step.at).toLocaleTimeString(),
      [["Expected", readable(step.expected), "exp"], ["Observed", readable(step.actual), verdict === false ? "obs bad" : "obs"]], verdict));
  });
  if (!steps.length) {  // fast unit checks record no steps: show the pytest phases instead
    Object.entries(check.phases).forEach(([phase, report], i) => list.append(timelineItem(i + 1, "🤖", "QA harness",
      `${phase[0].toUpperCase()}${phase.slice(1)}: ${report.outcome}`, "", [], report.outcome === "passed" ? true : ["failed", "error"].includes(report.outcome) ? false : null)));
  }
  const failure = Object.values(check.phases).map(p => p.detail || "").join("\n").split("\n").find(line => line.startsWith("E   "));
  const final = check.outcome === "passed" ? ["✅", "Outcome", "All assertions passed", true]
    : check.outcome === "running" ? ["⏳", "Outcome", "Still running", null]
    : ["❌", "Outcome", failure ? failure.replace(/^E\s+(AssertionError:\s*)?/, "") : `Test ${check.outcome}`, false];
  list.append(timelineItem("★", final[0], final[1], final[2], "", [], final[3]));
  return list;
}

function renderScenarioMap(tests) {
  const groups = new Map();
  for (const check of tests) {
    const key = check.scenario || "Unmapped";
    const group = groups.get(key) || {total: 0, passed: 0, worst: "passed", first: check.nodeid};
    group.total += 1; group.passed += check.outcome === "passed" ? 1 : 0;
    if ((RANK[check.outcome] || 0) > (RANK[group.worst] || 0)) group.worst = check.outcome;
    groups.set(key, group);
  }
  $("scenario-map").replaceChildren(...[...groups].map(([key, g]) => {
    const tile = node("button", undefined, `tile ${g.worst}`); tile.type = "button";
    tile.append(node("span", key, "tile-id"), node("strong", SCENARIOS[key] || key), node("span", `${g.passed}/${g.total} passed`, "tile-count"));
    tile.addEventListener("click", () => {
      const target = [...$("cases").children].find(n => n.dataset?.node === g.first);
      if (target) { target.open = true; target.scrollIntoView({behavior: "smooth", block: "start"}); target.querySelector("summary")?.focus(); }
    });
    return tile;
  }));
}

function renderCases() {
  if (!detail) return;
  const signature = JSON.stringify([detail.tests, $("filter").value]);
  if (signature === lastCases) return;
  lastCases = signature;
  const open = new Set([...$("cases").querySelectorAll("details[open]")].map(n => n.dataset.node));
  let checks = detail.tests;
  if ($("filter").value === "failed") checks = checks.filter(c => ["failed", "error"].includes(c.outcome));
  if ($("filter").value === "T08") checks = checks.filter(c => c.scenario === "T08");
  $("cases").replaceChildren(...checks.map(check => {
    const item = node("details", undefined, "case"); item.dataset.node = check.nodeid; item.open = open.has(check.nodeid);
    const summary = node("summary");
    summary.append(node("span", `${check.scenario || "Unmapped"} · ${prettyName(check)}`, "name"), node("span", check.outcome.toUpperCase(), `result ${check.outcome}`));
    const body = node("div", undefined, "case-body");
    body.append(node("p", `Goal: ${check.expected || "No contract mapping"}`), node("p", `Requirements ${(check.requirements || []).join(", ")} · measured ${measured(check.duration || 0)}`, "small"));
    body.append(timeline(check));
    const traces = Object.entries(check.phases).filter(([, report]) => report.detail);
    if (traces.length || check.output) {
      const technical = node("details", undefined, "technical");
      technical.append(node("summary", "Technical trace"));
      for (const [phase, report] of traces) technical.append(node("p", `${phase}: ${report.outcome}`), node("pre", report.detail));
      if (check.output) technical.append(node("p", "Captured measurements"), node("pre", check.output));
      body.append(technical);
    }
    body.append(node("p", `Test: ${check.nodeid}`, "small")); item.append(summary, body); return item;
  }));
  renderScenarioMap(detail.tests);
  if (!checks.length) $("cases").append(node("p", detail.tests.length ? "No checks match this filter." : "No checks have executed for this run.", "empty"));
}

function renderDetail(run) {
  detail = run; $("verdict").textContent = run.gate; $("verdict").dataset.gate = run.gate;
  $("source").textContent = `${buildName(run.mode)} · ${terminal(run) ? "recorded run" : "running now"}`;
  $("reason").textContent = run.reason; $("phase").textContent = `${run.status} · ${run.phase}`;
  for (const [id, key] of [["passed", "passed"], ["failed", "failed"], ["errors", "error"], ["skipped", "skipped"]]) $(id).textContent = run.counts[key];
  const completed = ["passed", "failed", "error", "skipped"].reduce((sum, key) => sum + run.counts[key], 0);
  $("completion").textContent = `${completed} of ${run.expected_count} checks done${run.elapsed_seconds === undefined ? "" : ` · ${measured(run.elapsed_seconds)}`}`;
  $("cleanup").textContent = `Cleanup ${run.cleanup_verified === null ? "pending" : run.cleanup_verified ? "verified" : "unverified"}`;
  $("metadata").replaceChildren();
  for (const [label, value] of [["Run", run.id], ["Build", `${run.mode} · ${run.revision}${run.working_tree_dirty ? " (working tree changes recorded)" : ""}`], ["Source SHA-256", run.source_digest], ["Policy", run.policy], ["Policy SHA-256", run.policy_digest], ["Suite", run.suite], ["Network", run.network_profile], ["Started (UTC)", run.started_at || "Queued"], ["Finished (UTC)", run.finished_at || "Pending"], ["Reproduce", run.reproduction]]) $("metadata").append(node("dt", label), node("dd", value));
  if (run.missing.length && terminal(run)) $("metadata").append(node("dt", "Missing/count mismatch"), node("dd", run.missing.join("; ")));
  for (const error of run.collection_errors) $("metadata").append(node("dt", "Collection error"), node("dd", error));
  if (run.error && run.runner_output) { const output = node("dd"); output.append(node("pre", run.runner_output)); $("metadata").append(node("dt", "Sanitized runner diagnostics"), output); }
  $("download").hidden = !terminal(run); $("download").href = `/api/runs/${run.id}/evidence`;
  renderCases();
}

async function refresh() {
  if (polling) return;
  polling = true;
  try {
    const response = await request("/api/runs"); history = response.runs;
    $("suite-count").textContent = `${response.expected_count} automated checks, about 2 minutes.`;
    const active = history.find(run => run.lab_locked || !terminal(run));
    $("start").disabled = Boolean(active); $("mode").disabled = Boolean(active);
    $("start").textContent = active ? "Running… (about 2 minutes)" : "Run the checks";
    if (!selected && history.length) selected = active?.id || history[0].id;
    renderHistory(); renderComparison();
    if (selected) renderDetail(await request(`/api/runs/${selected}`));
    $("notice").textContent = active ? "A run is in progress. Watch the tiles fill in below." : startError || "Needs the local lab running (docker compose up -d).";
  } catch (error) { $("notice").textContent = `Could not load run evidence: ${error.message}`; }
  finally { polling = false; }
}

$("start").addEventListener("click", async () => {
  $("start").disabled = true; $("notice").textContent = "Starting… the factory is resetting the lab.";
  try {
    const run = await request("/api/runs", {method: "POST", headers: {"Content-Type": "application/json", "X-ICAM-Console": "1"}, body: JSON.stringify({mode: $("mode").value})});
    startError = ""; selected = run.id; location.hash = selected; lastCases = ""; renderDetail(run);
  } catch (error) { startError = error.message; $("notice").textContent = startError; }  // kept until the next successful start
  await refresh();
});
$("refresh").addEventListener("click", refresh);
$("filter").addEventListener("change", renderCases);
refresh(); setInterval(refresh, 1500);
