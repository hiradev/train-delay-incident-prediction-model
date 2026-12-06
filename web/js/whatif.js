/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// "What would change the score?": four small charts, each varying one input of the stop.
import { $, hh, num, pct } from "./util.js";
import { S } from "./state.js";
import { frame, hideTip, roundTop, row, showTip } from "./svg.js";

// ------------------------------------------------------------------ what-if small multiples
export function renderWhatIf(w, onSelect) {
  const t = w.threshold;
  curve($("#wi-load"), w.load, { cur: w.current.load, t, fmt: (v) => num(v), unit: "passengers", fx: (d) => d.x });
  curve($("#wi-dwell"), w.dwell, { cur: w.current.dwell, t, fmt: (v) => `${v} min`, unit: "", fx: (d) => d.x, missing: w.current.dwell == null });
  curve($("#wi-hour"), w.hour, { cur: w.current.hour, t, fmt: hh, unit: "", fx: (d) => d.x, ticks: [0, 6, 12, 18, 23] });
  stationBars($("#wi-station"), w.station, { cur: w.current.station, t, onSelect });
}

function curve(el, data, o) {
  const { svg, g, w, h } = frame(el, 206, { top: 12, right: 12, bottom: 26, left: 34 });
  svg.attr("aria-label", `Score as this input changes. Current value ${o.missing ? "not recorded" : o.fmt(o.cur)}.`);
  const x = d3.scaleLinear().domain(d3.extent(data, o.fx)).range([0, w]);
  const y = d3.scaleLinear().domain([0, 1]).range([h, 0]);
  g.append("g").attr("class", "grid").call(d3.axisLeft(y).tickValues([0.25, 0.5, 0.75, 1]).tickSize(-w).tickFormat("")).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${h})`)
    .call(d3.axisBottom(x).tickValues(o.ticks || x.ticks(4)).tickFormat((v) => (o.ticks ? hh(v).slice(0, 2) : o.fmt(v))).tickSizeOuter(0));
  g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickValues([0, 0.5, 1]).tickFormat((v) => `${v * 100}%`).tickSize(0)).call((a) => a.select(".domain").remove());
  g.append("line").attr("x1", 0).attr("x2", w).attr("y1", y(o.t)).attr("y2", y(o.t)).attr("stroke", "#000").attr("stroke-dasharray", "4 4").attr("stroke-width", 1);
  g.append("text").attr("class", "label halo").attr("x", 4).attr("y", y(o.t) - 5).text("alert");
  const line = d3.line().x((d) => x(o.fx(d))).y((d) => y(d.p)).curve(d3.curveMonotoneX);
  const area = d3.area().x((d) => x(o.fx(d))).y0(h).y1((d) => y(d.p)).curve(d3.curveMonotoneX);
  g.append("path").datum(data).attr("d", area).attr("fill", "#000").attr("opacity", 0.06);
  g.append("path").datum(data).attr("d", line).attr("fill", "none").attr("stroke", "#000").attr("stroke-width", 2);
  if (!o.missing && o.cur != null) {
    const near = data.reduce((a, b) => (Math.abs(o.fx(b) - o.cur) < Math.abs(o.fx(a) - o.cur) ? b : a));
    const cx = x(Math.max(x.domain()[0], Math.min(x.domain()[1], o.cur)));
    g.append("line").attr("x1", cx).attr("x2", cx).attr("y1", y(near.p)).attr("y2", h).attr("stroke", "#000").attr("stroke-width", 1);
    g.append("circle").attr("cx", cx).attr("cy", y(near.p)).attr("r", 6).attr("fill", "#000").attr("stroke", "#fff").attr("stroke-width", 2);
  } else {
    g.append("text").attr("class", "label").attr("x", 4).attr("y", 12).text("Not recorded: the model fills in the median");
  }
  // crosshair hover
  const cross = g.append("g").style("display", "none");
  cross.append("line").attr("y1", 0).attr("y2", h).attr("stroke", "#000").attr("stroke-width", 1).attr("stroke-dasharray", "2 3");
  cross.append("circle").attr("r", 4).attr("fill", "#fff").attr("stroke", "#000").attr("stroke-width", 2);
  g.append("rect").attr("class", "hit").attr("width", w).attr("height", h)
    .on("pointermove", (e) => {
      const xv = x.invert(d3.pointer(e)[0]);
      const d = data.reduce((a, b) => (Math.abs(o.fx(b) - xv) < Math.abs(o.fx(a) - xv) ? b : a));
      cross.style("display", null).attr("transform", `translate(${x(o.fx(d))},0)`);
      cross.select("circle").attr("cy", y(d.p));
      showTip(e, `<strong>${o.fmt(o.fx(d))}${o.unit ? ` ${o.unit}` : ""}</strong>${row("Chance of incident", pct(d.p, 1))}`);
    })
    .on("pointerleave", () => { cross.style("display", "none"); hideTip(); });
}

function stationBars(el, data, o) {
  const { svg, g, w, h } = frame(el, 206, { top: 12, right: 12, bottom: 42, left: 34 });
  svg.attr("aria-label", "Score for the same stop at each station.");
  const x = d3.scaleBand().domain(data.map((d) => d.x)).range([0, w]).padding(0.25);
  const y = d3.scaleLinear().domain([0, 1]).range([h, 0]);
  g.append("g").attr("class", "grid").call(d3.axisLeft(y).tickValues([0.25, 0.5, 0.75, 1]).tickSize(-w).tickFormat("")).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickValues([0, 0.5, 1]).tickFormat((v) => `${v * 100}%`).tickSize(0)).call((a) => a.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${h})`).call(d3.axisBottom(x).tickSize(0).tickPadding(4))
    .call((a) => a.selectAll("text").attr("font-size", 9.5).attr("text-anchor", "end").attr("dx", "-0.4em").attr("dy", "0.35em")
      .attr("transform", "rotate(-90)").attr("font-weight", (c) => (c === o.cur ? 600 : 400)).attr("fill", (c) => (c === o.cur ? "#000" : null)));
  const bw = x.bandwidth();
  g.selectAll(".b").data(data).join("path").attr("class", "b")
    .attr("d", (d) => roundTop(x(d.x), y(d.p), bw, h - y(d.p), Math.min(4, bw / 2)))
    .attr("fill", (d) => (d.x === o.cur ? "#000" : "#b5b5b5"));
  g.append("line").attr("x1", 0).attr("x2", w).attr("y1", y(o.t)).attr("y2", y(o.t)).attr("stroke", "#000").attr("stroke-dasharray", "4 4");
  g.selectAll(".hit").data(data).join("rect").attr("class", "hit").attr("x", (d) => x(d.x) - x.step() * x.padding() / 2).attr("width", x.step()).attr("height", h)
    .on("pointermove", (e, d) => showTip(e, `<strong>${S.stationById[d.x].name}</strong>${row("Chance of incident", pct(d.p, 1))}${d.x === o.cur ? '<div class="row"><span>The stop as entered</span></div>' : ""}`))
    .on("pointerleave", hideTip)
    .on("click", (e, d) => o.onSelect(d.x, false));
}
