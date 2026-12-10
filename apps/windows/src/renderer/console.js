const $ = id => document.getElementById(id);
const bySriLanka = new Intl.DateTimeFormat("en-LK", { timeStyle: "medium", timeZone: "Asia/Colombo" });
const states = {
  FLOOD: [
    ["DRY", "Dry", "No public alert", "dry"], ["NORMAL", "Normal", "No public alert", "normal"],
    ["SLIGHTLY_ABOVE_THRESHOLD", "Slightly above threshold", "Officer review", "moderate"],
    ["WAY_ABOVE_THRESHOLD", "Way above threshold", "Automatic dispatch", "critical"],
  ],
  LANDSLIDE: [
    ["NO_SLIDE", "No slide", "No public alert", "normal"],
    ["MODERATE_SLIDE", "Moderate slide", "Officer review", "moderate"],
    ["MAJOR_LANDSLIDE", "Major landslide", "Automatic dispatch", "critical"],
  ],
};
let nodes = [], activeWarnings = [], currentDevice, currentWarning, connected = false;
let backend = location.protocol === "file:" ? "https://pamindu.alwaysdata.net" : location.origin;
let key = "", polling = false, busy = false, drillBusy = false, zoom = false, mapReady = false, flatMap = false;
let officerAuth = "key";
let canOperate = false, googleDemoAccess = false;
let mapMode = "schematic", mapFrameLoaded = false, mapTimeout, previewVersion = 0, currentGauge, gaugeImage, cameraRevision;
let broadcastPreview, drafting = false;
let manualDemo = true, manualSending = false, manualEvent = null;
const staleTranslations = new Set();
const broadcastLanguages = [
  { id: "message", heading: "English", drill: "Drill only. " },
  { id: "message-sinhala", key: "sinhala", heading: "සිංහල", drill: "මෙය අභ්‍යාසයක් පමණි. ", script: /[අ-ෆ]/u },
  { id: "message-tamil", key: "tamil", heading: "தமிழ்", drill: "இது ஓர் ஒத்திகை மட்டுமே. ", script: /[அ-ஹ]/u },
];
const waitingStages = {
  evidence: "Waiting for a warning", draft: "Waiting for evidence", translate: "English, Sinhala and Tamil",
  review: "Review all three messages", delivery: "Waiting for approval",
};

function element(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}

function status(node) {
  return node.sim_status === "OFFLINE" ? "offline" : node.risk_state.toLowerCase();
}

function notice(message, error = false) {
  $("notice").hidden = !message;
  $("notice").textContent = message || "";
  $("notice").className = error ? "error" : "";
}

async function request(route, payload) {
  let result;
  const method = payload === undefined ? "GET" : "POST";
  if (window.floodsentinel) {
    result = await window.floodsentinel.request(route, method, payload);
  } else {
    const response = await fetch(backend + route, {
      method, redirect: "error", signal: AbortSignal.timeout(30000),
      headers: { ...(key ? { Authorization: "Bearer " + key } : {}), "Content-Type": "application/json" },
      body: method === "POST" ? JSON.stringify(payload) : undefined,
    });
    result = { ok: response.ok, status: response.status, data: response.status === 204 ? null
      : response.ok && route.endsWith("/snapshot") ? URL.createObjectURL(await response.blob()) : await response.json() };
  }
  if (!result.ok) {
    const detail = result.data?.detail;
    const error = new Error(typeof detail === "string" ? detail : "The backend could not complete the request");
    error.status = result.status;
    throw error;
  }
  return result.data;
}

function visibleNodes() {
  return nodes.filter(node => $(node.hazard_type === "FLOOD" ? "filter-flood" : "filter-landslide").checked);
}

function tellMap(type, detail = {}) {
  if (mapMode !== "schematic" && mapFrameLoaded) $("map-frame").contentWindow?.postMessage({ type, ...detail }, backend);
}

function paintMap() {
  const visible = visibleNodes();
  tellMap("atlas-nodes", { nodes: visible.map(node => ({
    device_id: node.device_id, name: node.name, hazard_type: node.hazard_type,
    latitude: node.latitude, longitude: node.longitude,
    status: status(node), selected: node.device_id === currentDevice,
  })) });
  const canvas = $("atlas");
  const { point, ctx } = window.drawAtlas(canvas, zoom);
  const markers = [];
  const fleet = [];
  const focusedFleetKey = document.activeElement?.dataset.fleetKey;
  visible.forEach((node, index) => {
    const offline = node.sim_status === "OFFLINE";
    const label = offline ? "SIM offline" : node.risk_state.toLowerCase();
    const caption = node.name + " · " + label;
    const selected = currentDevice === node.device_id;
    const choose = () => selectDevice(node.device_id);
    const button = element("button", undefined, "fleet-node " + status(node));
    button.type = "button";
    button.dataset.fleetKey = node.device_id;
    button.setAttribute("aria-pressed", selected);
    button.setAttribute("aria-label", caption);
    button.append(element("span", node.name), element("small", label));
    button.onclick = () => {
      choose();
      if (mapMode === "terrain") tellMap("terrain-focus", { deviceId: node.device_id });
    };
    fleet.push(button);
    const [x, y] = point(node.latitude, node.longitude);
    if (x < 0 || y < 0 || x > canvas.clientWidth || y > canvas.clientHeight) return;
    const offsets = [[-46,-35],[ -39,38],[35,-39],[41,35],[28,-16]];
    const [dx, dy] = node.simulated ? offsets[index % offsets.length] : [0,0];
    const pin = element("button", node.hazard_type === "FLOOD" ? "F" : "L", "marker " + status(node));
    if (selected) pin.classList.add("selected");
    pin.type = "button";
    pin.title = caption;
    pin.setAttribute("aria-label", caption);
    pin.onclick = choose;
    pin.style.left = (x + dx) + "px";
    pin.style.top = (y + dy) + "px";
    ctx.strokeStyle = "#8cb2ce";
    ctx.lineWidth = .8;
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + dx, y + dy); ctx.stroke();
    markers.push(pin);
  });
  $("markers").replaceChildren(...markers);
  $("fleet").replaceChildren(...(fleet.length ? fleet : [
    element("span", connected ? "No sensors match the visible layers." : "Connect to see the sensor fleet.", "muted"),
  ]));
  if (focusedFleetKey) fleet.find(button => button.dataset.fleetKey === focusedFleetKey)?.focus({ preventScroll: true });
}

function setMap(mode) {
  clearTimeout(mapTimeout);
  mapMode = mode;
  mapReady = false;
  mapFrameLoaded = false;
  const frame = $("map-frame");
  frame.hidden = mode === "schematic";
  frame.classList.add("loading");
  frame.inert = true;
  $("atlas").inert = false;
  $("markers").inert = false;
  $("map-mode").value = mode;
  $("map-tilt").hidden = true;
  $("map-zoom").hidden = false;
  if (mode === "schematic") {
    frame.removeAttribute("src");
    $("map-provider").textContent = "Schematic · Sri Lanka";
  } else {
    const terrain = mode === "terrain";
    $("map-provider").textContent = terrain ? "Loading 3D terrain…" : "Loading Google Maps…";
    frame.title = terrain ? "Interactive 3D terrain for Sri Lanka" : "Google Maps sensor map";
    frame.src = backend + (terrain ? "/host/terrain-map.html" : "/host/google-map");
    mapTimeout = setTimeout(mapFailed, terrain ? 21000 : 11000);
  }
  paintMap();
}

function mapFailed() {
  const mode = mapMode;
  window.dispatchEvent(new CustomEvent("map-observed", { detail: { mode, rendered: false } }));
  setMap("schematic");
  $("map-provider").textContent = mode === "terrain" ? "Schematic · 3D terrain unavailable"
    : "Schematic · Google Maps unavailable";
}

window.addEventListener("message", event => {
  const frame = $("map-frame");
  if (event.source !== frame.contentWindow || event.origin !== backend || mapMode === "schematic") return;
  if ((mapMode === "terrain") !== (event.data?.mapKind === "terrain")) return;
  if (event.data?.type === "map-ready" && !mapReady) {
    window.dispatchEvent(new CustomEvent("map-observed", {
      detail: { mode: mapMode, rendered: true, basemap: event.data.basemap !== false },
    }));
    clearTimeout(mapTimeout);
    mapReady = true;
    frame.classList.remove("loading");
    frame.inert = false;
    $("atlas").inert = true;
    $("markers").inert = true;
    $("map-tilt").hidden = mapMode !== "terrain";
    $("map-zoom").hidden = mapMode === "google";
    $("map-provider").textContent = mapMode === "google" ? "Google Maps · Sri Lanka"
      : event.data.basemap === false ? "3D terrain · elevation and coastline" : "3D terrain · roads and elevation";
    if (mapMode === "terrain") {
      tellMap("terrain-view", { view: zoom ? "pilot" : "island" });
      if (flatMap) tellMap("terrain-pitch", { flat: true });
    }
  }
  if (event.data?.type === "map-failed") mapFailed();
  if (event.data?.type === "map-node" && visibleNodes().some(node => node.device_id === event.data.deviceId)) {
    selectDevice(event.data.deviceId);
  }
});
$("map-frame").onload = () => {
  mapFrameLoaded = mapMode !== "schematic";
  paintMap();
};

function metrics(values) {
  return values.map(([label, value]) => {
    const cell = element("div");
    cell.append(element("small", label), element("strong", value));
    return cell;
  });
}

function readings(node, row) {
  if (!row) return [];
  if (node.hazard_type === "FLOOD") return [
    ["Water level", row.water_level_cm.toFixed(1) + " cm"], ["Threshold", row.threshold_pct.toFixed(1) + "%"],
    ["Secondary", row.secondary_sensor_triggered ? "Triggered" : "Clear"],
  ];
  return [
    ["Tilt change", row.tilt_delta_deg.toFixed(1) + "°"], ["Soil moisture", row.soil_moisture_pct.toFixed(0) + "%"],
    ...["X", "Y", "Z"].map(axis => [axis + " acceleration", row["axis_" + axis.toLowerCase()].toFixed(3) + " g"]),
  ];
}

function updateCamera(src) {
  if (gaugeImage?.startsWith("blob:")) URL.revokeObjectURL(gaugeImage);
  gaugeImage = src;
  if (src) $("snapshot").src = src;
  else $("snapshot").removeAttribute("src");
  $("snapshot").hidden = !src;
}

async function refreshInspector() {
  const id = currentDevice;
  if (!id) return;
  const { node, telemetry } = await request("/api/devices/" + id + "/telemetry");
  if (id !== currentDevice) return;
  const risk = status(node);
  $("node-state").hidden = false;
  $("node-state").className = "pill " + risk;
  $("node-state").textContent = risk === "offline" ? "SIM OFFLINE" : node.risk_state;
  $("device-name").textContent = node.name;
  $("device-id").textContent = node.device_id;
  $("device-location").textContent = [node.town, node.district, node.latitude.toFixed(4) + "° N",
    node.longitude.toFixed(4) + "° E", node.last_heartbeat ? "Heartbeat " + bySriLanka.format(node.last_heartbeat * 1000) : "No heartbeat"].join(" · ");
  $("readings").replaceChildren(...metrics(readings(node, telemetry[0])));
  $("reading-source").hidden = !telemetry.length;
  if (telemetry.length) {
    const sample = telemetry[0];
    const label = sample.event_id === "pilot-slope-baseline" ? "Simulated baseline" : sample.simulated ? "Simulated reading" : "Sensor reading";
    $("reading-source").textContent = label + " · " + bySriLanka.format(sample.recorded_at * 1000) + " SLST";
  }
  const logs = telemetry.slice(0, 5).map(item => {
    const row = element("li", undefined, "reading-log");
    const moment = element("time", bySriLanka.format(item.recorded_at * 1000));
    moment.dateTime = new Date(item.recorded_at * 1000).toISOString();
    const value = node.hazard_type === "FLOOD" ? item.water_level_cm + " cm"
      : item.tilt_delta_deg.toFixed(1) + "° tilt · " + item.soil_moisture_pct.toFixed(0) + "% moisture";
    row.append(moment, element("span", item.risk_state, item.risk_state.toLowerCase()), element("strong", value));
    return row;
  });
  $("logs").replaceChildren(...(logs.length ? logs : [element("li", "Waiting for telemetry", "muted")]));
  $("camera").hidden = node.hazard_type !== "FLOOD";
  $("gauge").hidden = !node.simulated || !canOperate;
  const revision = telemetry[0]?.id ?? 0;
  if (node.simulated && node.hazard_type === "FLOOD" && cameraRevision !== revision) {
    cameraRevision = revision;
    try {
      const src = await request("/api/devices/" + id + "/snapshot");
      if (id === currentDevice && cameraRevision === revision) {
        updateCamera(src);
        $("gauge-result").textContent = "";
      }
      else if (src.startsWith("blob:")) URL.revokeObjectURL(src);
    } catch (error) {
      if (id === currentDevice) $("gauge-result").textContent = error.message;
    }
  } else if (!node.simulated && node.hazard_type === "FLOOD" && telemetry[0]?.camera_snapshot_url !== gaugeImage) {
    updateCamera(telemetry[0]?.camera_snapshot_url);
    $("gauge-result").textContent = gaugeImage ? "" : "No camera snapshot has been received.";
  }
}

function drawSimulation() {
  const node = nodes.find(item => item.device_id === currentDevice);
  $("simulation-node").textContent = node?.name || "Select a pilot sensor";
  const cases = node ? states[node.hazard_type] : [];
  $("cases").replaceChildren(...cases.map(([value, label, detail, risk]) => {
    const button = element("button", label, risk);
    button.type = "button";
    button.disabled = drillBusy;
    button.append(element("small", detail));
    button.onclick = () => runDrill("/api/sim/apply", {
      device_id: node.device_id, state: value, event_id: crypto.randomUUID(),
    });
    return button;
  }));
  $("connectivity").disabled = !node || drillBusy;
  if (node) {
    const online = node.sim_status !== "ONLINE";
    $("connectivity").textContent = online ? "Restore SIM online" : "Simulate SIM offline";
    $("connectivity").onclick = () => runDrill("/api/sim/connectivity", { device_id: node.device_id, online });
  }
}

async function runDrill(path, payload) {
  if (drillBusy) return;
  drillBusy = true;
  drawSimulation();
  try {
    const result = await request(path, payload);
    $("simulation-result").textContent = result.alert_id ? "Automatic test alert #" + result.alert_id + " queued."
      : result.sim_status ? "SIM " + result.sim_status.toLowerCase() + "."
      : result.risk_state === "MODERATE" ? "Warning added to Town broadcast." : "Telemetry updated.";
    await refresh();
  } catch (error) {
    notice(error.message, true);
  } finally {
    drillBusy = false;
    drawSimulation();
  }
}

async function selectDevice(id) {
  if (id === currentDevice) return;
  currentDevice = id;
  cameraRevision = undefined;
  updateCamera(null);
  $("gauge-result").textContent = "";
  $("briefing-audio").removeAttribute("src");
  $("briefing-audio").hidden = true;
  $("briefing-status").textContent = "";
  $("simulation-result").textContent = "";
  paintMap();
  drawSimulation();
  try { await refreshInspector(); } catch (error) { notice(error.message, true); }
}

function drawWarningSelect() {
  const select = $("warning");
  const previous = select.value;
  const values = activeWarnings.map(item => new Option(item.town + " · " + item.name, item.warning_id));
  const structure = values.map(value => value.value).join(",");
  if (select.dataset.structure === structure) return;
  select.dataset.structure = structure;
  select.replaceChildren(new Option(values.length ? "Select a warning" : "No warnings awaiting review", ""), ...values);
  if (values.some(option => option.value === previous)) select.value = previous;
  else if (previous) selectWarning();
}

function agentStage(name, state, detail) {
  const item = $("flow-" + name);
  item.dataset.state = state;
  item.querySelector("small").textContent = detail;
  if (state === "active" || state === "action") item.setAttribute("aria-current", "step");
  else item.removeAttribute("aria-current");
}

function syncBroadcast() {
  const editable = Boolean(broadcastPreview && !drafting && !busy);
  $("broadcast-tools").setAttribute("aria-busy", String(drafting));
  $("warning").disabled = busy;
  $("message-title").disabled = !editable;
  const messages = broadcastLanguages.map(language => {
    const field = $(language.id);
    field.disabled = !editable;
    return field.value.trim();
  });
  const missing = broadcastLanguages.filter((language, i) =>
    !messages[i] || (language.script && !language.script.test(messages[i])) || staleTranslations.has(language.key));
  const ready = !missing.length && Boolean($("message-title").value.trim());
  $("draft").disabled = !editable || !messages[0];
  $("broadcast").disabled = !editable || !ready;
  $("broadcast-preview").hidden = !broadcastPreview || !messages.some(Boolean);
  $("broadcast-copy").textContent = broadcastLanguages.map((language, i) => {
    const prefix = broadcastPreview?.simulated && !messages[i].startsWith(language.drill) ? language.drill : "";
    return `${language.heading}\n${messages[i] ? prefix + messages[i] : "—"}`;
  }).join("\n\n");
  const status = !broadcastPreview || busy || drafting ? ""
    : staleTranslations.size ? "English changed. Update the matching Sinhala and Tamil text."
    : ready ? "Ready for officer review" : "Complete the title and all three languages to send.";
  $("broadcast-readiness").textContent = status;
  if (editable) agentStage("review", ready ? "action" : "", ready ? "Three messages ready for review" : "Complete each language");
}

async function selectWarning({ keepReceipt = false } = {}) {
  const version = ++previewVersion;
  currentWarning = Number($("warning").value);
  broadcastPreview = null;
  drafting = false;
  staleTranslations.clear();
  $("message-title").value = "";
  broadcastLanguages.forEach(({ id }) => { $(id).value = ""; });
  $("broadcast-preview").open = false;
  $("draft-source").textContent = "Review each language before sending.";
  $("target").textContent = currentWarning ? "Looking up recipients…" : "Select an active warning to see its recipients.";
  if (!keepReceipt) {
    for (const [step, detail] of Object.entries(waitingStages)) agentStage(step, "", detail);
    $("agent-flow-status").textContent = currentWarning ? "Loading warning evidence…" : "Select a warning to begin.";
  }
  syncBroadcast();
  if (!currentWarning || !canOperate) return;
  agentStage("evidence", "active", "Loading town and recipients");
  try {
    const result = await request("/api/alerts/preview", { warning_id: currentWarning });
    if (version !== previewVersion) return;
    broadcastPreview = result;
    const recipients = `${result.recipient_count} registered ${result.recipient_count === 1 ? "recipient" : "recipients"}`;
    $("target").textContent = `${result.town}, ${result.district} · ${recipients}`;
    $("message-title").value = result.title;
    $("message").value = result.message;
    agentStage("evidence", "done", `${result.town} · ${recipients}`);
    $("agent-flow-status").textContent = "Draft and translate, or enter the three messages yourself.";
    syncBroadcast();
  } catch (error) {
    if (version === previewVersion) {
      $("target").textContent = error.message;
      agentStage("evidence", "error", "Warning could not be loaded");
      $("agent-flow-status").textContent = error.message;
    }
  }
}

async function refresh() {
  if (!connected || polling) return;
  polling = true;
  try {
    const [nextNodes, nextWarnings] = await Promise.all([request("/api/devices"), request("/api/warnings")]);
    const fleetChanged = JSON.stringify(nodes) !== JSON.stringify(nextNodes);
    nodes = nextNodes;
    if (fleetChanged) drawManualTowns();
    activeWarnings = nextWarnings;
    $("connection").textContent = "Connected";
    $("connection").dataset.ready = "true";
    $("timestamp").textContent = bySriLanka.format(new Date()) + " SLST";
    $("count-all").textContent = nodes.length;
    $("count-online").textContent = nodes.filter(node => node.sim_status === "ONLINE").length;
    $("count-moderate").textContent = activeWarnings.length;
    $("count-critical").textContent = nodes.filter(node => node.risk_state === "CRITICAL").length;
    drawWarningSelect();
    if (!currentDevice && nodes.length) await selectDevice(nodes[0].device_id);
    else {
      if (fleetChanged) { paintMap(); drawSimulation(); }
      await refreshInspector();
    }
  } catch (error) {
    if (officerAuth === "google" && error.status === 401) {
      location.reload();
      return;
    }
    $("connection").textContent = "Connection unavailable";
    $("connection").dataset.ready = "false";
  } finally {
    polling = false;
  }
}

async function connect(base, credential) {
  const origin = new URL(base).origin;
  if (!window.floodsentinel && origin !== location.origin) throw new Error("Open the web console at the backend address.");
  if (window.floodsentinel) await window.floodsentinel.connect(base, credential);
  backend = origin;
  key = credential;
  const config = await request("/api/host/config");
  canOperate = config.role !== "visitor";
  connected = true;
  if (officerAuth === "google") {
    $("officer-signout").hidden = false;
    $("settings").hidden = true;
  }
  window.dispatchEvent(new Event("officer-connected"));
  nodes = [];
  currentDevice = null;
  $("warning").value = "";
  selectWarning();
  $("mode").hidden = false;
  $("mode").textContent = config.mode === "demo" ? "TEST ENVIRONMENT" : "LIVE";
  $("broadcast-panel").hidden = !canOperate;
  $("agent-flow").hidden = !canOperate;
  manualDemo = config.mode === "demo";
  $("manual-warning").hidden = !canOperate;
  $("manual-badge").textContent = manualDemo ? "DRILL" : "OFFICER";
  $("manual-mode").textContent = manualDemo ? "Broadcasts here are labeled as test warnings." : "Use instructions issued for the selected town.";
  syncManual();
  $("review-arrow").hidden = !canOperate;
  if (canOperate) $("review-summary").href = "#broadcast-panel";
  else $("review-summary").removeAttribute("href");
  $("simulation").hidden = config.mode !== "demo" || !canOperate;
  $("briefing-panel").hidden = !config.live_briefing || !canOperate;
  if (!canOperate) $("mode").textContent = "DEMO VISITOR";
  $("map-mode").hidden = false;
  const google = $("map-mode").querySelector('[value="google"]');
  google.hidden = google.disabled = !config.google_maps;
  setMap("terrain");
  await refresh();
}

$("connect-form").onsubmit = async event => {
  event.preventDefault();
  $("connect-error").textContent = "";
  $("connect-button").disabled = true;
  connected = false;
  try {
    await connect($("backend").value, $("key").value);
    $("connection-dialog").close();
    $("key").value = "";
  } catch (error) {
    $("connect-error").textContent = error.message;
    $("connection").textContent = "Disconnected";
    $("connection").dataset.ready = "false";
  } finally { $("connect-button").disabled = false; }
};

$("draft").onclick = async () => {
  if (drafting || busy || !broadcastPreview) return;
  const version = previewVersion, id = currentWarning, preview = broadcastPreview;
  let english = $("message").value.trim();
  if (!english) return;
  let proposal;
  drafting = true;
  syncBroadcast();
  agentStage("review", "", "Waiting for translated text");
  agentStage("delivery", "", waitingStages.delivery);
  $("draft-source").textContent = "Preparing the broadcast draft…";
  try {
    if (english === preview.message) {
      agentStage("draft", "active", "Requesting an advisory draft");
      $("agent-flow-status").textContent = "Advisory request in progress…";
      try {
        proposal = await request("/api/alerts/draft", { warning_id: id });
      } catch {
        proposal = { source: "Standard template", english };
      }
      if (version !== previewVersion) return;
      window.dispatchEvent(new CustomEvent("advisory-observed", { detail: { source: proposal.source } }));
      const candidate = proposal.english.trim();
      const safeDrill = !preview.simulated || (/\b(drill|simulation)\b/i.test(candidate) && /\bno action\b/i.test(candidate));
      if (candidate && candidate.toLowerCase().includes(preview.town.toLowerCase()) && safeDrill) english = candidate;
      agentStage("draft", "done", proposal.source);
    } else {
      agentStage("draft", "done", "Officer-written English");
    }
    if (english !== $("message").value.trim()) noteEnglishChange();
    $("message").value = english;
    agentStage("translate", "active", "Requesting Sinhala and Tamil");
    $("draft-source").textContent = "Translating the English message…";
    $("agent-flow-status").textContent = "Preparing language drafts…";
    const result = await request("/api/alerts/translate", { warning_id: id, message: english });
    if (version !== previewVersion) return;
    const sources = new Set();
    for (const language of broadcastLanguages.slice(1)) {
      const modelText = proposal?.english.trim() === english ? proposal[language.key] : "";
      const value = result[language.key] || modelText;
      if (!value || !language.script.test(value)) continue;
      $(language.id).value = value;
      staleTranslations.delete(language.key);
      sources.add(result.sources?.[language.key] || proposal.source);
    }
    const complete = broadcastLanguages.slice(1).every(language =>
      language.script.test($(language.id).value) && !staleTranslations.has(language.key));
    agentStage("translate", complete ? "done" : "action", [...sources].join(" · ") || "Enter missing translations");
    $("draft-source").textContent = complete ? "Review the English, Sinhala and Tamil drafts before sending."
      : "Enter or update any missing translations before sending.";
    $("agent-flow-status").textContent = complete ? "Language drafts ready for review." : "The broadcast needs more translation or review.";
  } catch (error) {
    if (version !== previewVersion) return;
    agentStage("translate", "error", "Translation unavailable");
    $("draft-source").textContent = "Translation unavailable. Enter Sinhala and Tamil directly to continue.";
    $("agent-flow-status").textContent = "The broadcast is open for manual editing.";
  } finally {
    if (version === previewVersion) {
      drafting = false;
      syncBroadcast();
    }
  }
};

$("broadcast").onclick = async () => {
  if ($("broadcast").disabled || !broadcastPreview) return;
  const title = $("message-title").value.trim();
  const message = $("message").value.trim();
  const translations = Object.fromEntries(broadcastLanguages.slice(1).map(language => [language.key, $(language.id).value.trim()]));
  busy = true;
  const id = currentWarning;
  syncBroadcast();
  agentStage("review", "done", "Officer approved all three languages");
  agentStage("delivery", "active", `Queuing the alert for ${broadcastPreview.town}`);
  $("agent-flow-status").textContent = "Recording the town broadcast…";
  try {
    const result = await request("/api/alerts/dispatch", { warning_id: id, title, message, translations });
    const receipt = `Alert #${result.alert_id} ${result.duplicate ? "already recorded" : "queued"} for ${result.recipient_count} ${result.recipient_count === 1 ? "recipient" : "recipients"}.`;
    notice(receipt);
    agentStage("delivery", "done", receipt);
    $("agent-flow-status").textContent = receipt;
    if (id === currentWarning) { $("warning").value = ""; await selectWarning({ keepReceipt: true }); }
    await refresh();
  } catch (error) {
    notice(error.message, true);
    agentStage("delivery", "error", "Broadcast could not be confirmed");
    $("agent-flow-status").textContent = error.message;
  } finally {
    busy = false;
    syncBroadcast();
  }
};

$("gauge").onclick = async () => {
  const id = currentDevice;
  currentGauge = id;
  $("gauge").disabled = true;
  $("gauge-result").textContent = "Analyzing demo gauge…";
  try {
    const item = await request("/api/devices/" + id + "/gauge-analysis", {});
    if (id === currentDevice) $("gauge-result").textContent = item.source + " · " +
      (item.visible_waterline_cm == null ? "No readable waterline." : item.visible_waterline_cm + " cm.") +
      " " + item.observation + " Confidence: " + item.confidence + ".";
  } catch (error) {
    if (id === currentDevice) $("gauge-result").textContent = error.message;
  } finally { if (id === currentGauge) $("gauge").disabled = false; }
};

$("briefing").onclick = async () => {
  const id = currentDevice;
  if (!id) return;
  $("briefing").disabled = true;
  $("briefing-status").textContent = "Generating spoken briefing…";
  $("briefing-audio").hidden = true;
  try {
    const output = await request("/api/devices/" + id + "/briefing", {});
    if (id !== currentDevice) return;
    $("briefing-audio").src = "data:audio/wav;base64," + output.audio;
    $("briefing-audio").hidden = false;
    $("briefing-status").textContent = output.source + " · Test briefing";
  } catch (error) {
    if (id === currentDevice) $("briefing-status").textContent = error.message;
  } finally { $("briefing").disabled = false; }
};

function noteEnglishChange() {
  for (const language of broadcastLanguages.slice(1)) {
    if ($(language.id).value.trim()) staleTranslations.add(language.key);
  }
}

$("message").oninput = () => { noteEnglishChange(); syncBroadcast(); };
$("message-title").oninput = syncBroadcast;
for (const language of broadcastLanguages.slice(1)) {
  $(language.id).oninput = () => { staleTranslations.delete(language.key); syncBroadcast(); };
}
$("warning").onchange = selectWarning;

function drawManualTowns() {
  const select = $("manual-town"), previous = select.value;
  const towns = new Map();
  for (const node of nodes) towns.set(`${node.town}, ${node.district}`, node.device_id);
  select.replaceChildren(new Option("Select a town", ""), ...Array.from(towns, ([town, id]) => new Option(town, id)));
  if (Array.from(select.options).some(option => option.value === previous)) select.value = previous;
  else if (previous) $("manual-review").checked = false;
  syncManual();
}

const manualInputs = ["manual-town", "manual-kind", "manual-title", "manual-english", "manual-sinhala", "manual-tamil", "manual-reference"];
function syncManual() {
  const evacuation = $("manual-kind").value === "evacuation";
  $("manual-warning").dataset.kind = $("manual-kind").value;
  $("manual-authority").hidden = manualDemo || !evacuation;
  const complete = ["manual-town", "manual-title", "manual-english"].every(id => $(id).value.trim()) &&
    broadcastLanguages[1].script.test($("manual-sinhala").value) && broadcastLanguages[2].script.test($("manual-tamil").value) &&
    (manualDemo || !evacuation || $("manual-reference").value.trim());
  $("manual-send").textContent = evacuation ? (manualDemo ? "Send evacuation drill" : "Issue evacuation warning") : "Send custom warning";
  $("manual-send").disabled = manualSending || !canOperate || !complete || !$("manual-review").checked;
  for (const id of [...manualInputs, "manual-review"]) $(id).disabled = manualSending;
}
for (const id of manualInputs) $(id).oninput = () => {
  manualEvent = null;
  $("manual-review").checked = false;
  syncManual();
};
$("manual-review").onchange = syncManual;
$("manual-send").onclick = async () => {
  if ($("manual-send").disabled) return;
  manualEvent ??= crypto.randomUUID();
  manualSending = true;
  syncManual();
  $("manual-result").textContent = "Queuing the reviewed warning…";
  try {
    const result = await request("/api/alerts/manual", {
      device_id: $("manual-town").value, kind: $("manual-kind").value, event_id: manualEvent,
      title: $("manual-title").value, message: $("manual-english").value,
      translations: { sinhala: $("manual-sinhala").value, tamil: $("manual-tamil").value },
      authority_reference: $("manual-authority").hidden ? "" : $("manual-reference").value,
    });
    $("manual-result").textContent = `Alert #${result.alert_id} ${result.duplicate ? "already recorded" : "queued"} for ${result.recipient_count} registered recipient(s).`;
    $("manual-review").checked = false;
  } catch (error) { $("manual-result").textContent = error.message; }
  finally { manualSending = false; syncManual(); }
};
function openOfficerSignIn(error = "") {
  const google = officerAuth === "google";
  $("connect-form").hidden = google;
  $("google-sign-in").hidden = !google;
  $("connect-error").textContent = error;
  $("backend").value = backend;
  if (google) $("google-sign-in-hint").textContent = googleDemoAccess ? "Use your Google account to open the full test console."
    : "Use the Google account approved for officer access.";
  if (google && window.floodsentinel) {
    $("google-sign-in-hint").textContent = "Open the hosted console in your browser to sign in with Google.";
    $("google-sign-in-button").textContent = "Open console in browser";
  }
  if (!$("connection-dialog").open) $("connection-dialog").showModal();
}
$("settings").onclick = () => openOfficerSignIn();
$("cancel").onclick = () => $("connection-dialog").close();
$("google-cancel").onclick = () => $("connection-dialog").close();
$("google-sign-in-button").onclick = async () => {
  const reports = location.hash === "#reports";
  if (window.floodsentinel) {
    try { await window.floodsentinel.openOfficerConsole(reports); }
    catch { $("connect-error").textContent = "The browser could not be opened."; }
  } else {
    location.assign("/api/auth/google/start?page=" + (reports ? "reports" : "operations"));
  }
};
$("officer-signout").onclick = async () => {
  try {
    await request("/api/auth/signout", {});
    location.reload();
  } catch (error) {
    if (error.status === 401) location.reload();
    else notice(error.message, true);
  }
};
$("filter-flood").onchange = paintMap;
$("filter-landslide").onchange = paintMap;
$("map-mode").onchange = event => setMap(event.target.value);
$("map-zoom").onclick = () => {
  zoom = !zoom;
  $("map-zoom").textContent = zoom ? "Whole island" : "Pilot area";
  if (mapMode === "terrain") tellMap("terrain-view", { view: zoom ? "pilot" : "island" });
  paintMap();
};
$("map-tilt").onclick = () => {
  flatMap = !flatMap;
  $("map-tilt").setAttribute("aria-pressed", String(!flatMap));
  tellMap("terrain-pitch", { flat: flatMap });
};
new ResizeObserver(() => paintMap()).observe($("map"));
setInterval(refresh, 1800);
async function launchConsole() {
  const loader = $("preloader");
  loader.hidden = false;
  loader.showModal();
  const deadline = setTimeout(() => loader.close(), 3800);
  try {
    if (window.floodsentinel) await window.floodsentinel.connect(backend, "floodsentinel-demo");
    const result = await request("/api/health");
    officerAuth = result.officer_auth || "key";
    googleDemoAccess = result.google_demo_access === true;
    if (officerAuth === "google") {
      loader.close();
      const callback = new URL(location.href);
      const failure = callback.searchParams.get("sign_in");
      if (failure) {
        callback.searchParams.delete("sign_in");
        history.replaceState(null, "", callback);
      }
      if (!window.floodsentinel && !failure) {
        try {
          await connect(backend, "");
          return;
        } catch (error) {
          if (error.status !== 401) throw error;
        }
      }
      const messages = { denied: "This Google account has no officer access.", expired: "This sign-in attempt expired. Try again.",
        provider: "Google sign-in could not be completed. Try again.", cancelled: "Google sign-in was cancelled." };
      openOfficerSignIn(Object.hasOwn(messages, failure) ? messages[failure] : "");
    } else if (result.hosted) {
      loader.close();
      openOfficerSignIn();
    } else if (result.mode === "demo" && !$("connection-dialog").open && !connected) {
      await connect(backend, "floodsentinel-demo");
    }
  } catch {
    // The Connection control remains available if automatic connection fails.
  } finally {
    clearTimeout(deadline);
    loader.close();
    loader.hidden = true;
  }
}
launchConsole();
