/* AI Clipping: pick a video, find the best moments (server listens and asks a chat model), tweak them, cut. */
(function() {
  var $ = function(id) { return document.getElementById(id); };
  var moments = [];
  var busy = false;

  function api(method, url, body) {
    return fetch(url, { method: method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined })
      .then(function(r) { return r.json().catch(function() { return {}; }).then(function(d) { return { ok: r.ok, d: d }; }); });
  }
  function message(res, fallback) { return res.d && res.d.error && (res.d.error.message || res.d.error) || fallback; }
  function say(id, text, bad) { var n = $(id); n.textContent = text || ""; n.classList.toggle("err", !!bad); }
  function stamp(s) { s = Math.round(s); return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }

  function lock(on) {
    busy = on;
    ["clFind", "clCut", "clUpload", "clPick"].forEach(function(id) { $(id).disabled = on; });
  }

  // ── choose the video ─────────────────────────────────────────────────────
  function loadUploads(select) {
    return api("GET", "/studio/api/uploads?limit=200").then(function(res) {
      var box = $("clPick");
      box.length = 1;
      (res.ok && res.d.items || []).filter(function(u) { return u.media_type === "video"; }).forEach(function(u) {
        var o = document.createElement("option");
        o.value = u.url; o.textContent = u.filename || u.url;
        box.appendChild(o);
      });
      if (select) box.value = select;
      showPreview();
    });
  }
  function showPreview() {
    var v = $("clPreview"), url = $("clPick").value;
    v.hidden = !url;
    if (url && v.getAttribute("src") !== url) v.src = url;
  }
  function upload(file) {
    var form = new FormData();
    form.append("file", file);
    say("clStatus", "Uploading…");
    lock(true);
    fetch("/studio/api/uploads", { method: "POST", body: form })
      .then(function(r) { return r.json().catch(function() { return {}; }).then(function(d) { return { ok: r.ok, d: d }; }); })
      .then(function(res) {
        if (!res.ok) { say("clStatus", message(res, "The upload failed."), true); return; }
        say("clStatus", "");
        return loadUploads(res.d.url);
      })
      .catch(function() { say("clStatus", "The upload failed.", true); })
      .then(function() { lock(false); });
  }

  // ── a background job, polled ─────────────────────────────────────────────
  function follow(id, where) {
    return new Promise(function(resolve, reject) {
      (function poll() {
        api("GET", "/studio/api/clipping/jobs/" + id).then(function(res) {
          if (!res.ok) return reject(new Error(message(res, "Lost track of this job. Start again.")));
          if (res.d.status === "error") return reject(new Error(res.d.error || "It did not work."));
          if (res.d.status === "done") return resolve(res.d);
          say(where, res.d.step);
          setTimeout(poll, 2000);
        }, function() { reject(new Error("Lost the connection.")); });
      })();
    });
  }

  // ── find ─────────────────────────────────────────────────────────────────
  function find() {
    var url = $("clPick").value;
    if (!url) { say("clStatus", "Choose or upload a video first.", true); return; }
    if (!confirm("Find moments? Listening to the video is billed to your API key (up to about a cent per minute).")) return;
    lock(true);
    $("clResults").hidden = true; $("clDone").hidden = true;
    say("clStatus", "Starting…");
    api("POST", "/studio/api/clipping/find", { url: url, count: +$("clCount").value, longest: +$("clLongest").value })
      .then(function(res) {
        if (!res.ok) throw new Error(message(res, "Could not start."));
        return follow(res.d.id, "clStatus");
      })
      .then(function(d) { moments = d.clips; say("clStatus", ""); renderMoments(); })
      .catch(function(err) { say("clStatus", err.message, true); })
      .then(function() { lock(false); });
  }

  function renderMoments() {
    var list = $("clList");
    list.textContent = "";
    moments.forEach(function(m, i) {
      var item = document.createElement("div");
      item.className = "cl-item";
      var row = document.createElement("div");
      row.className = "cl-row";
      var title = document.createElement("input");
      title.type = "text"; title.maxLength = 80; title.value = m.title; title.setAttribute("aria-label", "Title");
      title.oninput = function() { m.title = title.value; };
      var from = number(m, "start"), to = number(m, "end");
      var label = document.createElement("span");
      label.className = "cl-note"; label.style.margin = "0";
      var update = function() { label.textContent = stamp(m.start) + " to " + stamp(m.end) + " · " + Math.round(m.end - m.start) + " s"; };
      from.onchange = to.onchange = update; update();
      var drop = document.createElement("button");
      drop.type = "button"; drop.className = "cl-drop"; drop.textContent = "✕"; drop.title = "Drop this moment";
      drop.onclick = function() { moments.splice(i, 1); renderMoments(); };
      [title, from, to, label, drop].forEach(function(n) { row.appendChild(n); });
      item.appendChild(row);
      if (m.why) { var why = document.createElement("p"); why.className = "cl-why"; why.textContent = m.why; item.appendChild(why); }
      list.appendChild(item);
    });
    $("clResults").hidden = !moments.length;
  }
  function number(m, field) {
    var input = document.createElement("input");
    input.type = "number"; input.step = "0.5"; input.min = "0"; input.value = m[field]; input.setAttribute("aria-label", field === "start" ? "Start (seconds)" : "End (seconds)");
    input.oninput = function() { var v = parseFloat(input.value); if (!isNaN(v)) m[field] = v; };
    return input;
  }

  // ── cut ──────────────────────────────────────────────────────────────────
  function cut() {
    for (var i = 0; i < moments.length; i++) {
      var len = moments[i].end - moments[i].start;
      if (!(len >= 8 && len <= 180)) { say("clCutStatus", "Moment " + (i + 1) + " must be between 8 seconds and 3 minutes.", true); return; }
    }
    lock(true);
    $("clDone").hidden = true;
    say("clCutStatus", "Starting…");
    api("POST", "/studio/api/clipping/cut", { url: $("clPick").value, clips: moments, vertical: $("clVertical").checked })
      .then(function(res) {
        if (!res.ok) throw new Error(message(res, "Could not start."));
        return follow(res.d.id, "clCutStatus");
      })
      .then(function(d) { say("clCutStatus", ""); renderClips(d.clips); })
      .catch(function(err) { say("clCutStatus", err.message, true); })
      .then(function() { lock(false); });
  }
  function renderClips(clips) {
    var box = $("clClips");
    box.textContent = "";
    clips.forEach(function(c) {
      var fig = document.createElement("figure");
      var v = document.createElement("video");
      v.controls = true; v.src = c.url + "#t=0.1"; v.preload = "metadata";
      var cap = document.createElement("figcaption");
      cap.textContent = c.title;
      var link = document.createElement("a");
      link.href = c.url; link.download = (c.title || "clip").replace(/[^\w -]+/g, "") + ".mp4"; link.textContent = "Download";
      [v, cap, link].forEach(function(n) { fig.appendChild(n); });
      box.appendChild(fig);
    });
    $("clDone").hidden = !clips.length;
  }

  document.addEventListener("DOMContentLoaded", function() {
    $("clUpload").onclick = function() { if (!busy) $("clFile").click(); };
    $("clFile").onchange = function() { if (this.files[0]) upload(this.files[0]); this.value = ""; };
    $("clPick").onchange = showPreview;
    $("clFind").onclick = find;
    $("clCut").onclick = cut;
    loadUploads();
  });
})();
