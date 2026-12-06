/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
/* TNR incident risk web app: entry point.
   Talks only to this service's own API: /health, /insights, /what-if,
   /monitoring/*, /demo/*. Charts are drawn with D3 (self-hosted in /static/vendor).

   js/util.js        formatting helpers and constants
   js/state.js       shared state
   js/api.js         fetch wrapper
   js/svg.js         tooltip and chart drawing helpers
   js/linemap.js     the station line map
   js/scorer.js      the stop form and result panel
   js/whatif.js      the four what-if charts
   js/charts.js      "how the model behaves" charts and tables
   js/monitoring.js  the live monitoring panel */
import { $ } from "./js/util.js";
import { api } from "./js/api.js";
import { S } from "./js/state.js";
import { drawLineMap } from "./js/linemap.js";
import { drawRuler, loadPreset, selectStation, setupForm } from "./js/scorer.js";
import { renderWhatIf } from "./js/whatif.js";
import { fairnessChart, fillFacts, hourChart, importanceChart, modelsTable, thresholdChart } from "./js/charts.js";
import { refreshMonitoring, setupMonitoring } from "./js/monitoring.js";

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

// ------------------------------------------------------------------ boot
function drawAll() {
  drawLineMap(selectStation); hourChart(); thresholdChart(); importanceChart(); fairnessChart();
  if (S.lastWhatIf) { renderWhatIf(S.lastWhatIf, selectStation); drawRuler(S.lastWhatIf.probability, S.lastWhatIf.threshold, S.stationById[S.record.location]); }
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
