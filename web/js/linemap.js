/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// The East Coast line map: one circle per station, sized by stops and shaded by incident rate.
import { $, num, pct } from "./util.js";
import { S } from "./state.js";
import { hideTip, row, showTip } from "./svg.js";

export function drawLineMap(onSelect) {
  const el = $("#linemap");
  const stations = S.insights.stations;
  const main = stations.filter((s) => !s.branch), branch = stations.filter((s) => s.branch);
  const width = Math.max(860, el.clientWidth), height = 270;
  d3.select(el).selectAll("*").remove();
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`)
    .attr("aria-label", "East Coast line from London King's Cross to Edinburgh, with the Leeds branch. Each station shows its share of stops with an incident.");
  const padX = 34, y0 = 96, yB = 200;
  const x = d3.scalePoint().domain(main.map((s) => s.code)).range([padX, width - padX]);
  const step = x.step();
  const rates = stations.map((s) => s.incident_rate);
  const fill = d3.scaleLinear().domain([d3.min(rates), d3.max(rates)]).range(["#e3e3e3", "#000"]);
  const r = d3.scaleSqrt().domain([0, d3.max(stations, (s) => s.n)]).range([0, 20]);

  const don = x("DON");
  const bx = (i) => don + step * (0.55 + i * 0.95);
  const pos = {};
  main.forEach((s) => { pos[s.code] = [x(s.code), y0]; });
  branch.forEach((s, i) => { pos[s.code] = [bx(i), yB]; });

  // track: the main line, then the Leeds branch leaving Doncaster
  svg.append("line").attr("x1", x(main[0].code)).attr("x2", x(main[main.length - 1].code))
    .attr("y1", y0).attr("y2", y0).attr("stroke", "#000").attr("stroke-width", 6).attr("stroke-linecap", "round");
  const bend = 26;
  svg.append("path").attr("fill", "none").attr("stroke", "#000").attr("stroke-width", 6).attr("stroke-linecap", "round")
    .attr("d", `M${don},${y0} L${don},${yB - bend} Q${don},${yB} ${don + bend},${yB} L${pos.LDS[0]},${yB}`);
  svg.append("text").attr("class", "label").attr("x", x(main[0].code)).attr("y", y0 + 58).text("London");
  svg.append("text").attr("class", "label").attr("x", x(main[main.length - 1].code)).attr("y", y0 + 58).attr("text-anchor", "end").text("Edinburgh");

  const g = svg.selectAll(".station").data(stations).join("g")
    .attr("class", "station").attr("tabindex", 0).attr("role", "button")
    .attr("transform", (s) => `translate(${pos[s.code][0]},${pos[s.code][1]})`)
    .attr("aria-label", (s) => `${s.name}: ${pct(s.incident_rate, 1)} of ${num(s.n)} stops had an incident. Score a stop here.`);
  g.append("circle").attr("class", "ring").attr("r", (s) => r(s.n) + 8).attr("fill", "none")
    .attr("stroke", "#000").attr("stroke-width", 1.5).attr("opacity", 0);
  g.append("circle").attr("r", (s) => r(s.n) + 3).attr("fill", "#fff");
  g.append("circle").attr("class", "dot").attr("r", (s) => r(s.n)).attr("fill", (s) => fill(s.incident_rate))
    .attr("stroke", "#000").attr("stroke-width", 2);
  const above = (s) => !s.branch;
  g.append("text").attr("class", "label-strong").attr("text-anchor", "middle")
    .attr("y", (s) => (above(s) ? -r(s.n) - 14 : r(s.n) + 22)).text((s) => s.code);
  // Doncaster's rate label moves left of the junction so the branch does not cross it
  g.append("text").attr("class", "label").attr("text-anchor", (s) => (s.code === "DON" ? "end" : "middle"))
    .attr("x", (s) => (s.code === "DON" ? -8 : 0))
    .attr("y", (s) => (above(s) ? r(s.n) + 22 : r(s.n) + 38)).text((s) => pct(s.incident_rate, 1));

  g.on("pointermove", (e, s) => showTip(e, `<strong>${s.name}</strong>${row("Stops", num(s.n))}${row("Had an incident", pct(s.incident_rate, 1))}${row("Incidents flagged", pct(s.recall_deployed))}`))
    .on("pointerleave", hideTip)
    .on("click", (e, s) => onSelect(s.code, true))
    .on("keydown", (e, s) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(s.code, true); } });
  markActiveStation();
}

export function markActiveStation() {
  if (!S.record) return;
  d3.selectAll("#linemap .station").classed("active", (s) => s.code === S.record.location);
}
