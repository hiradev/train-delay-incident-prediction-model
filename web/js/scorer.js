/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// The stop scorer: the input form, presets, calling /what-if, and the big result panel.
import { $, $$, DAYS, MONTHS, T, hh, partOfDay, pct, reduceMotion } from "./util.js";
import { api } from "./api.js";
import { S } from "./state.js";
import { frame, hatch } from "./svg.js";
import { markActiveStation } from "./linemap.js";
import { renderWhatIf } from "./whatif.js";

export function selectStation(code, scroll) {
  S.record.location = code;
  $("#f-location").value = code;
  markActiveStation();
  scoreSoon(0);
  if (scroll) $("#score").scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth" });
}

function fillSelect(name, values, label = (v) => v) {
  const sel = $(`[name=${name}]`);
  sel.innerHTML = values.map((v) => `<option value="${v}">${label(v)}</option>`).join("");
}

export function setupForm() {
  const o = S.insights.options;
  fillSelect("location", o.location, (c) => `${S.stationById[c].name} (${c})`);
  fillSelect("day", DAYS); fillSelect("month", MONTHS);
  fillSelect("weather_main", o.weather_main); fillSelect("origin", o.origin); fillSelect("dest", o.dest);
  fillSelect("train_route_id", o.train_route_id);

  const form = $("#stop-form");
  form.addEventListener("input", (e) => {
    const t = e.target;
    if (t.id === "dwell-unknown") {
      form.elements.dwell_time.disabled = t.checked;
      S.record.dwell_time = t.checked ? null : Number(form.elements.dwell_time.value || 3);
    } else if (t.name) {
      const v = t.type === "number" || t.type === "range" ? (t.value === "" ? null : Number(t.value)) : t.value;
      if (t.name === "temp" && v != null && S.record.temp != null) {
        const d = v - S.record.temp; // keep the related temperature columns consistent
        S.record.feels_like = +(S.record.feels_like + d).toFixed(2);
        S.record.temp_min = +(S.record.temp_min + d).toFixed(2);
        S.record.temp_max = +(S.record.temp_max + d).toFixed(2);
      }
      S.record[t.name] = v;
      if (t.name === "location_hour") { S.record.location_part_of_day = partOfDay(v); $("#hour-out").textContent = hh(v); }
      if (t.name === "location") markActiveStation();
    }
    $$(".chip").forEach((c) => c.setAttribute("aria-pressed", "false"));
    scoreSoon();
  });
  form.addEventListener("submit", (e) => e.preventDefault());

  $$(".chip").forEach((c) => c.addEventListener("click", () => loadPreset(c.dataset.preset)));
}

export function loadPreset(key) {
  S.record = { ...S.insights.examples[key] };
  writeForm();
  $$(".chip").forEach((c) => c.setAttribute("aria-pressed", String(c.dataset.preset === key)));
  markActiveStation();
  scoreSoon(0);
}

function writeForm() {
  const f = $("#stop-form").elements, r = S.record;
  for (const el of f) {
    if (!el.name || !(el.name in r)) continue;
    el.value = r[el.name] == null ? "" : r[el.name];
  }
  const unknown = r.dwell_time == null;
  $("#dwell-unknown").checked = unknown;
  f.dwell_time.disabled = unknown;
  $("#hour-out").textContent = hh(r.location_hour);
}


// ------------------------------------------------------------------ scoring
let timer;
function scoreSoon(delay = 220) { clearTimeout(timer); timer = setTimeout(score, delay); }

async function score() {
  const err = $("#form-error");
  const result = $(".result");
  if (S.ctrl) S.ctrl.abort();
  S.ctrl = new AbortController();
  result.classList.add("busy");
  try {
    const w = await api("/what-if", { method: "POST", body: JSON.stringify({ record: S.record }), signal: S.ctrl.signal });
    err.hidden = true;
    S.lastWhatIf = w; S.threshold = w.threshold;
    renderResult(w);
    renderWhatIf(w, selectStation);
  } catch (e) {
    if (e.name === "AbortError") return;
    err.hidden = false;
    err.textContent = e.status === 422 ? `Check the inputs. ${e.message}` : `The model could not score this stop. ${e.message}`;
  } finally { result.classList.remove("busy"); }
}

function band(p, t) { return p >= t ? "HIGH" : p >= 0.6 * t ? "MEDIUM" : "LOW"; }
const BAND_TEXT = {
  HIGH: "High risk. Flag to station control and add platform staff.",
  MEDIUM: "Medium risk. Watch it; act if conditions worsen.",
  LOW: "Low risk. No action needed.",
};

function renderResult(w) {
  const p = w.probability, t = w.threshold, b = band(p, t);
  const st = S.stationById[S.record.location];
  const result = $(".result");
  result.dataset.band = b;
  const el = $("#prob"), from = Number(el.dataset.v || 0);
  el.dataset.v = p;
  if (T) {
    d3.select(el).transition().duration(T).tween("text", () => { const i = d3.interpolateNumber(from, p); return (k) => { el.textContent = Math.round(i(k) * 100); }; });
  } else el.textContent = Math.round(p * 100);
  $("#band-text").textContent = BAND_TEXT[b];
  const ratio = p / S.insights.base_rate;
  $("#context").textContent = `${st.name} averages ${pct(st.incident_rate, 1)}. This stop scores ${ratio >= 1 ? `${ratio.toFixed(1)} times` : `${Math.round(ratio * 100)}% of`} the network average of ${pct(S.insights.base_rate, 1)}.`;
  drawRuler(p, t, st);
}

export function drawRuler(p, t, st) {
  const el = $("#ruler");
  const { svg, g, w } = frame(el, 92, { top: 30, right: 6, bottom: 22, left: 6 });
  svg.attr("aria-hidden", "true");
  const x = d3.scaleLinear().domain([0, 1]).range([0, w]).clamp(true);
  const ht = hatch(svg, "rh", "#fff");
  const trackY = 8, th = 12;
  g.append("rect").attr("x", 0).attr("y", trackY).attr("width", x(0.6 * t)).attr("height", th).attr("fill", "none").attr("stroke", "#fff").attr("stroke-width", 1);
  g.append("rect").attr("x", x(0.6 * t) + 2).attr("y", trackY).attr("width", x(t) - x(0.6 * t) - 4).attr("height", th).attr("fill", ht).attr("stroke", "#fff").attr("stroke-width", 1);
  g.append("rect").attr("x", x(t)).attr("y", trackY).attr("width", x(1) - x(t)).attr("height", th).attr("fill", "#fff");
  // on narrow screens "Medium" would collide with the threshold label, so it is dropped
  [["Low", 0.3 * t], ...(w < 440 ? [] : [["Medium", 0.8 * t]]), ["High", (1 + t) / 2]].forEach(([l, v]) =>
    g.append("text").attr("x", x(v)).attr("y", trackY + th + 18).attr("text-anchor", "middle").attr("fill", "#cfcfcf").attr("font-size", 11).text(l));
  g.append("text").attr("x", x(t)).attr("y", trackY + th + 18).attr("text-anchor", "middle").attr("fill", "#fff").attr("font-size", 11).attr("font-weight", 600).text(`Alert at ${pct(t)}`);
  // station average: hollow diamond under the track
  const sx = x(st.incident_rate);
  g.append("path").attr("d", d3.symbol(d3.symbolDiamond, 54)()).attr("transform", `translate(${sx},${trackY + th / 2})`).attr("fill", "#000").attr("stroke", "#fff").attr("stroke-width", 1.5);
  // needle
  const needle = g.append("g").attr("transform", `translate(${x(Number($("#ruler").dataset.p || 0))},0)`);
  needle.append("path").attr("d", "M-7,-14 L7,-14 L0,-3 Z").attr("fill", "#fff");
  needle.append("line").attr("y1", -3).attr("y2", trackY + th + 3).attr("stroke", "#fff").attr("stroke-width", 2);
  needle.transition().duration(T).attr("transform", `translate(${x(p)},0)`);
  el.dataset.p = p;
  g.append("text").attr("x", sx).attr("y", -6).attr("text-anchor", sx < 60 ? "start" : "middle").attr("fill", "#cfcfcf").attr("font-size", 11)
    .attr("dx", sx < 60 ? -4 : 0).text(Math.abs(sx - x(p)) < 70 ? "" : `${st.code} average`);
}
