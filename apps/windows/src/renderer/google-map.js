let map;
let pins = [];
let parentOrigin;
const colors = { normal: "#299d60", moderate: "#eaa627", critical: "#df453a", dry: "#889291", offline: "#687174" };

function send(message) {
  if (parentOrigin) {
    const target = parentOrigin === "null" || parentOrigin === "file://" ? "*" : parentOrigin;
    window.parent.postMessage(message, target);
  }
}

window.initMap = () => {
  map = new google.maps.Map(document.getElementById("map"), {
    center: { lat: 7.85, lng: 80.70 }, zoom: 7, mapTypeControl: false, streetViewControl: false,
    fullscreenControl: false, gestureHandling: "greedy",
  });
  send({ type: "map-ready" });
};
window.gm_authFailure = () => send({ type: "map-failed" });

window.addEventListener("message", ({ source, data, origin }) => {
  if (source !== window.parent || ![location.origin, "null", "file://"].includes(origin) ||
      data?.type !== "atlas-nodes" || !Array.isArray(data.nodes)) return;
  parentOrigin = origin;
  if (!map) return;
  send({ type: "map-ready" });
  pins.forEach(pin => pin.setMap(null));
  pins = data.nodes.map(node => {
    const pin = new google.maps.Marker({
      map, position: { lat: node.latitude, lng: node.longitude }, title: node.name,
      icon: {
        path: google.maps.SymbolPath.CIRCLE, fillColor: colors[node.status], fillOpacity: 1,
        strokeWeight: node.selected ? 3 : 2, strokeColor: "#ffffff", scale: node.selected ? 10 : 7,
      },
    });
    pin.addListener("click", () => send({ type: "map-node", deviceId: node.device_id }));
    return pin;
  });
});
