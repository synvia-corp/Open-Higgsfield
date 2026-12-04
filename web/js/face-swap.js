var _fswVideoUrl = null, _fswFaceUrl = null;

var FSW_EX_LABELS = {
  "gamer-headphones": "Gamer",
  "cozy-sweater": "Cozy Evening",
  "gym-athlete": "Gym",
  "office-desk": "At the Desk"
};

var FSW_FACE_NUM = {
  "face-asian-woman": 1,
  "face-man-brown-hair": 2,
  "face-blonde-woman": 3,
  "face-black-man": 4
};

function fswFaceLabel(ex) {
  return FSW_FACE_NUM[ex.id] ? "Face {n}".replace("{n}", FSW_FACE_NUM[ex.id]) : ex.label;
}

function fswUpdateGenBtn() {
  document.getElementById("fswGenBtn").disabled = !(_fswVideoUrl && _fswFaceUrl && document.getElementById("fswConsent").checked);
}

function fswSetVideo(url) {
  _fswVideoUrl = url;
  document.getElementById("fswVideoEmpty").style.display = "none";
  var prev = document.getElementById("fswVideoPreview");
  prev.src = url;
  prev.style.display = "";
  Array.prototype.forEach.call(document.querySelectorAll(".fsw-video-list-item"), function(el) {
    el.classList.toggle("active", el.getAttribute("data-url") === url);
  });
  fswUpdateGenBtn();
}

function fswSetFace(url) {
  _fswFaceUrl = url;
  document.getElementById("fswFaceEmpty").style.display = "none";
  var prev = document.getElementById("fswFacePreview");
  prev.src = url;
  prev.style.display = "";
  document.getElementById("fswFaceBadge").style.display = "flex";
  Array.prototype.forEach.call(document.querySelectorAll(".fsw-face-example"), function(el) {
    el.classList.toggle("active", el.getAttribute("data-url") === url);
  });
  fswUpdateGenBtn();
}

function fswUploadVideo(input) {
  var file = input.files[0];
  if (!file) return;
  stToolUpload(file, document.getElementById("fswVideoDrop")).then(function(res) {
    input.value = "";
    var errEl = document.getElementById("fswErr");
    errEl.textContent = "";
    errEl.classList.remove("show");
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Upload failed.";
      errEl.classList.add("show");
      return;
    }
    fswSetVideo(res.d.url);
  }).catch(function() {});
}

function fswUploadFace(input) {
  var file = input.files[0];
  if (!file) return;
  stToolUpload(file, document.getElementById("fswFacePick")).then(function(res) {
    input.value = "";
    var errEl = document.getElementById("fswErr");
    errEl.textContent = "";
    errEl.classList.remove("show");
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Upload failed.";
      errEl.classList.add("show");
      return;
    }
    fswSetFace(res.d.url);
  }).catch(function() {});
}

var _fswExamplesLoaded = false;

function fswLoadExamples() {
  if (_fswExamplesLoaded) return;
  _fswExamplesLoaded = true;
  fetch("/studio/api/face-swap/examples").then(function(r) {
    return r.json();
  }).then(function(d) {
    var list = document.getElementById("fswVideoList");
    (d.videos || []).forEach(function(ex, i) {
      var card = document.createElement("div");
      card.className = "fsw-video-list-item";
      card.setAttribute("data-url", ex.url);
      card.onclick = function() {
        fswSetVideo(ex.url);
      };
      var vid = document.createElement("video");
      vid.src = ex.url;
      vid.preload = "metadata";
      vid.muted = true;
      vid.playsInline = true;
      var lbl = document.createElement("div");
      lbl.className = "lbl";
      lbl.textContent = FSW_EX_LABELS[ex.id] || ex.label;
      card.appendChild(vid);
      card.appendChild(lbl);
      list.appendChild(card);
      if (i === 0) fswSetVideo(ex.url);
    });
    var faces = document.getElementById("fswFaceExamples");
    (d.faces || []).forEach(function(ex, i) {
      var circle = document.createElement("div");
      circle.className = "fsw-face-example";
      circle.setAttribute("data-url", ex.url);
      circle.title = fswFaceLabel(ex);
      circle.onclick = function() {
        fswSetFace(ex.url);
      };
      var img = document.createElement("img");
      img.src = ex.url;
      circle.appendChild(img);
      faces.appendChild(circle);
      if (i === 0) fswSetFace(ex.url);
    });
  }).catch(function() {});
}

function fswInit() {
  document.getElementById("fswConsent").checked = false;
  fswUpdateGenBtn();
  fswLoadExamples();
}

function fswGenerate() {
  var errEl = document.getElementById("fswErr");
  errEl.textContent = "";
  errEl.classList.remove("show");
  if (!_fswVideoUrl || !_fswFaceUrl) {
    errEl.textContent = "Upload a target video and a face first.";
    errEl.classList.add("show");
    return;
  }
  if (!document.getElementById("fswConsent").checked) {
    errEl.textContent = "Please confirm you have the right to use this face.";
    errEl.classList.add("show");
    return;
  }
  var body = JSON.stringify({
    video_url: _fswVideoUrl,
    face_image_url: _fswFaceUrl,
    source_face_consent: true
  });
  if (!stPaidOk("face-swap|" + body)) return;
  var btn = document.getElementById("fswGenBtn");
  btn.disabled = true;
  btn.textContent = "Generating…";
  fetch("/studio/api/generate/face-swap", {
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
    btn.textContent = "Generate";
    fswUpdateGenBtn();
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Generation failed.";
      errEl.classList.add("show");
      return;
    }
    if (!res.d.id) {
      errEl.textContent = "Connection lost. The job may have been submitted and charged. Check Assets before retrying.";
      errEl.classList.add("show");
      return;
    }
    document.getElementById("fswGallery").insertBefore(buildItemEl({
      mode: "video",
      prompt: "Face Swap",
      status: 200,
      ts: (new Date).toISOString(),
      media_urls: [],
      video_id: res.d.id
    }), document.getElementById("fswGallery").firstChild);
    fswPoll(res.d.id);
  }).catch(function() {
    btn.textContent = "Generate";
    fswUpdateGenBtn();
    errEl.textContent = "Connection lost. The job may have been submitted and charged. Check Assets before retrying.";
    errEl.classList.add("show");
  });
}

function fswPoll(faceSwapId) {
  if (ST.polling[faceSwapId]) return;
  ST.polling[faceSwapId] = true;
  var startedAt = Date.now(), delay = 4e3;
  function stop() {
    delete ST.polling[faceSwapId];
  }
  function again() {
    var waited = Date.now() - startedAt;
    if (waited > 20 * 60 * 1e3) {
      stop();
      stCardNote(faceSwapId, "This job is taking a while. Check Assets later.");
      return;
    }
    if (waited >= 10 * 60 * 1e3) delay = Math.min(3e4, Math.round(delay * 1.4));
    setTimeout(tick, delay);
  }
  function tick() {
    fetch("/studio/api/generate/face-swap/" + encodeURIComponent(faceSwapId)).then(function(r) {
      return r.json().then(function(d) {
        return {
          ok: r.ok,
          d: d
        };
      });
    }).then(function(res) {
      var d = res.d;
      if (d.status === "completed" || d.status === "succeeded") {
        stop();
        var urls = (d.data || []).map(function(x) {
          return x.url;
        }).filter(Boolean);
        if (urls.length) updateGalleryItem(faceSwapId, urls); else stCardNote(faceSwapId, "The job finished. See the result in Assets.");
      } else if (d.status === "failed" || !res.ok) {
        stop();
        var msg = typeof d.error === "string" ? d.error : d.error && d.error.message || null;
        updateGalleryItem(faceSwapId, [], true, msg);
      } else {
        again();
      }
    }).catch(again);
  }
  setTimeout(tick, delay);
}
