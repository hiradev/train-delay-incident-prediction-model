/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// "How the model behaves": headline facts, hourly risk, threshold curve, importance, fairness, model table.
import { $, fname, gbp, hh, num, pct } from "./util.js";
import { S } from "./state.js";
import { frame, hatch, hideTip, roundRight, roundTop, row, showTip, table } from "./svg.js";

// ------------------------------------------------------------------ hero
export function fillFacts(ins) {
  const b = ins.business;
  $("[data-fill=n_rows]").textContent = num(ins.n_rows);
  $("[data-fact=flag]").textContent = pct(b.flag_rate);
  $("[data-fact=precision]").textContent = pct(b.precision);
  $("[data-fact=recall]").textContent = `1 in ${Math.round(1 / b.recall)}`;
  $("[data-fact=saving]").textContent = gbp(b.saving_per_1000);
}

// ------------------------------------------------------------------ how it behaves

export function hourChart() {
  const data = S.insights.hourly, base = S.insights.base_rate;
  const el = $("#ch-hour");
  const { svg, g, w, h } = frame(el, 280, { top: 16, right: 12, bottom: 30, left: 40 });
  svg.attr("aria-label", "Incident rate by hour of day");
  const few = hatch(svg, "few", "#9a9a9a", "#fff");
  const x = d3.scaleBand().domain(data.map((d) => d.hour)).range([0, w]).padding(0.18);
  const y = d3.scaleLinear().domain([0, Math.max(0.25, d3.max(data, (d) => d.rate))]).nice().range([h, 0]);
  g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(4).tickSize(-w).tickFormat("")).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(4).tickFormat((v) => `${Math.round(v * 100)}%`).tickSize(0)).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).tickValues([0, 4, 8, 12, 16, 20]).tickFormat(hh).tickSizeOuter(0));
  g.selectAll(".b").data(data).join("path").attr("class", "b")
    .attr("d", (d) => roundTop(x(d.hour), y(d.rate), x.bandwidth(), h - y(d.rate), 4))
    .attr("fill", (d) => (d.n < 500 ? few : d.rate >= base ? "#000" : "#b5b5b5"))
    .attr("stroke", (d) => (d.n < 500 ? "#000" : "none")).attr("stroke-width", 1);
  g.append("line").attr("x1", 0).attr("x2", w).attr("y1", y(base)).attr("y2", y(base)).attr("stroke", "#000").attr("stroke-dasharray", "4 4");
  g.append("text").attr("class", "label halo").attr("x", w).attr("y", y(base) - 6).attr("text-anchor", "end").text(`Network average ${pct(base, 1)}`);
  g.selectAll(".hit").data(data).join("rect").attr("class", "hit").attr("x", (d) => x(d.hour) - 1).attr("width", x.step()).attr("height", h)
    .on("pointermove", (e, d) => showTip(e, `<strong>${hh(d.hour)} to ${hh((d.hour + 1) % 24)}</strong>${row("Had an incident", pct(d.rate, 1))}${row("Stops", num(d.n))}`))
    .on("pointerleave", hideTip);
  table("hour", ["Hour", "Stops", "Incident rate"], data.map((d) => [hh(d.hour), num(d.n), pct(d.rate, 1)]));
}

export function thresholdChart() {
  const data = S.insights.threshold_curve, t = S.insights.threshold;
  const el = $("#ch-threshold");
  const { svg, g, w, h } = frame(el, 280, { top: 26, right: 16, bottom: 30, left: 56 });
  svg.attr("aria-label", "Net saving per 1,000 stops by alert threshold");
  const x = d3.scaleLinear().domain(d3.extent(data, (d) => d.t)).range([0, w]);
  const y = d3.scaleLinear().domain(d3.extent(data, (d) => d.saving_per_1000)).nice().range([h, 0]);
  const neg = hatch(svg, "neg", "#9a9a9a");
  g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(5).tickSize(-w).tickFormat("")).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat((v) => (v === 0 ? "£0" : `${v < 0 ? "-" : ""}£${Math.abs(v / 1000)}k`)).tickSize(0)).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).ticks(6).tickFormat((v) => v.toFixed(1)).tickSizeOuter(0));
  g.append("text").attr("class", "label").attr("x", w).attr("y", h + 28).attr("text-anchor", "end").text("alert threshold");
  const area = d3.area().x((d) => x(d.t)).y0(y(0)).y1((d) => y(d.saving_per_1000));
  // hatched where alerting loses money
  g.append("path").datum(data).attr("d", area.y1((d) => y(Math.min(0, d.saving_per_1000)))).attr("fill", neg);
  g.append("line").attr("x1", 0).attr("x2", w).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", "#000");
  g.append("path").datum(data).attr("d", d3.line().x((d) => x(d.t)).y((d) => y(d.saving_per_1000))).attr("fill", "none").attr("stroke", "#000").attr("stroke-width", 2);
  const best = data.reduce((a, b) => (b.saving_per_1000 > a.saving_per_1000 ? b : a));
  g.append("line").attr("x1", x(t)).attr("x2", x(t)).attr("y1", y(best.saving_per_1000)).attr("y2", h).attr("stroke", "#000").attr("stroke-dasharray", "2 3");
  g.append("circle").attr("cx", x(t)).attr("cy", y(best.saving_per_1000)).attr("r", 6).attr("fill", "#000").attr("stroke", "#fff").attr("stroke-width", 2);
  g.append("text").attr("class", "label-strong halo").attr("x", x(t) + 10).attr("y", y(best.saving_per_1000) - 10).text(`Alert at ${t}, the peak`);
  g.append("text").attr("class", "label halo").attr("x", 8).attr("y", y(0) + 18).text("Hatched: alerts cost more than they save");
  const cross = g.append("g").style("display", "none");
  cross.append("line").attr("y1", 0).attr("y2", h).attr("stroke", "#000").attr("stroke-dasharray", "2 3");
  cross.append("circle").attr("r", 4).attr("fill", "#fff").attr("stroke", "#000").attr("stroke-width", 2);
  g.append("rect").attr("class", "hit").attr("width", w).attr("height", h)
    .on("pointermove", (e) => {
      const xv = x.invert(d3.pointer(e)[0]);
      const d = data.reduce((a, b) => (Math.abs(b.t - xv) < Math.abs(a.t - xv) ? b : a));
      cross.style("display", null).attr("transform", `translate(${x(d.t)},0)`); cross.select("circle").attr("cy", y(d.saving_per_1000));
      showTip(e, `<strong>Threshold ${d.t.toFixed(2)}</strong>${row("Saving per 1,000 stops", gbp(d.saving_per_1000))}${row("Stops flagged", pct(d.flag_rate, 1))}${row("Flags that are real", pct(d.precision, 1))}${row("Incidents caught", pct(d.recall, 1))}`);
    })
    .on("pointerleave", () => { cross.style("display", "none"); hideTip(); });
  table("threshold", ["Threshold", "Saving per 1,000", "Flagged", "Precision", "Recall"],
    data.filter((d, i) => i % 5 === 0 || d.t === t).map((d) => [d.t.toFixed(2), gbp(d.saving_per_1000), pct(d.flag_rate, 1), pct(d.precision, 1), pct(d.recall, 1)]));
}

export function importanceChart() {
  const data = S.insights.importance.slice(0, 10);
  const el = $("#ch-importance");
  const rowH = 24;
  const { svg, g, w, h } = frame(el, data.length * rowH + 40, { top: 4, right: 52, bottom: 28, left: 150 });
  svg.attr("aria-label", "Permutation importance of the top ten inputs");
  const y = d3.scaleBand().domain(data.map((d) => d.feature)).range([0, h]).padding(0.38);
  const x = d3.scaleLinear().domain([0, d3.max(data, (d) => d.value + d.std)]).nice().range([0, w]);
  g.append("g").attr("class", "grid").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).ticks(4).tickSize(-h).tickFormat("")).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).ticks(4).tickSizeOuter(0));
  g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickFormat(fname).tickSize(0).tickPadding(10))
    .call((a) => { a.select(".domain").remove(); a.selectAll("text").attr("fill", "#000").attr("font-size", 12); });
  g.selectAll(".b").data(data).join("path").attr("class", "b")
    .attr("d", (d) => roundRight(0, y(d.feature), x(d.value), y.bandwidth(), 4)).attr("fill", (d, i) => (i < 2 ? "#000" : "#7a7a7a"));
  g.selectAll(".e").data(data).join("line").attr("class", "e")
    .attr("x1", (d) => x(Math.max(0, d.value - d.std))).attr("x2", (d) => x(d.value + d.std))
    .attr("y1", (d) => y(d.feature) + y.bandwidth() / 2).attr("y2", (d) => y(d.feature) + y.bandwidth() / 2).attr("stroke", "#000").attr("stroke-width", 1);
  g.selectAll(".v").data(data.slice(0, 3)).join("text").attr("class", "label").attr("x", (d) => x(d.value + d.std) + 6)
    .attr("y", (d) => y(d.feature) + y.bandwidth() / 2 + 4).text((d) => d.value.toFixed(3));
  g.selectAll(".hit").data(data).join("rect").attr("class", "hit").attr("x", -150).attr("width", w + 150).attr("y", (d) => y(d.feature) - 4).attr("height", y.step())
    .on("pointermove", (e, d) => showTip(e, `<strong>${fname(d.feature)}</strong>${row("Drop in average precision", d.value.toFixed(4))}${row("Spread over repeats", `±${d.std.toFixed(4)}`)}`))
    .on("pointerleave", hideTip);
  table("importance", ["Input", "Drop in average precision", "Spread"], S.insights.importance.map((d) => [fname(d.feature), d.value.toFixed(4), `±${d.std.toFixed(4)}`]));
}

export function fairnessChart() {
  const data = [...S.insights.stations].sort((a, b) => b.incident_rate - a.incident_rate);
  const el = $("#ch-fairness");
  const rowH = 22;
  const { svg, g, w, h } = frame(el, data.length * rowH + 74, { top: 40, right: 16, bottom: 28, left: 150 });
  svg.attr("aria-label", "Recall by station, one threshold versus a 20 percent floor");
  const y = d3.scaleBand().domain(data.map((d) => d.code)).range([0, h]).padding(0.3);
  const x = d3.scaleLinear().domain([0, 1]).range([0, w]);
  const cy = (d) => y(d.code) + y.bandwidth() / 2;
  // legend (two series): hollow = one threshold, filled = with the floor
  const lg = svg.append("g").attr("transform", "translate(150,12)");
  lg.append("circle").attr("cx", 6).attr("cy", 0).attr("r", 5).attr("fill", "#fff").attr("stroke", "#000").attr("stroke-width", 2);
  lg.append("text").attr("class", "label").attr("x", 16).attr("y", 4).text("One threshold (deployed)");
  lg.append("circle").attr("cx", 186).attr("cy", 0).attr("r", 5).attr("fill", "#000");
  lg.append("text").attr("class", "label").attr("x", 196).attr("y", 4).text("With a 20% recall floor");
  g.append("g").attr("class", "grid").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).ticks(5).tickSize(-h).tickFormat("")).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).ticks(5).tickFormat((v) => `${v * 100}%`).tickSizeOuter(0));
  g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickFormat((c) => S.stationById[c].name).tickSize(0).tickPadding(10))
    .call((a) => { a.select(".domain").remove(); a.selectAll("text").attr("fill", "#000").attr("font-size", 12); });
  g.append("line").attr("x1", x(0.2)).attr("x2", x(0.2)).attr("y1", -6).attr("y2", h).attr("stroke", "#000").attr("stroke-dasharray", "4 4");
  g.append("text").attr("class", "label").attr("x", x(0.2) + 4).attr("y", -10).text("20% floor");
  g.selectAll(".c").data(data).join("line").attr("x1", (d) => x(d.recall_deployed)).attr("x2", (d) => x(d.recall_floor))
    .attr("y1", cy).attr("y2", cy).attr("stroke", "#000").attr("stroke-width", 2);
  g.selectAll(".dep").data(data).join("circle").attr("cx", (d) => x(d.recall_deployed)).attr("cy", cy).attr("r", 5).attr("fill", "#fff").attr("stroke", "#000").attr("stroke-width", 2);
  g.selectAll(".flo").data(data).join("circle").attr("cx", (d) => x(d.recall_floor)).attr("cy", cy).attr("r", 4.5).attr("fill", "#000").attr("stroke", "#fff").attr("stroke-width", 1.5);
  g.selectAll(".hit").data(data).join("rect").attr("class", "hit").attr("x", -150).attr("width", w + 150).attr("y", (d) => y(d.code) - 3).attr("height", y.step())
    .on("pointermove", (e, d) => showTip(e, `<strong>${d.name}</strong>${row("Had an incident", pct(d.incident_rate, 1))}${row("Flagged, one threshold", pct(d.recall_deployed))}${row("Flagged, with floor", pct(d.recall_floor))}${row("Threshold with floor", d.floor_threshold)}`))
    .on("pointerleave", hideTip);
  table("fairness", ["Station", "Incident rate", "Recall, one threshold", "Recall, with floor"], data.map((d) => [d.name, pct(d.incident_rate, 1), pct(d.recall_deployed), pct(d.recall_floor)]));
}

export function modelsTable() {
  const ms = S.insights.models, best = S.insights.model_version;
  const cols = [
    ["Model", (m) => (m.name === "random_forest" ? "Random Forest" : "Logistic Regression")],
    ["Average precision, cross-validated", (m) => `<span class="bar" style="width:${m.cv_ap * 160}px"></span>${m.cv_ap.toFixed(3)}`],
    ["Average precision, test", (m) => m.test_ap.toFixed(3)],
    ["ROC AUC", (m) => m.roc_auc.toFixed(3)],
    ["Precision", (m) => pct(m.precision)],
    ["Recall", (m) => pct(m.recall)],
    ["Alert threshold", (m) => m.threshold],
    ["Saving per 1,000 stops", (m) => gbp(m.saving_per_1000)],
  ];
  $("#models").innerHTML = `<thead><tr>${cols.map((c) => `<th scope="col">${c[0]}</th>`).join("")}</tr></thead><tbody>${ms
    .map((m) => `<tr class="${best.startsWith(m.name) ? "chosen" : ""}">${cols.map((c) => `<td>${c[1](m)}</td>`).join("")}</tr>`).join("")}</tbody>`;
}
