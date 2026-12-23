// Plays the server's results as a red team / blue team exercise. All text uses textContent.
(() => {
  const $ = (id) => document.getElementById(id);
  const token = document.querySelector('meta[name="csrf-token"]').content;
  const gates = [...document.querySelectorAll(".gate")];
  let fixOn = true, run = 0, current = null, live = false;
  // Story state: nothing moves until Start or Next step is pressed.
  let info = null, running = false, finished = false, auto = false, waiting = false, nextAsked = false;
  let lastId = Number(document.body.dataset.last), liveQueue = [], liveBusy = false;

  class Stopped extends Error {}
  const speed = () => Number($("speed").value);
  const tick = async (mine) => {
    await new Promise((r) => setTimeout(r, 40));
    if (mine !== run) throw new Stopped();
  };
  // Movement between two checkpoints.
  const sleep = async (ms, mine) => {
    for (let t = 0; t < ms * 2 / speed(); t += 40) await tick(mine);
  };
  // A checkpoint: waits for "Next step", or for the reading time while playing.
  const hold = async (ms, mine) => {
    waiting = true;
    try {
      let waited = 0;
      while (waited < ms * 2 / speed()) {
        await tick(mine);
        if (nextAsked) { nextAsked = false; return; }
        if (auto) waited += 40;
      }
    } finally { if (mine === run) waiting = false; }
  };
  const buttons = () => {
    const label = finished ? "Replay" : auto ? "Pause" : running ? "Resume" : "Start";
    $("play").querySelector("span").textContent = label;
    $("play").querySelector("use").setAttribute("href", finished ? "#i-restart" : auto ? "#i-pause" : "#i-play");
    $("play").disabled = !info || live;
    $("next").disabled = !info || live || finished;
    $("replay").disabled = !info || live;
  };
  const icon = (name) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    svg.setAttribute("class", "ico");
    use.setAttribute("href", `#i-${name}`);
    svg.append(use);
    return svg;
  };
  const line = (id, text, cls) => {
    const li = document.createElement("li");
    li.textContent = text;
    if (cls) li.className = cls;
    $(id).append(li);
    $(id).scrollTop = $(id).scrollHeight;
  };
  const team = (who) => {
    $("red-card").classList.toggle("active", who === "red");
    $("blue-card").classList.toggle("active", who === "blue");
  };
  const say = (text) => { $("say").textContent = text; };
  const bump = (id) => { $(id).textContent = Number($(id).textContent) + 1; };
  const clearMap = () => {
    document.querySelectorAll(".node").forEach((n) => n.classList.remove("pass", "here", "stop", "clean", "missing", "hacked"));
    $("stamp").hidden = true;
    $("packet").hidden = true;
  };
  const move = (node, instant) => {
    const p = $("packet");
    p.style.transitionDuration = instant ? "0s" : `${1 / Number($("speed").value)}s`;
    p.style.left = `${node.offsetLeft + node.offsetWidth / 2}px`;
    node.scrollIntoView({ block: "nearest", inline: "nearest" });
  };
  const stamp = (text, cls) => {
    const s = $("stamp");
    s.textContent = text; s.className = cls; s.hidden = false;
  };

  async function playStep(step, info, index, total, mine) {
    const exposed = !fixOn && !step.live;
    clearMap();
    $("counter").textContent = step.live ? "LIVE" : `STEP ${index} / ${total}`;
    team("red");
    $("red-state").textContent = "Attacking";
    $("blue-state").textContent = "Monitoring";
    line("red-log", step.action);
    line("red-log", step.request, "dim");
    say(`Red team: ${step.action}.`);
    $("packet").hidden = false;
    move($("n-attacker"), true);
    await sleep(700, mine);
    move($("n-server"));
    say(`The request leaves the attacker and reaches the web server: ${step.request}`);
    await sleep(600, mine);
    for (let i = 0; i < step.layer; i += 1) {
      move(gates[i]);
      gates[i].classList.add("here");
      say(`${gates[i].querySelector("b").textContent}: ${gates[i].dataset.q} Nothing to stop here.`);
      await sleep(300, mine);
      gates[i].classList.replace("here", "pass");
    }
    const gate = gates[step.layer];
    const name = gate.querySelector("b").textContent;
    move(gate);
    gate.classList.add("here");
    team("blue");
    $("blue-state").textContent = "Inspecting";
    say(`Red team: ${step.action}. ${name} asks: ${gate.dataset.q}`);
    await hold(1900, mine);
    gate.classList.remove("here");

    const outcome = exposed && step.outcome !== "allowed" ? "breach" : step.outcome;
    if (outcome === "blocked" || outcome === "neutralised") {
      gate.classList.add(outcome === "blocked" ? "stop" : "clean");
      stamp(outcome === "blocked" ? "BLOCKED" : "NEUTRALISED", outcome);
      line("blue-log", `${name}: ${step.detail}`, outcome === "blocked" ? "hit" : "warn");
      say(`Blue team wins this one. ${step.detail}.`);
      bump("s-blue");
    } else {
      if (outcome === "breach") {
        gate.classList.add("missing");
        say(exposed ? `The fix is removed (simulation): nobody asks that question, so the request goes through.`
                    : `The defence failed: ${step.detail}`);
        await sleep(900, mine);
      }
      for (let i = step.layer + 1; i < gates.length; i += 1) gates[i].classList.add("pass");
      move($("n-data"));
      await sleep(500, mine);
      if (outcome === "breach") {
        $("n-data").classList.add("hacked");
        stamp("BREACHED", "breach");
        const damage = info ? info.unfixed[(index - 1) % info.unfixed.length] : step.detail;
        line("red-log", `Success: ${damage}`, "lost");
        line("blue-log", "Nothing stopped it. No alert raised.", "lost");
        say(`Red team gets through. Consequence: ${damage}.`);
        bump("s-red");
      } else {
        stamp(outcome === "info" ? "NOTED" : "ALLOWED", outcome);
        line("blue-log", step.detail, "dim");
        say(`${step.detail}.`);
      }
    }
    await hold(2200, mine);
    return outcome;
  }

  const fill = (id, items) => {
    $(id).replaceChildren(...items.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
  };
  const reset = (keepScore) => {
    run += 1; liveQueue = []; liveBusy = false;
    running = false; finished = false; auto = false; waiting = false; nextAsked = false;
    $("red-log").replaceChildren(); $("blue-log").replaceChildren();
    $("red-state").textContent = "Waiting"; $("blue-state").textContent = "Monitoring";
    if (!keepScore) { $("s-red").textContent = 0; $("s-blue").textContent = 0; }
    clearMap(); team(null); buttons();
    return run;
  };
  const setLive = (value) => { live = value; $("live").classList.toggle("on", live); };
  const scenarios = [...document.querySelectorAll(".scenario")];

  const ready = () => {
    $("counter").textContent = "READY";
    $("red-goal").textContent = `Goal: ${info.goal}`;
    say(`${info.name}. Press Start to watch it all, or Next step to go one move at a time.`);
    buttons();
  };

  // Choosing an attack only loads it.
  async function select(key, keepScore) {
    setLive(false);
    info = null;
    const mine = reset(keepScore);
    current = key;
    scenarios.forEach((b) => b.classList.toggle("on", b.dataset.key === key));
    $("pick").value = key;
    say("Preparing a temporary copy of the shop...");
    const reply = await fetch(`/admin/arena/run/${key}`, { method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": token } });
    const data = await reply.json().catch(() => ({ error: "Request failed. Reload the page." }));
    if (mine !== run) throw new Stopped();
    if (!reply.ok) { say(data.error || "Request failed."); return false; }
    info = data;
    $("debrief").hidden = false;
    $("d-what").textContent = info.what;
    $("d-tags").replaceChildren(...info.tags.map((text) => {
      const chip = document.createElement("span");
      chip.textContent = text;
      return chip;
    }));
    $("d-sev").textContent = info.severity;
    fill("d-unfixed", info.unfixed);
    fill("d-fixed", info.fixed);
    $("d-file").textContent = info.file;
    $("d-code").textContent = info.code;
    ready();
    return true;
  }

  async function story(mine) {
    running = true;
    buttons();
    const results = [];
    for (let i = 0; i < info.steps.length; i += 1) {
      results.push(await playStep(info.steps[i], info, i + 1, info.steps.length, mine));
    }
    team(null);
    running = false; finished = true; auto = false;
    const lost = results.includes("breach");
    const button = scenarios.find((b) => b.dataset.key === current);
    button.classList.remove("done", "lost");
    button.classList.add(lost ? "lost" : "done");
    button.querySelector("i").replaceChildren(icon(lost ? "no" : "ok"));
    $("counter").textContent = "RESULT";
    $("red-state").textContent = lost ? "Got in" : "Stopped";
    $("blue-state").textContent = lost ? "Breach to clean up" : "Held the line";
    say(lost ? (fixOn ? "A real defence failed. Check the Blue team log." : "Without the fix the attack succeeds. Switch to 'With the fix' and run it again.")
             : "Every attempt was stopped or made harmless. The code that did it is shown below.");
    buttons();
  }

  const guard = (promise) => promise.catch((e) => { if (!(e instanceof Stopped)) say("Something went wrong. Reload the page."); });

  const restart = () => { if (info && !live) { reset(false); ready(); } };
  const startOrPause = () => {
    if (!info || live) return;
    if (auto) { auto = false; buttons(); return; }
    if (finished) restart();
    auto = true;
    if (running) buttons();
    else guard(story(run));
  };
  const next = () => {
    if (!info || live || finished) return;
    auto = false;
    if (!running) guard(story(run));
    else { if (waiting) nextAsked = true; buttons(); }
  };

  async function runAll() {
    let playing = true;
    for (const [i, b] of scenarios.entries()) {
      if (!(await select(b.dataset.key, i > 0))) return;
      auto = playing;
      await story(run);
      playing = true;
    }
    say(`Exercise complete. Red ${$("s-red").textContent}, Blue ${$("s-blue").textContent}.`);
  }

  async function drainLive() {
    if (liveBusy) return;
    liveBusy = true;
    auto = true;
    const mine = run;
    try {
      while (live && liveQueue.length) await playStep(liveQueue.shift(), null, 1, 1, mine);
    } catch (e) { if (!(e instanceof Stopped)) throw e; }
    if (mine === run) liveBusy = false;
  }
  async function poll() {
    if (live) {
      const reply = await fetch(`/admin/arena/events?after=${lastId}`, { credentials: "same-origin" }).catch(() => null);
      const events = reply && reply.ok && !reply.redirected ? await reply.json() : [];
      events.forEach((e) => { if (e.id > lastId) { lastId = e.id; liveQueue.push({ ...e, live: true }); } });
      drainLive();
    }
    setTimeout(poll, 1500);
  }

  const mode = (on) => {
    fixOn = on;
    $("m-on").classList.toggle("on", on);
    $("m-off").classList.toggle("on", !on);
    restart();
  };
  const present = (on) => {
    document.body.classList.toggle("present", on);
    $("present").classList.toggle("on", on);
    $("present").setAttribute("aria-pressed", String(on));
    if (on) document.documentElement.requestFullscreen?.().catch(() => {});
    else if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  };
  const choose = (key) => { if (key) guard(select(key, false)); };
  const neighbour = (by) => {
    const i = scenarios.findIndex((b) => b.dataset.key === current);
    choose(scenarios[(i < 0 ? 0 : i + by + scenarios.length) % scenarios.length].dataset.key);
  };

  $("m-on").addEventListener("click", () => mode(true));
  $("m-off").addEventListener("click", () => mode(false));
  $("play").addEventListener("click", startOrPause);
  $("next").addEventListener("click", next);
  $("replay").addEventListener("click", restart);
  $("present").addEventListener("click", () => present(!document.body.classList.contains("present")));
  document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) present(false); });
  scenarios.forEach((b) => b.addEventListener("click", () => choose(b.dataset.key)));
  $("pick").addEventListener("change", () => { choose($("pick").value); $("pick").blur(); });
  $("all").addEventListener("click", () => guard(runAll()));
  $("live").addEventListener("click", () => {
    const on = !live;
    info = null; current = null;
    reset(false); setLive(on); buttons();
    $("debrief").hidden = true;
    scenarios.forEach((b) => b.classList.remove("on"));
    $("pick").value = "";
    $("red-goal").textContent = on ? "Real visitors of the shop." : "Pick a scenario on the left.";
    $("counter").textContent = on ? "LIVE" : "Ready";
    say(on ? "Live: real events from the security log. Try a wrong password from another browser." : "Choose a scenario.");
  });
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || ["INPUT", "SELECT"].includes(e.target.tagName)) return;
    const actions = {
      ArrowRight: next, PageDown: next, " ": startOrPause, r: restart,
      ArrowDown: () => neighbour(1), ArrowUp: () => neighbour(-1),
      m: () => mode(!fixOn), p: () => present(!document.body.classList.contains("present")),
      Escape: () => present(false),
    };
    const action = actions[e.key.length === 1 ? e.key.toLowerCase() : e.key];
    if (action) { e.preventDefault(); if (!e.repeat) action(); }
  });
  poll();
})();
