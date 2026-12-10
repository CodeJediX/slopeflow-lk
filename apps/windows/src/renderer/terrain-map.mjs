import { Map, Marker, NavigationControl, ScaleControl, setWorkerUrl } from "./assets/maplibre/maplibre-gl.mjs";

const root = new URL(".", import.meta.url).href;
const elevationId = "sri-lanka-elevation";
const hillshadeId = "sri-lanka-hillshade";
const islandBounds = [79.05, 5.70, 82.05, 10.05];
const views = {
  island: { center: [80.69, 7.84], zoom: 6.28, pitch: 48, bearing: -11 },
  pilot: { center: [80.30, 7.17], zoom: 9.18, pitch: 54, bearing: -19 },
};
const severity = ["critical", "moderate", "normal", "dry", "offline"];
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
let map, parentOrigin, usingBasemap, loadTimer;
let mapReady = false, mapFailed = false, flat = false, view = "island";
let nodes = [], markers = [];

setWorkerUrl(root + "assets/maplibre/maplibre-gl-worker.mjs");

function send(type, detail = {}) {
  if (!parentOrigin) return;
  const target = parentOrigin === "null" || parentOrigin === "file://" ? "*" : parentOrigin;
  window.parent.postMessage({ type, mapKind: "terrain", ...detail }, target);
}

function postStatus() {
  if (mapFailed) send("map-failed");
  if (mapReady) send("map-ready", { basemap: usingBasemap });
}

function onFailure() {
  clearTimeout(loadTimer);
  mapFailed = true;
  mapReady = false;
  postStatus();
}

function reliefStyle(base) {
  const style = base || {
    version: 8,
    sources: {
      "sri-lanka-outline": {
        type: "geojson", data: root + "assets/sri-lanka.geojson",
        attribution: '<a href="https://www.naturalearthdata.com/">Natural Earth</a>',
      },
    },
    layers: [
      { id: "sea", type: "background", paint: { "background-color": "#1d3955" } },
      { id: "land", type: "fill", source: "sri-lanka-outline", paint: { "fill-color": "#b1c7d2" } },
    ],
  };
  style.sources[elevationId] = {
    type: "raster-dem",
    tiles: [root + "assets/elevation/{z}/{x}/{y}.png"],
    encoding: "terrarium", tileSize: 256, minzoom: 5, maxzoom: 11, bounds: islandBounds,
    attribution: 'Elevation: <a href="https://registry.opendata.aws/terrain-tiles/">Mapzen / AWS Open Data</a>',
  };
  style.sources[hillshadeId] = { ...style.sources[elevationId] };
  style.layers = style.layers.filter(layer => layer.type !== "fill-extrusion" && layer.source !== "ne2_shaded");
  delete style.sources.ne2_shaded;
  const water = style.layers.find(layer => layer.id === "water" && layer.type === "fill");
  if (water) water.paint["fill-color"] = "#a7c9e5";
  const shade = {
    id: "sri-lanka-relief", type: "hillshade", source: hillshadeId,
    paint: {
      "hillshade-shadow-color": "#2c4154",
      "hillshade-highlight-color": "#f5f5ec",
      "hillshade-accent-color": "#587076",
      "hillshade-exaggeration": 0.52,
    },
  };
  const labels = style.layers.findIndex(layer => layer.type === "symbol");
  style.layers.splice(labels < 0 ? style.layers.length : labels, 0, shade);
  style.terrain = { source: elevationId, exaggeration: 1.35 };
  return style;
}

function cameraFor(preset) {
  const camera = views[preset];
  const width = document.getElementById("terrain").clientWidth;
  const inset = Math.max(-0.85, Math.min(0, Math.log2(width / 690)));
  return { ...camera, zoom: camera.zoom + (preset === "pilot" ? inset : inset / 3), pitch: flat ? 0 : camera.pitch };
}

function animate(camera) {
  map.easeTo({ ...camera, duration: reducedMotion.matches ? 0 : 660 });
}

function markerGroups() {
  const groups = [];
  for (const sensor of nodes) {
    const position = [sensor.longitude, sensor.latitude];
    const pixel = map.project(position);
    const nearby = map.getZoom() < 11.4 &&
      groups.find(group => group.pixel.dist(pixel) < 30);
    if (nearby) nearby.sensors.push(sensor);
    else groups.push({ position, pixel, sensors: [sensor] });
  }
  return groups;
}

function drawMarkers() {
  if (!mapReady) return;
  const focused = document.activeElement?.dataset.sensorKey;
  let replacement;
  markers.forEach(marker => marker.remove());
  markers = markerGroups().map(({ position, sensors }) => {
    const sensor = sensors[0];
    const grouped = sensors.length > 1;
    const key = sensors.map(item => item.device_id).sort().join(",");
    const status = severity.find(value => sensors.some(item => item.status === value)) || "normal";
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.sensorKey = key;
    button.className = `terrain-pin ${status}`;
    if (sensors.some(item => item.selected)) button.classList.add("selected");
    if (grouped) {
      button.classList.add("cluster");
      button.textContent = sensors.length;
      button.title = `${sensors.length} sensors · zoom to view`;
      button.onclick = () => animate({
        center: position, zoom: Math.min(12, map.getZoom() + 1.8), pitch: flat ? 0 : views.pilot.pitch,
      });
    } else {
      button.textContent = sensor.hazard_type === "LANDSLIDE" ? "L" : "F";
      button.title = `${sensor.name} · ${status === "offline" ? "SIM offline" : status}`;
      button.setAttribute("aria-pressed", Boolean(sensor.selected));
      button.onclick = () => send("map-node", { deviceId: sensor.device_id });
    }
    button.setAttribute("aria-label", button.title);
    if (focused === key) replacement = button;
    return new Marker({ element: button }).setLngLat(position).addTo(map);
  });
  replacement?.focus({ preventScroll: true });
}

window.addEventListener("message", ({ origin, source, data }) => {
  if (source !== window.parent || ![location.origin, "null", "file://"].includes(origin)) return;
  parentOrigin = origin;
  if (data?.type === "atlas-nodes" && Array.isArray(data.nodes)) {
    nodes = data.nodes.filter(node => node && typeof node.device_id === "string" &&
      Number.isFinite(node.latitude) && Number.isFinite(node.longitude));
    drawMarkers();
    postStatus();
  }
  if (data?.type === "terrain-view" && Object.hasOwn(views, data.view)) {
    view = data.view;
    if (mapReady) animate(cameraFor(view));
  }
  if (data?.type === "terrain-pitch") {
    flat = data.flat === true;
    if (mapReady) animate({ pitch: flat ? 0 : views[view].pitch });
  }
  if (data?.type === "terrain-focus" && mapReady) {
    const sensor = nodes.find(node => node.device_id === data.deviceId);
    if (sensor) animate({
      center: [sensor.longitude, sensor.latitude], zoom: Math.max(11.6, map.getZoom()),
    });
  }
});

async function start() {
  let base;
  try {
    const response = await fetch("https://tiles.openfreemap.org/styles/liberty", {
      signal: AbortSignal.timeout(5000),
    });
    if (response.ok) base = await response.json();
  } catch {
    // The bundled outline and elevation can render without the online basemap.
  }
  usingBasemap = Boolean(base);
  map = new Map({
    container: "terrain", style: reliefStyle(base),
    ...cameraFor(view), minZoom: 5.1, maxZoom: 15, maxPitch: 68,
    maxBounds: [[77.1, 4.3], [84.6, 11.6]], renderWorldCopies: false,
    fadeDuration: reducedMotion.matches ? 0 : 180,
  });
  map.addControl(new NavigationControl({ visualizePitch: true }), "top-right");
  map.addControl(new ScaleControl({ unit: "metric" }), "bottom-left");
  map.on("moveend", drawMarkers);
  map.on("idle", () => {
    if (mapFailed || mapReady) return;
    clearTimeout(loadTimer);
    mapReady = true;
    drawMarkers();
    postStatus();
  });
  map.getCanvas().addEventListener("webglcontextlost", onFailure, { once: true });
  loadTimer = setTimeout(() => {
    if (mapReady) return;
    if (usingBasemap) {
      usingBasemap = false;
      map.setStyle(reliefStyle());
      loadTimer = setTimeout(onFailure, 4500);
    } else onFailure();
  }, 6800);
}

start().catch(onFailure);
