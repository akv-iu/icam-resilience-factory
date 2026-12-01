"use strict";
const $ = id => document.getElementById(id);
const terminal = run => !["queued", "running"].includes(run.status);
const node = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (cls) n.className = cls; return n; };
const measured = seconds => `${Number(seconds).toFixed(2)} s`;
let history = [], selected = location.hash.slice(1), detail = null, lastCases = "", polling = false;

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
    button.append(node("strong", `${run.mode} · ${run.gate}`), node("small", `${new Date(run.created_at).toLocaleString()} · ${run.status}`));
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
  if (!baseline || !faulty) { box.append(node("p", "Complete baseline and D01 on the same source, policy and suite to compare saved real runs.", "empty")); return; }
  for (const run of [baseline, faulty]) {
    const item = node("article");
    item.append(node("p", `${run.mode} · recorded real run`), node("strong", run.gate), node("p", `${run.counts.passed} passed · ${run.counts.failed} failed · ${run.counts.error} errors`), node("p", `${measured(run.elapsed_seconds)} · cleanup ${run.cleanup_verified ? "verified" : "unverified"}`));
    const button = node("button", "Inspect evidence", "quiet");
    button.addEventListener("click", () => { selected = run.id; location.hash = selected; lastCases = ""; refresh(); });
    item.append(button); box.append(item);
  }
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
    summary.append(node("span", `${check.scenario || "Unmapped"} · ${check.nodeid.split("::").pop().replace(/^test_/, "").replaceAll("_", " ")}`, "name"), node("span", check.outcome.toUpperCase(), `result ${check.outcome}`));
    const body = node("div", undefined, "case-body");
    body.append(node("p", `Requirements: ${(check.requirements || []).join(", ")}`), node("p", `Expected: ${check.expected || "No contract mapping"}`), node("p", `Actual: ${check.outcome === "passed" ? "All assertions passed; setup and teardown passed." : check.outcome === "running" ? "Execution in progress." : check.outcome === "failed" ? "Assertion failed; see observed evidence below." : `Test ${check.outcome}; see phase evidence below.`}`), node("p", `Measured duration: ${measured(check.duration || 0)}`));
    for (const step of check.steps || []) {
      const block = node("div", undefined, "step");
      block.append(node("time", new Date(step.at).toLocaleTimeString()), node("p", step.action), node("pre", JSON.stringify({expected: step.expected, actual: step.actual}, null, 2)));
      body.append(block);
    }
    for (const [phase, report] of Object.entries(check.phases)) if (report.detail) body.append(node("p", `${phase}: ${report.outcome}`), node("pre", report.detail));
    if (check.output) body.append(node("p", "Captured measurements"), node("pre", check.output));
    body.append(node("p", `Test: ${check.nodeid}`, "small")); item.append(summary, body); return item;
  }));
  if (!checks.length) $("cases").append(node("p", detail.tests.length ? "No checks match this filter." : "No checks have executed for this run.", "empty"));
}

function renderDetail(run) {
  detail = run; $("verdict").textContent = run.gate; $("verdict").dataset.gate = run.gate;
  $("source").textContent = `${run.mode} · ${terminal(run) ? "Recorded real run" : "Live execution"}`;
  $("reason").textContent = run.reason; $("phase").textContent = `${run.status} · ${run.phase}`;
  for (const [id, key] of [["passed", "passed"], ["failed", "failed"], ["errors", "error"], ["skipped", "skipped"]]) $(id).textContent = run.counts[key];
  const completed = ["passed", "failed", "error", "skipped"].reduce((sum, key) => sum + run.counts[key], 0);
  $("completion").textContent = `${completed}/${run.expected_count} required checks completed${run.elapsed_seconds === undefined ? "" : ` · ${measured(run.elapsed_seconds)}`}`;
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
    $("suite-count").textContent = `${response.expected_count} mandatory checks · fixed release-v1 suite`;
    const active = history.find(run => run.lab_locked || !terminal(run));
    $("start").disabled = Boolean(active); $("mode").disabled = Boolean(active);
    $("start").textContent = active ? "Run in progress…" : "Start run";
    if (!selected && history.length) selected = active?.id || history[0].id;
    renderHistory(); renderComparison();
    if (selected) renderDetail(await request(`/api/runs/${selected}`));
    $("notice").textContent = active ? "One run owns the lab. Waiting for completion and verified cleanup." : "Start Docker Compose first. Stop manual sync watchers.";
  } catch (error) { $("notice").textContent = `Could not load run evidence: ${error.message}`; }
  finally { polling = false; }
}

$("start").addEventListener("click", async () => {
  $("start").disabled = true; $("notice").textContent = "Starting the controlled local experiment…";
  try {
    const run = await request("/api/runs", {method: "POST", headers: {"Content-Type": "application/json", "X-ICAM-Console": "1"}, body: JSON.stringify({mode: $("mode").value})});
    selected = run.id; location.hash = selected; lastCases = ""; renderDetail(run);
  } catch (error) { $("notice").textContent = error.message; }
  await refresh();
});
$("refresh").addEventListener("click", refresh);
$("filter").addEventListener("change", renderCases);
refresh(); setInterval(refresh, 1500);
