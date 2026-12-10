(() => {
  const outline = [
    [9.84,80.04],[9.77,80.25],[9.63,80.40],[9.52,80.50],[9.64,80.65],[9.56,80.83],
    [9.28,80.83],[9.02,81.04],[8.68,81.21],[8.50,81.20],[8.24,81.42],[7.96,81.58],
    [7.67,81.72],[7.35,81.84],[7.07,81.87],[6.77,81.80],[6.45,81.67],[6.28,81.35],
    [6.08,81.17],[5.92,80.60],[6.00,80.21],[6.12,80.09],[6.44,79.99],[6.70,79.90],
    [7.07,79.86],[7.41,79.81],[7.67,79.77],[8.14,79.72],[8.41,79.81],[8.76,79.91],
    [9.04,79.94],[9.35,80.13],[9.58,80.29],[9.68,80.10],[9.63,79.89],[9.76,79.94],
  ];
  const labels = [[6.88,79.86,"Colombo"], [7.34,80.66,"Kandy"], [8.34,80.38,"Anuradhapura"], [9.69,80.04,"Jaffna"]];

  window.drawAtlas = (canvas, zoom) => {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    const density = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = width * density;
    canvas.height = height * density;
    const ctx = canvas.getContext("2d");
    ctx.scale(density, density);
    const center = zoom ? [7.17,80.24] : [7.92,80.63];
    const scale = zoom ? Math.min(height / .8, width / 1.06) : Math.min(height / 4.45, width / 3.0);
    const point = (lat, lng) => [width / 2 + (lng - center[1]) * scale, height / 2 - (lat - center[0]) * scale];
    const sea = ctx.createLinearGradient(0, 0, width, height);
    sea.addColorStop(0, "#12263c");
    sea.addColorStop(1, "#1d3853");
    ctx.fillStyle = sea;
    ctx.fillRect(0, 0, width, height);
    ctx.strokeStyle = "#29425a";
    for (let x = 14; x < width; x += 35) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, height); ctx.stroke();
    }
    for (let y = 14; y < height; y += 35) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke();
    }
    ctx.beginPath();
    outline.forEach(([lat, lng], index) => ctx[index ? "lineTo" : "moveTo"](...point(lat, lng)));
    ctx.closePath();
    const land = ctx.createLinearGradient(width / 3, 0, 2 * width / 3, height);
    land.addColorStop(0, "#3d6177");
    land.addColorStop(1, "#2c4a62");
    ctx.fillStyle = land;
    ctx.fill();
    ctx.strokeStyle = "#80a9c6";
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.save();
    ctx.clip();
    const grid = zoom ? .10 : .50;
    ctx.setLineDash([3, 5]);
    ctx.strokeStyle = "#587e96";
    ctx.lineWidth = .65;
    for (let lat = 6; lat < 10; lat += grid) {
      ctx.beginPath(); ctx.moveTo(...point(lat, 79.4)); ctx.lineTo(...point(lat, 82.1)); ctx.stroke();
    }
    for (let lng = 79.6; lng < 82.2; lng += grid) {
      ctx.beginPath(); ctx.moveTo(...point(5.9, lng)); ctx.lineTo(...point(10, lng)); ctx.stroke();
    }
    ctx.restore();
    ctx.font = '11px "Segoe UI", sans-serif';
    ctx.fillStyle = "#d5e5f0";
    for (const [lat, lng, name] of labels) {
      const [x, y] = point(lat, lng);
      ctx.fillRect(x, y, 2, 2);
      ctx.fillText(name, x + 6, y + 12);
    }
    ctx.fillStyle = "#b3c9de";
    ctx.font = "10px Consolas, monospace";
    ctx.fillText("N ↑   •   SCHEMATIC", 13, height - 13);
    return { point, ctx };
  };
})();
