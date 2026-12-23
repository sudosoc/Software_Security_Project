// Sends typing rhythm (timings only, never the keys) and, if allowed, the location.
(() => {
  const password = document.getElementById("password");
  const form = password.form;
  const downs = [], dwells = [], pressed = new Map();
  password.addEventListener("keydown", (e) => {
    if (e.key.length !== 1 || e.repeat) return;
    pressed.set(e.code, e.timeStamp);
    downs.push(e.timeStamp);
  });
  password.addEventListener("keyup", (e) => {
    if (pressed.has(e.code)) { dwells.push(e.timeStamp - pressed.get(e.code)); pressed.delete(e.code); }
  });
  const mean = (a) => a.reduce((s, x) => s + x, 0) / a.length;
  form.addEventListener("submit", () => {
    if (downs.length < 6 || !dwells.length) return;
    form.elements.gap.value = mean(downs.slice(1).map((t, i) => t - downs[i])).toFixed(1);
    form.elements.dwell.value = mean(dwells).toFixed(1);
  });
  navigator.geolocation?.getCurrentPosition((p) => {
    form.elements.lat.value = p.coords.latitude;
    form.elements.lng.value = p.coords.longitude;
  }, () => {}, { timeout: 8000, maximumAge: 600000 });
})();
