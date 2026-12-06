/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// Live monitoring panel: replay demo traffic, show operational facts and the drift chart.
import { $, $$, fname, num, pct } from "./util.js";
import { api } from "./api.js";
import { frame, hatch, hideTip, roundRight, row, showTip } from "./svg.js";

// ------------------------------------------------------------------ monitoring
const GLYPH = {
  OK: '<svg class="glyph" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="8" fill="none" stroke="#000" stroke-width="2.5"/></svg>',
  WARNING: '<svg class="glyph" viewBox="0 0 22 22" aria-hidden="true"><defs><pattern id="gw" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)"><line y2="5" stroke="#000" stroke-width="2"/></pattern></defs><rect x="3" y="3" width="16" height="16" fill="url(#gw)" stroke="#000" stroke-width="2.5"/></svg>',
  ALERT: '<svg class="glyph" viewBox="0 0 22 22" aria-hidden="true"><rect x="3" y="3" width="16" height="16" fill="#000"/></svg>',
};
const STATUS_TEXT = { OK: "No drift", WARNING: "Some drift, keep watching", ALERT: "Drift alert, investigate" };

export async function refreshMonitoring() {
  const sum = await api("/monitoring/summary");
  const facts = $("#mon-facts"), status = $("#mon-status"), chart = $("#ch-drift");
  if (!sum.n_predictions) {
    status.innerHTML = `${GLYPH.OK}<span>Waiting for traffic</span>`;
    facts.innerHTML = "";
    chart.innerHTML = '<div class="empty"><strong>No predictions logged yet.</strong>Send 300 normal stops to start the log, then a storm to see the alerts.</div>';
    return;
  }
  const f = [
    ["Predictions logged", num(sum.n_predictions), ""],
    ["Scoring time per stop", `${sum.latency_ms_p50.toFixed(2)} ms`, `95th percentile ${sum.latency_ms_p95.toFixed(2)} ms`],
    ["Average score", pct(sum.mean_score, 1), `${pct(sum.reference_mean_score, 1)} in training`],
    ["Stops flagged", pct(sum.flag_rate, 1), `${pct(sum.reference_flag_rate, 1)} in training`],
  ];
  facts.innerHTML = f.map(([k, v, s]) => `<div><dt>${k}</dt><dd>${v}${s ? `<small>${s}</small>` : ""}</dd></div>`).join("");
  if (sum.n_predictions < 50) {
    status.innerHTML = `${GLYPH.OK}<span>Needs 50 predictions to measure drift</span>`;
    chart.innerHTML = '<div class="empty"><strong>Not enough traffic yet.</strong>Drift is measured over at least 50 predictions.</div>';
    return;
  }
  const drift = await api("/monitoring/drift?last_n=300");
  status.innerHTML = `${GLYPH[drift.overall_status]}<span>${STATUS_TEXT[drift.overall_status]}</span>`;
  driftChart(drift.features);
}

function driftChart(rows) {
  // problems first (a missing-value alert can have a tiny PSI), then by size of shift
  const rank = { ALERT: 0, WARNING: 1, OK: 2 };
  const data = [...rows].sort((a, b) => rank[a.status] - rank[b.status] || b.psi - a.psi).slice(0, 12);
  const el = $("#ch-drift");
  const rowH = 26;
  const { svg, g, w, h } = frame(el, data.length * rowH + 44, { top: 8, right: 96, bottom: 30, left: 160 });
  svg.attr("aria-label", "Population stability index by input");
  const cap = 0.5;
  const y = d3.scaleBand().domain(data.map((d) => d.feature)).range([0, h]).padding(0.32);
  const x = d3.scaleLinear().domain([0, cap]).range([0, w]).clamp(true);
  const warn = hatch(svg, "warn", "#000", "#fff");
  g.append("g").attr("class", "grid").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).tickValues([0, 0.1, 0.25, 0.5]).tickSize(-h).tickFormat("")).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).tickValues([0, 0.1, 0.25, 0.5]).tickFormat((v) => (v === cap ? "0.5+" : v)).tickSizeOuter(0));
  g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickFormat(fname).tickSize(0).tickPadding(10))
    .call((a) => { a.select(".domain").remove(); a.selectAll("text").attr("fill", "#000").attr("font-size", 12); });
  const fill = (s) => (s === "ALERT" ? "#000" : s === "WARNING" ? warn : "#c4c4c4");
  g.selectAll(".b").data(data).join("path").attr("class", "b")
    .attr("d", (d) => roundRight(0, y(d.feature), Math.max(2, x(d.psi)), y.bandwidth(), 4))
    .attr("fill", (d) => fill(d.status)).attr("stroke", (d) => (d.status === "WARNING" ? "#000" : "none")).attr("stroke-width", 1);
  // overflow: PSI beyond the axis gets a break mark instead of an endless bar
  g.selectAll(".brk").data(data.filter((d) => d.psi > cap)).join("path").attr("class", "brk")
    .attr("d", (d) => `M${w - 14},${y(d.feature) - 2} l6,${y.bandwidth() + 4} M${w - 8},${y(d.feature) - 2} l6,${y.bandwidth() + 4}`)
    .attr("stroke", "#fff").attr("stroke-width", 3);
  [[0.1, "warning"], [0.25, "alert"]].forEach(([v]) => g.append("line").attr("x1", x(v)).attr("x2", x(v)).attr("y1", 0).attr("y2", h).attr("stroke", "#000").attr("stroke-dasharray", "4 4"));
  const missing = (d) => d.reason && d.reason.includes("missing");
  g.selectAll(".s").data(data).join("text").attr("class", "label").attr("x", w + 10).attr("y", (d) => y(d.feature) + y.bandwidth() / 2 + 4)
    .attr("font-weight", (d) => (d.status === "OK" ? 400 : 600)).attr("fill", (d) => (d.status === "OK" ? null : "#000"))
    .text((d) => (missing(d) ? "Missing values" : d.status === "OK" ? "OK" : d.status === "ALERT" ? "Alert" : "Warning"));
  g.selectAll(".hit").data(data).join("rect").attr("class", "hit").attr("x", -160).attr("width", w + 250).attr("y", (d) => y(d.feature) - 3).attr("height", y.step())
    .on("pointermove", (e, d) => showTip(e, `<strong>${fname(d.feature)}</strong>${row("PSI", d.psi.toFixed(3))}${row("Status", d.status)}${d.current_missing_rate != null ? row("Missing now", pct(d.current_missing_rate, 1)) + row("Missing in training", pct(d.ref_missing_rate, 1)) : ""}${d.reason ? `<div>${d.reason}</div>` : ""}`))
    .on("pointerleave", hideTip);
}

export function setupMonitoring() {
  const buttons = $$("[data-traffic], #reset-log");
  const busy = (on) => buttons.forEach((b) => { b.disabled = on; });
  $$("[data-traffic]").forEach((b) => b.addEventListener("click", async () => {
    busy(true);
    const label = b.textContent; b.textContent = "Sending";
    try { await api(`/demo/traffic?scenario=${b.dataset.traffic}&n=300`, { method: "POST" }); await refreshMonitoring(); }
    catch (e) { $("#mon-status").textContent = `Could not send traffic. ${e.message}`; }
    finally { b.textContent = label; busy(false); }
  }));
  $("#reset-log").addEventListener("click", async () => {
    busy(true);
    try { await api("/demo/reset", { method: "POST" }); await refreshMonitoring(); } finally { busy(false); }
  });
}
