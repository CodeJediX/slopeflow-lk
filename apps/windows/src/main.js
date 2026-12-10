const { app, BrowserWindow, ipcMain, shell } = require("electron");
const path = require("node:path");

const paths = /^\/api\/(health|devices(?:\/[A-Za-z0-9_-]+\/(?:telemetry|snapshot|gauge-analysis|briefing))?|host\/(?:config|technology|report\?scope=(?:full|flood|landslide|quality)&days=(?:1|7|30))|warnings|alerts\/(?:preview|draft|dispatch)|sim\/(?:apply|connectivity))$/;
const sessions = new Map();

function backendOrigin(value) {
  const url = new URL(value);
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new Error("Enter only the backend origin");
  }
  if (url.protocol !== "https:" && !(url.protocol === "http:" && ["127.0.0.1", "localhost"].includes(url.hostname))) {
    throw new Error("Use HTTPS or a local Windows demo backend");
  }
  return url.origin;
}

ipcMain.handle("floodsentinel:connect", (event, { base, key }) => {
  const origin = backendOrigin(base);
  if (typeof key !== "string" || !key || key.length > 1024) throw new Error("Enter the officer key");
  sessions.set(event.sender.id, { origin, key });
  return origin;
});

ipcMain.handle("floodsentinel:officer-console", (event, reports) => {
  const connection = sessions.get(event.sender.id);
  if (!connection) throw new Error("No officer console selected");
  return shell.openExternal(connection.origin + "/host/" + (reports === true ? "#reports" : ""));
});

ipcMain.handle("floodsentinel:request", async (event, { route, method, payload }) => {
  const connection = sessions.get(event.sender.id);
  if (!connection || !paths.test(route) || !["GET", "POST"].includes(method)) {
    throw new Error("This request is unavailable");
  }
  const response = await fetch(connection.origin + route, {
    method, redirect: "error", signal: AbortSignal.timeout(30000),
    headers: { Authorization: `Bearer ${connection.key}`, "Content-Type": "application/json" },
    body: method === "POST" ? JSON.stringify(payload) : undefined,
  });
  if (route.endsWith("/snapshot") && response.ok) {
    const bytes = Buffer.from(await response.arrayBuffer());
    return { ok: true, data: "data:image/jpeg;base64," + bytes.toString("base64") };
  }
  return { ok: response.ok, data: await response.json() };
});

function launch() {
  const win = new BrowserWindow({
    width: 1440, height: 980, minWidth: 740, minHeight: 590,
    title: "SlopeFlow LK · Operations",
    backgroundColor: "#0c1524",
    icon: path.join(__dirname, "renderer", "assets", "slopeflow.ico"),
    webPreferences: { preload: path.join(__dirname, "preload.js"), sandbox: true, contextIsolation: true },
  });
  const id = win.webContents.id;
  win.removeMenu();
  win.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  win.webContents.on("will-navigate", event => event.preventDefault());
  win.on("closed", () => sessions.delete(id));
  win.loadFile(path.join(__dirname, "renderer", "index.html"));
}

app.whenReady().then(launch);
app.on("window-all-closed", () => app.quit());
