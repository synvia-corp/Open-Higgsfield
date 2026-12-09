var FSP = {
  Target: null,
  Face: null,
  size: null,
  busy: false
};

function fspSync() {
  document.getElementById("fspGo").disabled = FSP.busy || !(FSP.Target && FSP.Face && document.getElementById("fspConsent").checked);
}

function fspErr(msg) {
  var e = document.getElementById("fspErr");
  e.textContent = msg || "";
  e.classList.toggle("show", !!msg);
}

function fspUpload(input, which) {
  var file = input.files[0];
  if (!file) return;
  fspErr("");
  stToolUpload(file, document.getElementById("fsp" + which + "Tile")).then(function(res) {
    input.value = "";
    if (!res.ok) {
      fspErr(res.d.error && res.d.error.message || "Upload failed.");
      return;
    }
    FSP[which] = res.d.url;
    if (which === "Target") FSP.size = null;
    document.getElementById("fspConsent").checked = false;
    var img = document.getElementById("fsp" + which + "Img");
    img.onload = function() {
      if (which === "Target") FSP.size = [ img.naturalWidth, img.naturalHeight ];
    };
    img.src = res.d.url;
    img.hidden = false;
    fspSync();
  }).catch(function() {});
}

function fspModelChanged() {
  try {
    localStorage.setItem("llmr-faceswap-model", document.getElementById("fspModel").value);
  } catch (e) {}
  fspPrice();
}

var FSP_PRICE_SEQ = 0;

function fspPrice() {
  var model = document.getElementById("fspModel").value, seq = ++FSP_PRICE_SEQ, el = document.getElementById("fspPrice");
  el.textContent = "";
  fetch("/studio/api/face-swap-photo/price?model=" + encodeURIComponent(model)).then(function(r) {
    return r.json();
  }).then(function(d) {
    if (seq === FSP_PRICE_SEQ && d && d.available) el.textContent = "≈ " + stFmtUsd(d.total);
  }).catch(function() {});
}

function fspShow(which) {
  [ "fspEmpty", "fspBusy", "fspDone" ].forEach(function(id) {
    document.getElementById(id).hidden = id !== which;
  });
}

function fspInit() {
  var sel = document.getElementById("fspModel");
  try {
    var saved = localStorage.getItem("llmr-faceswap-model");
    if (saved && sel.querySelector('option[value="' + saved + '"]')) sel.value = saved;
  } catch (e) {}
  fspPrice();
  fspSync();
}

function fspGenerate() {
  if (FSP.busy) return;
  fspErr("");
  var body = JSON.stringify({
    model: document.getElementById("fspModel").value,
    target_url: FSP.Target,
    face_url: FSP.Face,
    width: FSP.size && FSP.size[0],
    height: FSP.size && FSP.size[1],
    consent: document.getElementById("fspConsent").checked
  });
  if (!stPaidOk("face-swap-photo|" + body)) return;
  FSP.busy = true;
  fspSync();
  fspShow("fspBusy");
  var list = document.getElementById("fspGallery");
  var waiting = list.insertBefore(buildItemEl({
    mode: "images",
    status: 200,
    ts: (new Date).toISOString(),
    media_urls: []
  }), list.firstChild);
  function done(msg) {
    FSP.busy = false;
    fspSync();
    waiting.remove();
    if (msg) {
      fspShow("fspEmpty");
      fspErr(msg);
    }
    ST_TOOL_PAGE.stFaceSwapPhotoView = 0;
    stLoadToolGallery("stFaceSwapPhotoView");
  }
  fetch("/studio/api/generate/face-swap-photo", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: body
  }).then(function(r) {
    return r.json().then(function(d) {
      return {
        ok: r.ok,
        d: d,
        cost: r.headers.get("x-llmrouter-cost-usd")
      };
    });
  }).then(function(res) {
    if (!res.ok) {
      done(res.d.error && res.d.error.message || "Generation failed.");
      return;
    }
    var out = (res.d.data || [])[0] || {};
    var url = out.url || (out.b64_json ? "data:" + (out.media_type || "image/png") + ";base64," + out.b64_json : "");
    if (!url) {
      done("Connection lost. The job may have been submitted and charged. Check Assets before retrying.");
      return;
    }
    document.getElementById("fspResult").src = url;
    document.getElementById("fspDownload").href = url;
    var cost = document.getElementById("fspCost");
    cost.hidden = !(Number(res.cost) > 0);
    cost.textContent = "This image cost $" + Number(res.cost).toFixed(4);
    fspShow("fspDone");
    done("");
  }).catch(function() {
    done("Connection lost. The job may have been submitted and charged. Check Assets before retrying.");
  });
}
