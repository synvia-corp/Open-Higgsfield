var AII = {
  pick: {
    type: "average"
  },
  n: 1,
  photo: null,
  busy: false,
  price: null,
  seq: 0
};

function aiiErr(msg) {
  var e = document.getElementById("aiiErr");
  e.textContent = msg || "";
  e.classList.toggle("show", !!msg);
}

var AII_CONFLICTS = [ [ {
  build: [ "heavy" ],
  height: [ "tall", "verytall" ]
}, "A heavy build doesn't go with a tall height." ], [ {
  build: [ "heavy", "ultramuscular", "stocky" ],
  proportions: [ "longlimbs", "shortlegs" ]
}, "A bulky build doesn't go with long limbs or short legs." ] ];

function aiiConflict() {
  for (var i = 0; i < AII_CONFLICTS.length; i++) {
    var rule = AII_CONFLICTS[i][0], hit = true;
    Object.keys(rule).forEach(function(g) {
      if (rule[g].indexOf(AII.pick[g]) < 0) hit = false;
    });
    if (hit) return AII_CONFLICTS[i][1];
  }
  return "";
}

function aiiSync() {
  var clash = aiiConflict();
  if (clash || AII.clash) aiiErr(clash);
  AII.clash = !!clash;
  document.getElementById("aiiGo").disabled = AII.busy || !!clash || !!(AII.photo && !document.getElementById("aiiConsent").checked);
  document.getElementById("aiiN").textContent = AII.n + "/4";
  document.getElementById("aiiLess").disabled = AII.n <= 1;
  document.getElementById("aiiMore").disabled = AII.n >= 4;
  document.getElementById("aiiPrice").textContent = AII.price === null ? "" : "≈ " + stFmtUsd(AII.price * AII.n);
  document.querySelectorAll("#stInfluencerView .aii-group").forEach(function(g) {
    var v = AII.pick[g.getAttribute("data-group")], chosen = [];
    g.querySelectorAll(".aii-opt").forEach(function(b) {
      var id = b.getAttribute("data-v"), on = Array.isArray(v) ? v.indexOf(id) >= 0 : id === v;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on);
      if (on) chosen.push(b.textContent);
    });
    g.querySelector(".aii-head em").textContent = chosen.join(", ");
  });
}

function aiiToggle(group) {
  var g = document.querySelector('#stInfluencerView .aii-group[data-group="' + group + '"]');
  var open = g.classList.toggle("open");
  g.querySelector(".aii-head").setAttribute("aria-expanded", open);
}

function aiiPick(group, v) {
  if (document.querySelector('#stInfluencerView .aii-group[data-group="' + group + '"]').hasAttribute("data-multi")) {
    var list = AII.pick[group] || [], at = list.indexOf(v);
    if (v === "none" || list.indexOf("none") >= 0) list = at >= 0 ? [] : [ v ]; else if (at >= 0) list.splice(at, 1); else if (list.length < 3) list.push(v);
    if (list.length) AII.pick[group] = list; else delete AII.pick[group];
  } else if (AII.pick[group] === v) delete AII.pick[group]; else AII.pick[group] = v;
  aiiSync();
}

function aiiShuffle() {
  for (var tries = 0; tries < 50; tries++) {
    document.querySelectorAll("#stInfluencerView .aii-group").forEach(function(g) {
      var opts = g.querySelectorAll(".aii-opt");
      var pick = opts[Math.floor(Math.random() * opts.length)].getAttribute("data-v");
      AII.pick[g.getAttribute("data-group")] = g.hasAttribute("data-multi") ? [ pick ] : pick;
    });
    if (!aiiConflict()) break;
  }
  aiiSync();
}

function aiiBatch(d) {
  AII.n = Math.max(1, Math.min(4, AII.n + d));
  aiiSync();
}

function aiiUpload(input) {
  var file = input.files[0];
  if (!file) return;
  aiiErr("");
  stToolUpload(file, document.getElementById("aiiPhoto")).then(function(res) {
    input.value = "";
    if (!res.ok) {
      aiiErr(res.d.error && res.d.error.message || "Upload failed.");
      return;
    }
    AII.photo = res.d.url;
    var img = document.getElementById("aiiImg");
    img.src = res.d.url;
    img.hidden = false;
    document.getElementById("aiiRemove").hidden = false;
    document.getElementById("aiiConsentRow").hidden = false;
    document.getElementById("aiiConsent").checked = false;
    aiiSync();
  }).catch(function() {});
}

function aiiRemovePhoto(e) {
  e.stopPropagation();
  AII.photo = null;
  document.getElementById("aiiImg").hidden = true;
  document.getElementById("aiiRemove").hidden = true;
  document.getElementById("aiiConsentRow").hidden = true;
  aiiSync();
}

function aiiModelChanged() {
  try {
    localStorage.setItem("llmr-influencer-model", document.getElementById("aiiModel").value);
  } catch (e) {}
  aiiPrice();
}

function aiiPrice() {
  var model = document.getElementById("aiiModel").value, seq = ++AII.seq;
  AII.price = null;
  aiiSync();
  fetch("/studio/api/face-swap-photo/price?model=" + encodeURIComponent(model)).then(function(r) {
    return r.json();
  }).then(function(d) {
    if (seq === AII.seq && d && d.available) {
      AII.price = d.total;
      aiiSync();
    }
  }).catch(function() {});
}

function aiiTab(which) {
  document.querySelector("#stInfluencerView .aii-right").setAttribute("data-view", which);
  document.getElementById("aiiTabHistory").classList.toggle("on", which === "history");
  document.getElementById("aiiTabHow").classList.toggle("on", which === "how");
}

function aiiFit() {
  var left = document.querySelector("#stInfluencerView .aii-left");
  if (!left || !left.getClientRects().length) return;
  var top = left.getBoundingClientRect().top;
  left.style.maxHeight = window.innerWidth > 900 ? Math.max(440, window.innerHeight - top - 14) + "px" : "";
}

window.addEventListener("resize", aiiFit);

window.addEventListener("scroll", aiiFit, {
  passive: true
});

if (window.ResizeObserver) new ResizeObserver(function() {
  requestAnimationFrame(aiiFit);
}).observe(document.body);

function aiiInit() {
  var sel = document.getElementById("aiiModel");
  try {
    var saved = localStorage.getItem("llmr-influencer-model");
    if (saved && sel.querySelector('option[value="' + saved + '"]')) sel.value = saved;
  } catch (e) {}
  aiiTab("history");
  aiiPrice();
  requestAnimationFrame(aiiFit);
}

function aiiListed(count) {
  var right = document.querySelector("#stInfluencerView .aii-right");
  if (document.getElementById("aiiTabHistory").classList.contains("on")) right.setAttribute("data-view", count ? "history" : "how");
}

function aiiCard(el, item) {
  var url = (item.media_urls || [])[0];
  var meta = el.querySelector(".meta");
  if (!url || !meta) return;
  var acts = meta.querySelector(".acts");
  if (!acts) {
    acts = document.createElement("div");
    acts.className = "acts";
    meta.appendChild(acts);
  }
  var b = document.createElement("button");
  b.type = "button";
  b.className = "reuse aii-save";
  b.textContent = "Save character";
  b.onclick = function(e) {
    e.stopPropagation();
    aiiSave(url);
  };
  acts.insertBefore(b, acts.firstChild);
}

function aiiSave(url) {
  elOpenModal(null);
  if (url.indexOf("data:") !== 0) {
    elAddHistoryImage(url);
    return;
  }
  fetch(url).then(function(r) {
    return r.blob();
  }).then(function(blob) {
    var fd = new FormData;
    fd.append("file", blob, "influencer.png");
    return fetch("/studio/api/elements/upload", {
      method: "POST",
      body: fd
    }).then(function(r) {
      return r.json();
    });
  }).then(function(d) {
    if (!d || !d.key || !ELD) return;
    ELD.imageKeys.push(d.key);
    ELD.imageUrls.push(url);
    elRenderPrimary();
    elRenderAngles();
  }).catch(function() {});
}

function aiiGenerate() {
  if (AII.busy) return;
  aiiErr("");
  var sent = Object.assign({
    model: document.getElementById("aiiModel").value
  }, AII.pick);
  if (AII.photo) {
    sent.photo_url = AII.photo;
    sent.consent = document.getElementById("aiiConsent").checked;
  }
  var body = JSON.stringify(sent), n = AII.n;
  if (!stPaidOk("ai-influencer|" + n + "|" + body)) return;
  AII.busy = true;
  aiiSync();
  aiiTab("history");
  var list = document.getElementById("aiiGallery"), left = n, failed = "";
  function one() {
    var waiting = list.insertBefore(buildItemEl({
      mode: "images",
      status: 200,
      ts: (new Date).toISOString(),
      media_urls: []
    }), list.firstChild);
    function done(msg) {
      failed = failed || msg;
      waiting.remove();
      if (--left) return;
      AII.busy = false;
      aiiSync();
      aiiErr(failed);
      ST_TOOL_PAGE.stInfluencerView = 0;
      stLoadToolGallery("stInfluencerView");
    }
    fetch("/studio/api/generate/ai-influencer", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: body
    }).then(function(r) {
      return r.json().then(function(d) {
        return {
          ok: r.ok,
          d: d
        };
      });
    }).then(function(res) {
      done(res.ok ? "" : res.d.error && res.d.error.message || "Generation failed.");
    }).catch(function() {
      done("Connection lost. The job may have been submitted and charged. Check Assets before retrying.");
    });
  }
  for (var i = 0; i < n; i++) one();
}
