(() => {
  const panel = $("technology"), refreshButton = $("technology-refresh");
  const chart = $("technology-chart"), statusText = $("technology-sync");
  const legend = {
    working: "Working", ready: "Ready", checking: "Checking", pending: "Not checked",
    configured: "Configured", limited: "Limited", offline: "Unavailable",
  };
  const time = new Intl.DateTimeFormat("en-LK", { timeStyle: "medium", timeZone: "Asia/Colombo" });
  const rows = new Map();
  const observed = new Map();
  let integrationGroup;
  let revision = 0, timer;

  function update(id, state, detail) {
    const { badge, description } = rows.get(id);
    badge.dataset.state = state;
    badge.textContent = legend[state];
    description.textContent = detail;
  }

  const groups = [
    ["Pilot infrastructure", [
      ["api", "FastAPI", "pending", "Officer connection and backend response"],
      ["db", "SQLite", "pending", "Read access to the sensor database"],
      ["terrain", "MapLibre 3D", "pending", "Open Operations to check terrain rendering"],
      ["basemap", "OpenFreeMap", "pending", "Open Operations to check the street map"],
    ]],
    ["Reporting", [
      ["analysis", "Report analysis", "ready", "Generate a report to verify the rule-based workflow"],
      ["charts", "Google Charts", "pending", "Tests a sample chart in this browser"],
      ["sheets", "Google Sheets CSV", "ready", "Export a report to verify CSV generation"],
      ["print", "Print / PDF", "ready", "Available through the browser print dialog"],
    ]],
    ["Configured integrations", [
      ["gemini", "Gemini API", "pending", "Structured advisory drafts"],
      ["vertex", "Vertex AI", "pending", "Google Cloud model provider"],
      ["gemini_live", "Gemini Live", "pending", "Spoken drill briefings"],
      ["gemma", "Gemma", "pending", "Advisory draft model"],
      ["adk", "Google ADK", "pending", "Structured advisory workflow"],
      ["firebase", "Firebase Messaging", "pending", "Push delivery to Android"],
      ["maps", "Google Maps", "pending", "Alternate map provider"],
    ]],
  ];

  for (const [title, services] of groups) {
    const group = element("div", undefined, "technology-group");
    const list = element("ul");
    group.append(element("h3", title), list);
    for (const [id, name, state, detail] of services) {
      const row = element("li");
      const body = element("div");
      const description = element("small");
      const badge = element("span", undefined, "technology-badge");
      row.dataset.service = id;
      body.append(element("strong", name), description);
      row.append(body, badge);
      list.append(row);
      rows.set(id, { row, badge, description });
      update(id, state, detail);
    }
    if (title === "Configured integrations") {
      integrationGroup = group;
      group.hidden = true;
      for (const [id] of services) rows.get(id).row.hidden = true;
    }
    $("technology-groups").append(group);
  }
  const integrations = groups[2][1];

  function updateIntegrationVisibility() {
    integrationGroup.hidden = integrations.every(([id]) => rows.get(id).row.hidden);
  }

  function observeIntegration(id, state, detail) {
    observed.set(id, { state, detail });
    rows.get(id).row.hidden = false;
    update(id, state, detail);
    updateIntegrationVisibility();
  }

  function verifyChart(check) {
    clearTimeout(timer);
    update("charts", "checking", "Rendering a sample chart");
    chart.src = `${backend}/host/report-chart.html?check=${check}#status-${check}`;
    timer = setTimeout(() => {
      update("charts", "limited", "Chart check timed out · built-in report chart available");
    }, 11000);
  }

  async function checkServices() {
    if (!connected || refreshButton.disabled) return;
    const check = ++revision;
    refreshButton.disabled = true;
    statusText.textContent = "Checking backend, database and chart…";
    update("api", "checking", "Requesting the officer status endpoint");
    update("db", "checking", "Reading the sensor inventory");
    verifyChart(check);
    try {
      const started = performance.now();
      const result = await request("/api/host/technology");
      if (check !== revision) return;
      update("api", "working", `Officer response in ${Math.round(performance.now() - started)} ms`);
      update("db", result.sensor_count == null ? "offline" : "working",
        result.sensor_count == null ? "Sensor inventory could not be read"
          : `${result.sensor_count} ${result.mode === "demo" ? "pilot " : ""}sensor records readable`);
      for (const [id, , , detail] of integrations) {
        const enabled = result.google[id];
        rows.get(id).row.hidden = !enabled;
        if (!enabled) continue;
        const evidence = observed.get(id);
        update(id, evidence?.state || "configured", evidence?.detail || `${detail} · awaiting a functional check`);
      }
      updateIntegrationVisibility();
      statusText.textContent = `Backend checked at ${time.format(Date.now())} SLST`;
    } catch {
      if (check !== revision) return;
      update("api", "offline", "Officer status endpoint did not respond");
      update("db", "pending", "Waiting for a backend response");
      statusText.textContent = "Backend check failed. You can try again.";
    } finally {
      if (check === revision) refreshButton.disabled = !connected;
    }
  }

  window.addEventListener("message", event => {
    const data = event.data;
    if (event.origin !== "null" || event.source !== chart.contentWindow || data?.run !== `status-${revision}`) return;
    if (data.type === "chart-mount") {
      chart.contentWindow.postMessage({ type: "report-counts", counts: [["Sample", 1]] }, "*");
    } else if (data.type === "chart-drawn" || data.type === "chart-unavailable") {
      clearTimeout(timer);
      if (data.type === "chart-drawn") update("charts", "working", "Sample chart rendered in this browser");
      else update("charts", "limited", "Google Charts failed to load · built-in report chart available");
    }
  });

  refreshButton.onclick = checkServices;
  $("technology-jump").onclick = () => {
    panel.focus({ preventScroll: true });
    panel.scrollIntoView({ block: "start" });
  };
  window.addEventListener("officer-connected", () => {
    revision++;
    clearTimeout(timer);
    observed.clear();
    for (const [id] of integrations) rows.get(id).row.hidden = true;
    updateIntegrationVisibility();
    for (const [, services] of groups) {
      for (const [id, , state, detail] of services) update(id, state, detail);
    }
    refreshButton.disabled = false;
    if (location.hash === "#reports") checkServices();
  });
  window.addEventListener("hashchange", () => {
    if (location.hash === "#reports") checkServices();
  });
  window.addEventListener("report-completed", () => update("analysis", "working", "Report generated from stored sensor evidence"));
  window.addEventListener("report-csv-created", () => update("sheets", "working", "CSV generated here for import into Google Sheets"));
  window.addEventListener("advisory-observed", ({ detail }) => {
    const source = detail.source;
    if (source.startsWith("Google ADK · ")) observeIntegration("adk", "working", "Advisory draft returned through Google ADK");
    if (source.startsWith("Gemma · ") || source.startsWith("Google ADK · Gemma · ")) {
      observeIntegration("gemma", "working", "Gemma returned an advisory draft");
    }
  });
  window.addEventListener("map-observed", ({ detail }) => {
    if (detail.mode === "terrain") {
      update("terrain", detail.rendered ? "working" : "limited", detail.rendered ? "3D terrain rendered in Operations" : "Operations switched to the schematic map");
      update("basemap", !detail.rendered ? "pending" : detail.basemap ? "working" : "limited",
        !detail.rendered ? "Terrain view could not render" : detail.basemap ? "Street tiles loaded in Operations" : "Operations used the bundled coastline");
    } else if (detail.mode === "google") {
      observeIntegration("maps", detail.rendered ? "working" : "limited",
        detail.rendered ? "Google Maps rendered in Operations" : "Google Maps did not render in Operations");
    }
  });
})();
