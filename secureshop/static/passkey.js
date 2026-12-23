// WebAuthn helpers and the home-location button.
(() => {
  const token = document.querySelector('meta[name="csrf-token"]').content;
  const decode = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const encode = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const post = async (url, body) => {
    const r = await fetch(url, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": token }, body: JSON.stringify(body || {}) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || "Request failed.");
    return data;
  };
  const show = (e) => { document.getElementById("passkey-error").textContent = e.message; };

  document.getElementById("passkey-add")?.addEventListener("click", async () => {
    try {
      const o = await post("/security/passkey/options", { password: document.getElementById("passkey-password").value });
      o.challenge = decode(o.challenge);
      o.user.id = decode(o.user.id);
      (o.excludeCredentials || []).forEach((c) => { c.id = decode(c.id); });
      const c = await navigator.credentials.create({ publicKey: o });
      await post("/security/passkey/register", { id: c.id, rawId: encode(c.rawId), type: c.type,
        response: { attestationObject: encode(c.response.attestationObject), clientDataJSON: encode(c.response.clientDataJSON) } });
      location.reload();
    } catch (e) { show(e); }
  });

  document.getElementById("passkey-login")?.addEventListener("click", async () => {
    try {
      const o = await post("/login2/passkey/options");
      o.challenge = decode(o.challenge);
      (o.allowCredentials || []).forEach((c) => { c.id = decode(c.id); });
      const c = await navigator.credentials.get({ publicKey: o });
      const done = await post("/login2/passkey", { id: c.id, rawId: encode(c.rawId), type: c.type,
        response: { authenticatorData: encode(c.response.authenticatorData), clientDataJSON: encode(c.response.clientDataJSON),
                    signature: encode(c.response.signature),
                    userHandle: c.response.userHandle ? encode(c.response.userHandle) : null } });
      location.assign(done.redirect);
    } catch (e) { show(e); }
  });

  document.getElementById("home-save")?.addEventListener("click", () => {
    const form = document.getElementById("home-form");
    if (!form.reportValidity()) return;
    navigator.geolocation.getCurrentPosition((p) => {
      form.elements.lat.value = p.coords.latitude;
      form.elements.lng.value = p.coords.longitude;
      form.submit();
    }, () => alert("The browser did not share your location."));
  });
})();
