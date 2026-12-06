/* TNR incident risk web app.
   Talks only to this service's own API: /health, /insights, /what-if,
   /monitoring/*, /demo/*. Charts are drawn with D3 (self-hosted in /static/vendor). */
(() => {
  "use strict";

  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const pct = (v, d = 0) => (v == null ? "n/a" : `${(v * 100).toFixed(d)}%`);
  const gbp = (v) => `£${Math.round(v).toLocaleString("en-GB")}`;
  const num = (v) => Math.round(v).toLocaleString("en-GB");
  const hh = (h) => `${String(h).padStart(2, "0")}:00`;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const T = reduceMotion ? 0 : 450;

  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const FEATURE_NAMES = {
    on_train_forecast: "Boarding forecast", off_train_forecast: "Alighting forecast",
    on_train_bookings: "Boarding bookings", off_train_bookings: "Alighting bookings",
    location: "Station", dwell_time: "Dwell time", location_hour: "Hour of day",
    train_route_id: "Route", train_service: "Service number", day: "Day of week", month: "Month",
    origin: "Origin", dest: "Destination", origin_part_of_day: "Part of day at origin",
    dest_part_of_day: "Part of day at destination", location_part_of_day: "Part of day",
    weather_main: "Weather", rain_1h: "Rain", snow_1h: "Snow", wind_speed: "Wind speed",
    humidity: "Humidity", pressure: "Air pressure", temp: "Temperature", feels_like: "Feels-like temperature",
    clouds_all: "Cloud cover", prediction_score: "Model score",
  };
  const fname = (f) => FEATURE_NAMES[f] || f;

  const S = { insights: null, record: null, threshold: 0.59, stationById: {}, lastWhatIf: null, ctrl: null };

  // ------------------------------------------------------------------ API
  async function api(path, opts = {}) {
    const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = Array.isArray(body.detail)
        ? body.detail.map((d) => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join("; ")
        : body.detail || res.statusText;
      const err = new Error(detail); err.status = res.status; throw err;
    }
    return body;
  }

  // ------------------------------------------------------------------ tooltip
  const tip = $("#tip");
  function showTip(evt, html) {
    tip.innerHTML = html; tip.hidden = false;
    const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
    let x = evt.clientX + pad, y = evt.clientY + pad;
    if (x + w > window.innerWidth - 8) x = evt.clientX - w - pad;
    if (y + h > window.innerHeight - 8) y = evt.clientY - h - pad;
    tip.style.left = `${x}px`; tip.style.top = `${y}px`;
  }
  const hideTip = () => { tip.hidden = true; };
  const row = (k, v) => `<div class="row"><span>${k}</span><span>${v}</span></div>`;

  // Shared SVG defs: one diagonal hatch, used wherever "in between" needs a fill without a hue
  function hatch(svg, id, color = "#000", bg = "none") {
    const p = svg.append("defs").append("pattern").attr("id", id).attr("patternUnits", "userSpaceOnUse")
      .attr("width", 6).attr("height", 6).attr("patternTransform", "rotate(45)");
    if (bg !== "none") p.append("rect").attr("width", 6).attr("height", 6).attr("fill", bg);
    p.append("line").attr("x1", 0).attr("y1", 0).attr("x2", 0).attr("y2", 6).attr("stroke", color).attr("stroke-width", 2);
    return `url(#${id})`;
  }

  function frame(el, height, margin) {
    const width = Math.max(260, el.clientWidth);
    d3.select(el).selectAll("*").remove();
    const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`).attr("role", "img");
    const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);
    return { svg, g, w: width - margin.left - margin.right, h: height - margin.top - margin.bottom };
  }

  // ------------------------------------------------------------------ status
  async function connect() {
    const status = $("#status"), text = $("#status-text");
    status.className = "status waiting";
    const slow = setTimeout(() => { text.textContent = "Waking the free server, up to a minute"; }, 2500);
    for (let attempt = 0; attempt < 30; attempt++) {
      try {
        const h = await api("/health");
        clearTimeout(slow);
        status.className = "status live";
        text.textContent = `Model live: ${h.model_version.replace(/_v(\d{4})(\d{2})(\d{2}).*/, " $3/$2/$1").replace("_", " ")}`;
        return true;
      } catch { await new Promise((r) => setTimeout(r, 2000)); }
    }
    clearTimeout(slow);
    status.className = "status"; text.textContent = "Model unreachable";
    return false;
  }

  // ------------------------------------------------------------------ hero
  function fillFacts(ins) {
    const b = ins.business;
    $("[data-fill=n_rows]").textContent = num(ins.n_rows);
    $("[data-fact=flag]").textContent = pct(b.flag_rate);
    $("[data-fact=precision]").textContent = pct(b.precision);
    $("[data-fact=recall]").textContent = `1 in ${Math.round(1 / b.recall)}`;
    $("[data-fact=saving]").textContent = gbp(b.saving_per_1000);
  }

  function drawLineMap() {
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
      .on("click", (e, s) => selectStation(s.code, true))
      .on("keydown", (e, s) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectStation(s.code, true); } });
    markActiveStation();
  }

  function markActiveStation() {
    if (!S.record) return;
    d3.selectAll("#linemap .station").classed("active", (s) => s.code === S.record.location);
  }

  function selectStation(code, scroll) {
    S.record.location = code;
    $("#f-location").value = code;
    markActiveStation();
    scoreSoon(0);
    if (scroll) $("#score").scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth" });
  }

  // ------------------------------------------------------------------ form
  const partOfDay = (h) => (h >= 20 ? "Night" : h >= 16 ? "Evening" : h >= 12 ? "Noon" : h >= 8 ? "Morning" : h >= 4 ? "Early Morning" : "Late Night");

  function fillSelect(name, values, label = (v) => v) {
    const sel = $(`[name=${name}]`);
    sel.innerHTML = values.map((v) => `<option value="${v}">${label(v)}</option>`).join("");
  }

  function setupForm() {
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

  function loadPreset(key) {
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
      renderWhatIf(w);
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

  function drawRuler(p, t, st) {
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

  // ------------------------------------------------------------------ what-if small multiples
  function renderWhatIf(w) {
    const t = w.threshold;
    curve($("#wi-load"), w.load, { cur: w.current.load, t, fmt: (v) => num(v), unit: "passengers", fx: (d) => d.x });
    curve($("#wi-dwell"), w.dwell, { cur: w.current.dwell, t, fmt: (v) => `${v} min`, unit: "", fx: (d) => d.x, missing: w.current.dwell == null });
    curve($("#wi-hour"), w.hour, { cur: w.current.hour, t, fmt: hh, unit: "", fx: (d) => d.x, ticks: [0, 6, 12, 18, 23] });
    stationBars($("#wi-station"), w.station, { cur: w.current.station, t });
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
      .on("click", (e, d) => selectStation(d.x, false));
  }

  // Bar with 4px rounded data end, square at the baseline
  function roundTop(x, y, w, h, r) {
    if (h <= 0) return "";
    r = Math.min(r, h);
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }
  function roundRight(x, y, w, h, r) {
    if (w <= 0) return "";
    r = Math.min(r, w);
    return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
  }

  // ------------------------------------------------------------------ how it behaves
  function table(key, head, rows) {
    $(`[data-table=${key}]`).innerHTML = `<table><thead><tr>${head.map((x) => `<th>${x}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  function hourChart() {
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

  function thresholdChart() {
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

  function importanceChart() {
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

  function fairnessChart() {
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

  function modelsTable() {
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

  // ------------------------------------------------------------------ monitoring
  const GLYPH = {
    OK: '<svg class="glyph" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="8" fill="none" stroke="#000" stroke-width="2.5"/></svg>',
    WARNING: '<svg class="glyph" viewBox="0 0 22 22" aria-hidden="true"><defs><pattern id="gw" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)"><line y2="5" stroke="#000" stroke-width="2"/></pattern></defs><rect x="3" y="3" width="16" height="16" fill="url(#gw)" stroke="#000" stroke-width="2.5"/></svg>',
    ALERT: '<svg class="glyph" viewBox="0 0 22 22" aria-hidden="true"><rect x="3" y="3" width="16" height="16" fill="#000"/></svg>',
  };
  const STATUS_TEXT = { OK: "No drift", WARNING: "Some drift, keep watching", ALERT: "Drift alert, investigate" };

  async function refreshMonitoring() {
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

  function setupMonitoring() {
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

  // ------------------------------------------------------------------ boot
  function drawAll() {
    drawLineMap(); hourChart(); thresholdChart(); importanceChart(); fairnessChart();
    if (S.lastWhatIf) { renderWhatIf(S.lastWhatIf); drawRuler(S.lastWhatIf.probability, S.lastWhatIf.threshold, S.stationById[S.record.location]); }
  }

  async function boot() {
    if (!(await connect())) return;
    S.insights = await api("/insights");
    S.insights.stations.forEach((s) => { S.stationById[s.code] = s; });
    S.threshold = S.insights.threshold;
    fillFacts(S.insights);
    setupForm();
    setupMonitoring();
    modelsTable();
    loadPreset("midday");
    drawAll();
    refreshMonitoring().catch(() => {});
    let rt;
    let lastW = window.innerWidth;
    window.addEventListener("resize", () => {
      if (window.innerWidth === lastW) return;
      lastW = window.innerWidth; clearTimeout(rt); rt = setTimeout(drawAll, 150);
    });
  }

  boot();
})();
