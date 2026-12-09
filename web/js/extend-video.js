(function() {
  var a = document.getElementById("xvAudio"), c = document.getElementById("xvChips");
  if (a && c) c.appendChild(a);
})();

var XV = {
  videoUrl: null,
  secs: 0
};

function xvLoadModels() {
  var sel = document.getElementById("xvModel");
  if (!sel || sel.options.length) return;
  fetch("/studio/api/extend-video/models").then(function(r) {
    return r.json();
  }).then(function(d) {
    var rows = d.models || [], span = {};
    rows.forEach(function(m) {
      var f = span[m.family] = span[m.family] || {
        lo: 1e9,
        hi: 0
      };
      f.lo = Math.min(f.lo, m.min);
      f.hi = Math.max(f.hi, m.max);
    });
    var groups = {};
    rows.forEach(function(m) {
      XV_LIMITS[m.slug] = {
        min: m.min,
        max: m.max,
        res: m.res
      };
      var g = groups[m.family];
      if (!g) {
        g = groups[m.family] = document.createElement("optgroup");
        g.label = m.family;
        sel.appendChild(g);
      }
      var o = document.createElement("option");
      o.value = m.slug;
      o.textContent = m.family + " · " + m.provider;
      o.setAttribute("data-name", m.provider);
      if (m.price) o.setAttribute("data-price", m.price);
      XV_LIMITS[m.slug].audio = !!m.audio;
      var f = span[m.family];
      o.setAttribute("data-meta", m.meta || (f.lo === f.hi ? f.lo + "s" : f.lo + "–" + f.hi + "s"));
      g.appendChild(o);
    });
    stMiniPicker("xvModel");
    xvModelChanged();
  }).catch(function() {});
}

document.addEventListener("DOMContentLoaded", xvLoadModels);

function xvIsSeedance(m) {
  return /seedance-2[.-]5|happywan/i.test(m);
}

function xvUpload(input) {
  var file = input.files[0];
  if (!file) return;
  stToolUpload(file, document.getElementById("xvDrop")).then(function(res) {
    input.value = "";
    var errEl = document.getElementById("xvErr");
    errEl.textContent = "";
    errEl.classList.remove("show");
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Upload failed.";
      errEl.classList.add("show");
      return;
    }
    XV.videoUrl = res.d.url;
    XV.secs = 0;
    var probe = document.createElement("video");
    probe.preload = "metadata";
    probe.onloadedmetadata = function() {
      XV.secs = probe.duration || 0;
      xvRefreshPrices();
    };
    probe.src = res.d.url;
    document.getElementById("xvEmpty").style.display = "none";
    var prev = document.getElementById("xvPreview");
    prev.src = res.d.url;
    prev.style.display = "";
    document.getElementById("xvDrop").classList.add("filled");
    document.getElementById("xvGenBtn").disabled = false;
  }).catch(function() {});
}

var XV_LIMITS = {};

var xvPriceSeq = 0;

function xvEstimateQs(model, dur, res) {
  var lim = XV_LIMITS[model];
  dur = Math.min(Math.max(dur, lim.min), lim.max);
  if (lim.res.indexOf(res) < 0) res = lim.res.indexOf("720p") >= 0 ? "720p" : lim.res[0];
  var qs = "kind=video&model=" + encodeURIComponent(model) + "&duration_secs=" + dur + "&resolution=" + res;
  if (xvIsSeedance(model)) qs += "&task_type=extend&ref_video_secs=" + XV.secs;
  return qs;
}

function xvRefreshPrices() {
  var seq = ++xvPriceSeq, model = document.getElementById("xvModel").value, est = document.getElementById("xvEstPrice");
  if (!model || !XV_LIMITS[model]) {
    est.textContent = "";
    return;
  }
  var dur = parseInt(document.getElementById("xvDuration").value, 10) || 5;
  var res = document.getElementById("xvResolution").value;
  if (xvIsSeedance(model) && !(XV.secs > 0)) {
    est.textContent = "";
    return;
  }
  fetch("/studio/api/estimate?" + xvEstimateQs(model, dur, res)).then(function(r) {
    return r.json();
  }).then(function(d) {
    if (seq !== xvPriceSeq) return;
    var price = d && d.available ? stFmtUsd(d.total) : "";
    est.textContent = price ? "Est. {price}".replace("{price}", price) : "";
  }).catch(function() {});
}

function xvModelChanged() {
  var lim = XV_LIMITS[document.getElementById("xvModel").value];
  if (!lim) return;
  document.getElementById("xvAudio").style.display = lim.audio ? "inline-flex" : "none";
  var d = document.getElementById("xvDuration"), cur = parseInt(d.value, 10) || lim.max;
  cur = Math.min(Math.max(cur, lim.min), lim.max);
  d.innerHTML = "";
  for (var i = lim.min; i <= lim.max; i++) {
    var o = document.createElement("option");
    o.value = i;
    o.textContent = i + "s";
    if (i === cur) o.selected = true;
    d.appendChild(o);
  }
  var r = document.getElementById("xvResolution"), prev = r.value;
  r.innerHTML = "";
  lim.res.forEach(function(x) {
    var o = document.createElement("option");
    o.value = x;
    o.textContent = x;
    if (x === prev || !lim.res.includes(prev) && x === "720p") o.selected = true;
    r.appendChild(o);
  });
  d.disabled = lim.min === lim.max;
  r.disabled = lim.res.length < 2;
  xvRefreshPrices();
}

function xvGenerate() {
  var errEl = document.getElementById("xvErr");
  errEl.textContent = "";
  errEl.classList.remove("show");
  if (!XV.videoUrl) {
    errEl.textContent = "Upload a video first.";
    errEl.classList.add("show");
    return;
  }
  var prompt = document.getElementById("xvPrompt").value.trim();
  if (!prompt) {
    errEl.textContent = "Describe what should happen next.";
    errEl.classList.add("show");
    return;
  }
  var btn = document.getElementById("xvGenBtn");
  btn.disabled = true;
  var body = {
    model: document.getElementById("xvModel").value,
    prompt: prompt,
    input_references: [ {
      type: "video_url",
      video_url: {
        url: XV.videoUrl
      }
    } ],
    duration_secs: parseInt(document.getElementById("xvDuration").value, 10),
    resolution: document.getElementById("xvResolution").value
  };
  if (xvIsSeedance(body.model)) body.task_type = "extend";
  var xvAudio = document.getElementById("xvAudio");
  if (xvAudio.style.display !== "none") body.generate_audio = stAudioIsOn(xvAudio);
  fetch("/studio/api/generate/video", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(body)
  }).then(function(r) {
    return r.json().then(function(d) {
      return {
        ok: r.ok,
        d: d
      };
    });
  }).then(function(res) {
    btn.disabled = false;
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Generation failed.";
      errEl.classList.add("show");
      return;
    }
    var gallery = document.getElementById("xvGallery");
    var item = {
      mode: "video",
      model: body.model,
      status: 200,
      ts: (new Date).toISOString(),
      media_urls: [],
      video_id: res.d.id
    };
    gallery.insertBefore(buildItemEl(item), gallery.firstChild);
    if (res.d.id) pollVideo(res.d.id);
  }).catch(function() {
    btn.disabled = false;
    errEl.textContent = "Network error — try again.";
    errEl.classList.add("show");
  });
}
