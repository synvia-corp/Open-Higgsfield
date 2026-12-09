function _mkEnhanceTool(cfg) {
  var st = {
    mediaUrl: null
  };
  window[cfg.prefix + "Upload"] = function(input) {
    var file = input.files[0];
    if (!file) return;
    stToolUpload(file, document.getElementById(cfg.prefix + "Drop")).then(function(res) {
      input.value = "";
      var errEl = document.getElementById(cfg.prefix + "Err");
      errEl.textContent = "";
      errEl.classList.remove("show");
      if (!res.ok) {
        errEl.textContent = res.d.error && res.d.error.message || "Upload failed.";
        errEl.classList.add("show");
        return;
      }
      st.mediaUrl = res.d.url;
      document.getElementById(cfg.prefix + "Empty").style.display = "none";
      var prev = document.getElementById(cfg.prefix + "Preview");
      prev.src = res.d.url;
      prev.style.display = "";
      document.getElementById(cfg.prefix + "Drop").classList.add("filled");
      document.getElementById(cfg.prefix + "GenBtn").disabled = false;
    }).catch(function() {});
  };
  window[cfg.prefix + "Generate"] = function() {
    var errEl = document.getElementById(cfg.prefix + "Err");
    errEl.textContent = "";
    errEl.classList.remove("show");
    if (!st.mediaUrl) {
      errEl.textContent = "Upload a file first.";
      errEl.classList.add("show");
      return;
    }
    var btn = document.getElementById(cfg.prefix + "GenBtn");
    btn.disabled = true;
    var label = btn.querySelector("svg") ? function() {} : function(t) {
      btn.textContent = t;
    };
    label("Generating…");
    var modelSel = cfg.models && document.getElementById(cfg.prefix + "Model");
    var body = {
      model: modelSel ? modelSel.value : cfg.model
    };
    if (cfg.mediaType === "video") {
      body.input_video_url = st.mediaUrl;
      var prevEl = document.getElementById(cfg.prefix + "Preview");
      var hs = cfg.hedgeSecs && prevEl && prevEl.duration && isFinite(prevEl.duration) ? cfg.hedgeSecs(prevEl.duration) : 0;
      if (hs) body.failover = {
        on_timeout_sec: hs,
        max_attempts: 2
      };
    }
    if (cfg.extraBody) cfg.extraBody(body); else {
      body.input_references = [ {
        image_url: {
          url: st.mediaUrl
        }
      } ];
    }
    var waiting = null;
    if (cfg.mediaType !== "video") {
      var list = document.getElementById(cfg.prefix + "Gallery");
      waiting = list.insertBefore(buildItemEl({
        mode: "images",
        status: 200,
        ts: (new Date).toISOString(),
        media_urls: []
      }), list.firstChild);
    }
    fetch(cfg.generateUrl, {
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
      label("Generate");
      if (waiting) waiting.remove();
      if (!res.ok) {
        errEl.textContent = res.d.error && res.d.error.message || "Generation failed.";
        errEl.classList.add("show");
        return;
      }
      var gallery = document.getElementById(cfg.prefix + "Gallery");
      if (cfg.mediaType === "video") {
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
      } else {
        var urls = (res.d.data || []).map(function(x) {
          return x.url;
        }).filter(Boolean);
        gallery.insertBefore(buildItemEl({
          mode: "images",
          status: 200,
          ts: (new Date).toISOString(),
          media_urls: urls
        }), gallery.firstChild);
      }
    }).catch(function() {
      if (waiting) waiting.remove();
      btn.disabled = false;
      label("Generate");
      errEl.textContent = "Network error — try again.";
      errEl.classList.add("show");
    });
  };
}
