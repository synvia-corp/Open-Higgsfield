/* Vibe Motion: a model writes a canvas animation, it plays in a sandboxed frame, and "Make the video" draws it frame by frame here. */
(function() {
  var $ = function(id) { return document.getElementById(id); };
  var FPS = 30, SIZES = { "16:9": [1280, 720], "9:16": [720, 1280], "1:1": [1080, 1080], "4:3": [960, 720] };
  var state = { code: "", ratio: "16:9", duration: 5, prompt: "" };
  var busy = false, repaired = false, frame = null, waiting = null;

  function api(method, url, body, raw) {
    var opts = { method: method };
    if (raw) opts.body = raw; else if (body) { opts.headers = { "Content-Type": "application/json" }; opts.body = JSON.stringify(body); }
    return fetch(url, opts).then(function(r) { return r.json().catch(function() { return {}; }).then(function(d) { return { ok: r.ok, d: d }; }); });
  }
  function message(res, fallback) { return res.d && res.d.error && (res.d.error.message || res.d.error) || fallback; }
  function say(id, text, bad) { var n = $(id); n.textContent = text || ""; n.classList.toggle("err", !!bad); }
  function lock(on) {
    busy = on;
    ["vbWrite", "vbMake", "vbRemix"].forEach(function(id) { $(id).disabled = on; });
  }

  // ── the sandboxed frame ──────────────────────────────────────────────────
  // Runs inside the frame. The code is the model's: no network (CSP), no access to this page (sandbox without same-origin).
  function runner(code, W, H, D) {
    var c = document.getElementById("c"); c.width = W; c.height = H;
    var ctx = c.getContext("2d"), stop = false, reported = false;
    function clamp(x, a, b) { return Math.min(b, Math.max(a, x)); }
    function lerp(a, b, k) { return a + (b - a) * k; }
    function ease(k) { k = clamp(k, 0, 1); return k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; }
    function easeOut(k) { k = clamp(k, 0, 1); return 1 - Math.pow(1 - k, 3); }
    function easeBack(k) { k = clamp(k, 0, 1); var s = 1.70158; return 1 + (s + 1) * Math.pow(k - 1, 3) + s * Math.pow(k - 1, 2); }
    function rand(seed) { var x = Math.sin(seed * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
    function report(e) {
      if (reported) return;
      reported = true; stop = true;
      parent.postMessage({ vb: "error", message: String(e && e.message || e).slice(0, 300) }, "*");
    }
    var draw;
    try {
      draw = new Function("clamp", "lerp", "ease", "easeOut", "easeBack", "rand", "PI", code + "\nreturn draw;")(clamp, lerp, ease, easeOut, easeBack, rand, Math.PI);
      if (typeof draw !== "function") throw new Error("draw is not a function");
    } catch (e) { report(e); return; }
    function paint(t) {
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.clearRect(0, 0, W, H); ctx.save();
      try { draw(ctx, t, W, H, D); } finally { ctx.restore(); }
    }
    function play() {
      stop = false;
      var start = performance.now();
      (function tick(now) {
        if (stop) return;
        try { paint(((now - start) / 1000) % D); } catch (e) { return report(e); }
        requestAnimationFrame(tick);
      })(start);
    }
    window.addEventListener("message", function(e) {
      var m = e.data || {};
      if (m.vb === "play") play();
      if (m.vb === "frame") {
        stop = true;
        try { paint(m.t); } catch (err) { return report(err); }
        c.toBlob(function(blob) { parent.postMessage({ vb: "frame", i: m.i, blob: blob }, "*"); }, "image/jpeg", 0.92);
      }
    });
    parent.postMessage({ vb: "ready" }, "*");
  }

  function srcdoc(code, size, duration) {
    var safe = JSON.stringify(code).replace(/</g, "\\u003c");
    return "<!doctype html><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'\">" +
      "<body style=\"margin:0;background:#000\"><canvas id=\"c\" style=\"width:100%;height:100%;display:block\"></canvas><script>(" +
      runner.toString() + ")(" + safe + "," + size[0] + "," + size[1] + "," + duration + ");<\/script>";
  }

  function show(code, ratio, duration) {
    state.code = code; state.ratio = ratio; state.duration = duration;
    var size = SIZES[ratio], width = Math.round(Math.min(760, 520 * size[0] / size[1]));
    var box = $("vbFrameBox");
    box.textContent = "";
    frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "allow-scripts");
    frame.title = "Animation preview";
    frame.style.width = width + "px";
    frame.style.height = Math.round(width * size[1] / size[0]) + "px";
    frame.srcdoc = srcdoc(code, size, duration);
    box.appendChild(frame);
    $("vbStage").hidden = false;
  }

  window.addEventListener("message", function(e) {
    if (!frame || e.source !== frame.contentWindow) return;
    var m = e.data || {};
    if (m.vb === "ready") { say("vbMakeStatus", ""); frame.contentWindow.postMessage({ vb: "play" }, "*"); return; }
    if (m.vb === "frame" && waiting && waiting.i === m.i) { var w = waiting; waiting = null; w.resolve(m.blob); return; }
    if (m.vb === "error") {
      if (waiting) { var x = waiting; waiting = null; x.reject(new Error("The animation has a mistake in it. Remix it, or write it again.")); return; }
      if (!repaired && !busy) fix(m.message);
      else say("vbStatus", "The animation has a mistake in it. Write it again.", true);
    }
  });

  // ── writing ──────────────────────────────────────────────────────────────
  function write(extra, label) {
    lock(true);
    say("vbStatus", label || "Writing the animation…");
    var body = Object.assign({ prompt: $("vbPrompt").value, ratio: $("vbRatio").value, duration: +$("vbDuration").value }, extra || {});
    return api("POST", "/studio/api/vibe/write", body).then(function(res) {
      if (!res.ok) throw new Error(message(res, "Could not write the animation."));
      state.prompt = body.prompt;
      show(res.d.code, res.d.ratio, res.d.duration);
      say("vbStatus", "");
    }).catch(function(err) { say("vbStatus", err.message, true); }).then(function() { lock(false); });
  }
  function fix(error) {
    repaired = true;
    return write({ prompt: state.prompt || $("vbPrompt").value, code: state.code, error: error }, "Fixing a mistake…");
  }

  $("vbWrite").onclick = function() {
    if (!$("vbPrompt").value.trim()) { say("vbStatus", "Describe the animation first.", true); return; }
    repaired = false;
    write();
  };
  $("vbRemix").onclick = function() {
    var change = $("vbChange").value.trim();
    if (!change) { say("vbStatus", "Say what to change.", true); return; }
    repaired = false;
    write({ prompt: change, code: state.code, ratio: state.ratio, duration: state.duration }, "Changing the animation…")
      .then(function() { $("vbChange").value = ""; });
  };

  // ── making the video ─────────────────────────────────────────────────────
  function frameAt(i) {
    return new Promise(function(resolve, reject) {
      waiting = { i: i, resolve: resolve, reject: reject };
      frame.contentWindow.postMessage({ vb: "frame", i: i, t: i / FPS }, "*");
    });
  }
  function make() {
    var total = FPS * state.duration, id;
    lock(true);
    say("vbMakeStatus", "Starting…");
    api("POST", "/studio/api/vibe/render").then(function(res) {
      if (!res.ok) throw new Error(message(res, "Could not start."));
      id = res.d.id;
      var chain = Promise.resolve();
      for (var i = 0; i < total; i++) (function(n) {
        chain = chain.then(function() {
          say("vbMakeStatus", "Drawing frame " + (n + 1) + " of " + total + "…");
          return frameAt(n).then(function(blob) {
            return api("PUT", "/studio/api/vibe/render/" + id + "/" + n, null, blob).then(function(r) {
              if (!r.ok) throw new Error(message(r, "A frame could not be saved."));
            });
          });
        });
      })(i);
      return chain;
    }).then(function() {
      say("vbMakeStatus", "Making the video…");
      return api("POST", "/studio/api/vibe/render/" + id + "/finish", { ratio: state.ratio, duration: state.duration, prompt: state.prompt || $("vbPrompt").value, code: state.code });
    }).then(function(res) {
      if (!res.ok) throw new Error(message(res, "Could not make the video."));
      say("vbMakeStatus", "Done: it is below, and in Assets.");
      loadMine();
    }).catch(function(err) { say("vbMakeStatus", err.message, true); })
      .then(function() { lock(false); frame.contentWindow.postMessage({ vb: "play" }, "*"); });
  }
  $("vbMake").onclick = make;

  // ── what you made before ─────────────────────────────────────────────────
  function loadMine() {
    api("GET", "/studio/api/history?tool=vibe-motion&limit=24").then(function(res) {
      var items = (res.ok && res.d.items || []).filter(function(it) { return it.media_urls && it.media_urls.length && it.params && it.params.code; });
      var box = $("vbMine");
      box.textContent = "";
      $("vbMineTitle").hidden = !items.length;
      items.forEach(function(it) {
        var fig = document.createElement("figure");
        var v = document.createElement("video");
        v.controls = true; v.preload = "metadata"; v.src = it.media_urls[0] + "#t=0.1";
        var cap = document.createElement("figcaption");
        cap.textContent = it.prompt || "";
        var links = document.createElement("div");
        links.className = "vb-links";
        var remix = document.createElement("button");
        remix.type = "button"; remix.textContent = "Remix this";
        remix.onclick = function() {
          $("vbPrompt").value = it.prompt || ""; state.prompt = it.prompt || "";
          $("vbRatio").value = it.params.ratio; $("vbDuration").value = String(it.params.duration);
          repaired = true;
          show(it.params.code, it.params.ratio, it.params.duration);
          $("vbStage").scrollIntoView({ behavior: "smooth", block: "start" });
        };
        var down = document.createElement("a");
        down.href = it.media_urls[0]; down.download = "vibe-motion.mp4"; down.textContent = "Download";
        links.appendChild(remix); links.appendChild(down);
        [v, cap, links].forEach(function(n) { fig.appendChild(n); });
        box.appendChild(fig);
      });
    });
  }
  document.addEventListener("DOMContentLoaded", loadMine);
  if (document.readyState !== "loading") loadMine();
})();
