const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("floodsentinel", {
  connect: (base, key) => ipcRenderer.invoke("floodsentinel:connect", { base, key }),
  request: (route, method, payload) => ipcRenderer.invoke("floodsentinel:request", { route, method, payload }),
  openOfficerConsole: reports => ipcRenderer.invoke("floodsentinel:officer-console", reports),
});
