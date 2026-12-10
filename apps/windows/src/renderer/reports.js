(() => {
  const head = $("reports-heading"), output = $("report-output"), chart = $("report-chart");
  const form = $("report-form"), trace = [...$("report-trace").children];
  const date = new Intl.DateTimeFormat("en-LK", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Colombo" });
  const names = { full: "Full hazard report", flood: "Flood analysis", landslide: "Landslide analysis", quality: "Data quality" };
  const readingTime = value => value == null ? "—" : date.format(value * 1000);
  const format = (value, unit) => value == null ? "—" : new Intl.NumberFormat("en-LK", { maximumFractionDigits: 1 }).format(value) + unit;
  const percent = value => format(value, "%");
  const stepNames = ["Collect records", "Check evidence", "Build the report"];
  let run = 0, exportData, chartCounts;

  function navigate(moveFocus) {
    const open = location.hash === "#reports";
    $("top").hidden = open;
    $("reports").hidden = !open;
    $("reports-link").toggleAttribute("hidden", open);
    document.body.classList.toggle("reports-open", open);
    $("report-run").disabled = !connected || $("report-phase").textContent === "RUNNING";
    if (open && !connected) $("report-message").textContent = "Sign in as an officer to access reports.";
    if (open && moveFocus) head.focus({ preventScroll: true });
    if (open || (moveFocus && location.hash === "#top")) window.scrollTo(0, 0);
  }

  function mark(index, state, detail, duration) {
    const row = trace[index];
    row.dataset.state = state;
    row.querySelector("strong").textContent = stepNames[index];
    row.querySelector("small").textContent = detail;
    row.querySelector("time").textContent = duration == null ? "" : `${duration < 1 ? "<1" : Math.round(duration)} ms`;
  }

  const sentence = (count, singular, plural) => `${count} ${count === 1 ? singular : plural}`;

  function findings(report) {
    const { sensors, samples, missing, offline, reviews, states } = report;
    if (!sensors.length) return ["There are no registered sensors for this view."];
    const notes = [samples ? `${sentence(samples, "reading", "readings")} from ${sentence(sensors.length - missing, "sensor", "sensors")} in the selected period.`
      : "No readings were recorded during this period."];
    if (missing) notes.push(`No readings in this period from ${sensors.filter(row => !row.samples).map(row => row.name).join(", ")}.`);
    if (offline) notes.push(`${sentence(offline, "sensor is", "sensors are")} currently offline.`);
    if (report.scope !== "quality") {
      if (states.CRITICAL) notes.push(`${sentence(states.CRITICAL, "sensor is", "sensors are")} currently marked critical.`);
      if (reviews) notes.push(`${sentence(reviews, "warning is", "warnings are")} awaiting officer review.`);
      const peaks = [["peak_water_cm", "Highest recorded water level", " cm"],
        ["peak_tilt_deg", "Largest recorded tilt change", "°"]];
      for (const [field, label, unit] of peaks) {
        const peak = sensors.reduce((best, row) => row[field] != null && (!best || row[field] > best[field]) ? row : best, null);
        if (peak) notes.push(`${label} was ${format(peak[field], unit)} at ${peak.name}.`);
      }
    } else if (!missing && !offline) {
      notes.push("Every listed sensor reported in this period and is currently online.");
    }
    return notes;
  }

  function evidence(report) {
    const columns = ["Sensor", "Town / district", "Hazard", "Current state", "Connection", "Readings", "Last reading (SLST)"];
    if (report.scope === "full" || report.scope === "flood") columns.push("Peak water (cm)", "Peak threshold (%)", "Secondary triggers");
    if (report.scope === "full" || report.scope === "landslide") columns.push("Peak tilt (°)", "Peak moisture (%)");
    if (report.scope === "quality") columns.push("Last heartbeat (SLST)");
    const rows = report.sensors.map(row => {
      const cells = [row.name, `${row.town}, ${row.district}`, row.hazard_type === "FLOOD" ? "Flood" : "Landslide",
        row.risk_state.toLowerCase(), row.sim_status.toLowerCase(), row.samples, readingTime(row.last_sample)];
      if (report.scope === "full" || report.scope === "flood") cells.push(row.peak_water_cm, row.peak_threshold_pct,
        row.hazard_type === "FLOOD" && row.samples ? row.secondary_triggers : null);
      if (report.scope === "full" || report.scope === "landslide") cells.push(row.peak_tilt_deg, row.peak_moisture_pct);
      if (report.scope === "quality") cells.push(readingTime(row.last_heartbeat));
      return cells;
    });
    return { columns, rows };
  }

  function show(report, notes) {
    output.hidden = false;
    $("report-title").textContent = names[report.scope];
    $("report-period").textContent = `${readingTime(report.start)} – ${readingTime(report.end)} SLST`;
    $("report-source").textContent = report.simulated ? "SIMULATED PILOT" : "SENSOR NETWORK";
    $("report-findings").replaceChildren(...notes.map(note => element("li", note)));
    const stats = [["Sensors", report.sensors.length], ["Readings", report.samples], ["Without readings", report.missing],
      ["Active reviews", report.reviews], ["Manual alerts", report.manual_alerts], ["Automatic alerts", report.automatic_alerts]];
    $("report-stats").replaceChildren(...stats.map(([label, value]) => {
      const cell = element("div");
      cell.append(element("dt", label), element("dd", String(value)));
      return cell;
    }));
    exportData = evidence(report);
    const headings = element("tr");
    headings.append(...exportData.columns.map(label => {
      const th = element("th", label);
      th.scope = "col";
      return th;
    }));
    $("report-table-head").replaceChildren(headings);
    $("report-table-body").replaceChildren(...exportData.rows.map(cells => {
      const tr = element("tr");
      tr.append(...cells.map((value, index) => {
        const cell = element(index === 0 ? "th" : "td", typeof value === "number" ? format(value, "") : value ?? "—");
        if (index === 0) cell.scope = "row";
        return cell;
      }));
      return tr;
    }));
    $("report-note").textContent = (report.simulated ? "Test data. " : "") +
      "Readings and alert counts cover the selected period. Sensor states and active reviews are current at generation. Peaks are recorded observations. Alert counts show records created by the backend.";
    exportData.scope = report.scope;
    exportData.context = [names[report.scope], readingTime(report.start), readingTime(report.end), report.simulated ? "Simulated pilot" : "Sensor network"];
    chartCounts = report.sensors.map(row => [row.name, row.samples]);
    const max = Math.max(1, ...report.sensors.map(row => row.samples));
    $("report-bars").replaceChildren(...chartCounts.map(([name, count]) => {
      const row = element("div");
      const meter = element("meter");
      meter.max = max;
      meter.value = count;
      meter.setAttribute("aria-label", `${name}, ${count} readings`);
      row.append(element("span", name), meter, element("strong", String(count)));
      return row;
    }));
    chart.classList.remove("chart-ready");
    $("report-chart-source").hidden = true;
    chart.hidden = !chartCounts.length;
    if (chartCounts.length) chart.src = `${backend}/host/report-chart.html?run=${run}#${run}`;
  }

  window.addEventListener("message", event => {
    if (event.origin !== "null" || event.source !== chart.contentWindow || event.data?.run !== String(run) || !chartCounts) return;
    if (event.data.type === "chart-mount") chart.contentWindow.postMessage({ type: "report-counts", counts: chartCounts }, "*");
    if (event.data.type === "chart-drawn") {
      chart.classList.add("chart-ready");
      $("report-chart-source").hidden = false;
    }
  });

  const nextPaint = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));

  form.onsubmit = async event => {
    event.preventDefault();
    if (!connected || $("report-run").disabled) return;
    const version = ++run;
    const scope = new FormData(form).get("scope");
    const days = $("report-days").value;
    const started = performance.now();
    $("report-run").disabled = true;
    $("report-phase").textContent = "RUNNING";
    $("report-message").textContent = "Reading the selected period…";
    output.hidden = true;
    mark(0, "running", "Requesting evidence from the backend");
    mark(1, "", "Coverage gaps and recorded peaks");
    mark(2, "", "Findings, chart and evidence table");
    let stage = 0;
    try {
      const report = await request(`/api/host/report?scope=${scope}&days=${days}`);
      if (version !== run) return;
      mark(0, "done", `${report.samples} readings across ${report.sensors.length} sensors · server query`, report.collection_ms);
      stage = 1;
      mark(stage, "running", "Evaluating the selected evidence");
      await nextPaint();
      if (version !== run) return;
      const checked = performance.now();
      const notes = findings(report);
      mark(stage, "done", `${notes.length} findings · ${report.missing} sensors without readings`, performance.now() - checked);
      stage = 2;
      mark(stage, "running", "Preparing the report and exports");
      await nextPaint();
      if (version !== run) return;
      const prepared = performance.now();
      show(report, notes);
      mark(stage, "done", "Report, print layout and CSV ready", performance.now() - prepared);
      $("report-phase").textContent = "COMPLETE";
      $("report-message").textContent = `Report ready in ${Math.round(performance.now() - started)} ms.`;
      window.dispatchEvent(new Event("report-completed"));
      if (location.hash === "#reports") output.focus({ preventScroll: true });
    } catch (error) {
      if (version !== run) return;
      mark(stage, "error", "This step did not complete");
      $("report-phase").textContent = "ERROR";
      $("report-message").textContent = error.message;
    } finally {
      if (version === run) $("report-run").disabled = !connected;
    }
  };

  $("report-print").onclick = () => window.print();
  $("report-csv").onclick = () => {
    const { context, columns, rows, scope } = exportData;
    const escape = value => {
      let text = String(value ?? "");
      if (typeof value === "string" && /^[\s\uFEFF]*[=+\-@]/.test(text)) text = "'" + text;
      return '"' + text.replaceAll('"', '""') + '"';
    };
    const csv = [
      ["Report", "Period start (SLST)", "Period end (SLST)", "Source", ...columns],
      ...rows.map(row => [...context, ...row]),
    ].map(row => row.map(escape).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" }));
    const link = element("a");
    link.href = url;
    link.download = `SlopeFlow-LK-${scope}.csv`;
    link.click();
    window.dispatchEvent(new Event("report-csv-created"));
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  window.addEventListener("officer-connected", () => {
    run++;
    exportData = chartCounts = undefined;
    output.hidden = true;
    $("report-phase").textContent = "READY";
    $("report-message").textContent = "";
    trace.forEach(row => { delete row.dataset.state; row.querySelector("time").textContent = ""; });
    navigate(false);
  });
  window.addEventListener("hashchange", () => navigate(true));
  navigate(false);
})();
