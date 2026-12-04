var EV = {
  videoUrl: null
};

refThumbs(document.getElementById("evPrompt"), function() {
  return EV.videoUrl ? [ {
    tag: "Video1",
    url: EV.videoUrl,
    kind: "video",
    loose: true
  } ] : [];
}, document.getElementById("evDrop"), {
  menu: true
});

function evLoadModels() {
  var sel = document.getElementById("evModel");
  if (!sel || sel.options.length) return;
  fetch("/studio/api/edit-video/models").then(function(r) {
    return r.json();
  }).then(function(d) {
    var groups = {};
    (d.models || []).forEach(function(m) {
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
      if (m.res && m.res.length) {
        o.setAttribute("data-res", m.res.join(","));
        if (m.default_res) o.setAttribute("data-defres", m.default_res);
      }
      if (m.price) o.setAttribute("data-price", m.price);
      if (m.audio) o.setAttribute("data-audio", "1");
      if (m.max_clip_secs) o.setAttribute("data-meta", "clip ≤ " + m.max_clip_secs + "s");
      g.appendChild(o);
    });
    stMiniPicker("evModel");
    evModelChanged();
  }).catch(function() {});
}

document.addEventListener("DOMContentLoaded", evLoadModels);

(function() {
  var a = document.getElementById("evAudio"), c = document.getElementById("evChips");
  if (a && c) c.appendChild(a);
})();

function evModelChanged() {
  var sel = document.getElementById("evModel"), r = document.getElementById("evResolution");
  var o = sel.options[sel.selectedIndex], list = o && o.getAttribute("data-res");
  document.getElementById("evAudio").style.display = o && o.getAttribute("data-audio") ? "inline-flex" : "none";
  if (!list) {
    r.style.display = "none";
    r.innerHTML = "";
    return;
  }
  var prev = r.value, def = o.getAttribute("data-defres"), opts = list.split(",");
  r.innerHTML = "";
  opts.forEach(function(x) {
    var e = document.createElement("option");
    e.value = x;
    e.textContent = x;
    r.appendChild(e);
  });
  r.value = opts.indexOf(prev) >= 0 ? prev : opts.indexOf(def) >= 0 ? def : opts[0];
  r.style.display = "";
}

function evUpload(input) {
  var file = input.files[0];
  if (!file) return;
  stToolUpload(file, document.getElementById("evDrop")).then(function(res) {
    input.value = "";
    var errEl = document.getElementById("evErr");
    errEl.textContent = "";
    errEl.classList.remove("show");
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Upload failed.";
      errEl.classList.add("show");
      return;
    }
    EV.videoUrl = res.d.url;
    document.getElementById("evEmpty").style.display = "none";
    var prev = document.getElementById("evPreview");
    prev.src = res.d.url;
    prev.style.display = "";
    document.getElementById("evDrop").classList.add("filled");
    document.getElementById("evGenBtn").disabled = false;
  }).catch(function() {});
}

function evGenerate() {
  var errEl = document.getElementById("evErr");
  errEl.textContent = "";
  errEl.classList.remove("show");
  if (!EV.videoUrl) {
    errEl.textContent = "Upload a video first.";
    errEl.classList.add("show");
    return;
  }
  var prompt = document.getElementById("evPrompt").value.trim();
  if (!prompt) {
    errEl.textContent = "Describe the change you want.";
    errEl.classList.add("show");
    return;
  }
  var btn = document.getElementById("evGenBtn");
  btn.disabled = true;
  var model = document.getElementById("evModel").value;
  var body = {
    model: model,
    prompt: stToolRefPrompt(prompt, model, 0, 1),
    input_video_url: EV.videoUrl
  };
  var evAudio = document.getElementById("evAudio");
  if (evAudio.style.display !== "none") body.generate_audio = stAudioIsOn(evAudio);
  var evRes = document.getElementById("evResolution");
  if (evRes.style.display !== "none" && evRes.value) body.resolution = evRes.value;
  if (/seedance-2[.-]5/i.test(body.model)) {
    delete body.input_video_url;
    body.input_references = [ {
      type: "video_url",
      video_url: {
        url: EV.videoUrl
      }
    } ];
    body.task_type = "edit";
  }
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
    document.getElementById("evGenBtn").disabled = false;
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Generation failed.";
      errEl.classList.add("show");
      return;
    }
    var gallery = document.getElementById("evGallery");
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
    document.getElementById("evGenBtn").disabled = false;
    errEl.textContent = "Network error — try again.";
    errEl.classList.add("show");
  });
}
