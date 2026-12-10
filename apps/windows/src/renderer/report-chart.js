const runId = location.hash.slice(1);
const chart = document.getElementById("chart");
const loader = document.createElement("script");
let rows, loaded = false;

function draw() {
  if (!loaded || !rows || !chart.clientWidth) return;
  const data = google.visualization.arrayToDataTable([["Sensor", "Readings"], ...rows]);
  const bars = new google.visualization.BarChart(chart);
  google.visualization.events.addOneTimeListener(bars, "ready", () => parent.postMessage({ type: "chart-drawn", run: runId }, "*"));
  bars.draw(data, {
    backgroundColor: "transparent", colors: ["#236ea1"], legend: { position: "none" },
    chartArea: { left: chart.clientWidth < 280 ? 100 : 125, right: 20, top: 10, bottom: 25 },
    fontName: "Arial", fontSize: 11, tooltip: { trigger: "none" }, enableInteractivity: false,
    hAxis: { format: "0", minValue: 0, viewWindow: { min: 0 }, textStyle: { color: "#405c72" }, gridlines: { color: "#d9e5ee" } },
    vAxis: { textStyle: { color: "#19384f" } },
  });
}

loader.src = "https://www.gstatic.com/charts/loader.js";
loader.referrerPolicy = "no-referrer";
const unavailable = () => parent.postMessage({ type: "chart-unavailable", run: runId }, "*");
loader.onerror = unavailable;
loader.onload = () => google.charts.load("current", { packages: ["corechart"] }).then(() => {
  loaded = true;
  draw();
}).catch(unavailable);
window.addEventListener("message", ({ source, data }) => {
  if (source !== parent || data?.type !== "report-counts" || !Array.isArray(data.counts)) return;
  rows = data.counts;
  draw();
});
new ResizeObserver(draw).observe(chart);
document.head.append(loader);
parent.postMessage({ type: "chart-mount", run: runId }, "*");
