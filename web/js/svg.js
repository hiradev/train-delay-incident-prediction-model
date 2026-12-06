/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// Drawing helpers shared by the charts: tooltip, hatch pattern, chart frame, rounded bars, data tables.
import { $ } from "./util.js";

// ------------------------------------------------------------------ tooltip
const tip = $("#tip");
export function showTip(evt, html) {
  tip.innerHTML = html; tip.hidden = false;
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = evt.clientX + pad, y = evt.clientY + pad;
  if (x + w > window.innerWidth - 8) x = evt.clientX - w - pad;
  if (y + h > window.innerHeight - 8) y = evt.clientY - h - pad;
  tip.style.left = `${x}px`; tip.style.top = `${y}px`;
}
export const hideTip = () => { tip.hidden = true; };
export const row = (k, v) => `<div class="row"><span>${k}</span><span>${v}</span></div>`;

// Shared SVG defs: one diagonal hatch, used wherever "in between" needs a fill without a hue
export function hatch(svg, id, color = "#000", bg = "none") {
  const p = svg.append("defs").append("pattern").attr("id", id).attr("patternUnits", "userSpaceOnUse")
    .attr("width", 6).attr("height", 6).attr("patternTransform", "rotate(45)");
  if (bg !== "none") p.append("rect").attr("width", 6).attr("height", 6).attr("fill", bg);
  p.append("line").attr("x1", 0).attr("y1", 0).attr("x2", 0).attr("y2", 6).attr("stroke", color).attr("stroke-width", 2);
  return `url(#${id})`;
}

export function frame(el, height, margin) {
  const width = Math.max(260, el.clientWidth);
  d3.select(el).selectAll("*").remove();
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`).attr("role", "img");
  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);
  return { svg, g, w: width - margin.left - margin.right, h: height - margin.top - margin.bottom };
}

// Bar with 4px rounded data end, square at the baseline
export function roundTop(x, y, w, h, r) {
  if (h <= 0) return "";
  r = Math.min(r, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}
export function roundRight(x, y, w, h, r) {
  if (w <= 0) return "";
  r = Math.min(r, w);
  return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
}

export function table(key, head, rows) {
  $(`[data-table=${key}]`).innerHTML = `<table><thead><tr>${head.map((x) => `<th>${x}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
