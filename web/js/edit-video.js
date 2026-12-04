var EV = {
  videoUrl: null,
  photos: [],
  videos: [],
  busy: 0,
  models: {}
};

refThumbs(document.getElementById("evPrompt"), function() {
  var items = EV.videoUrl ? [ {
    tag: "Video1",
    url: EV.videoUrl,
    kind: "video",
    loose: true
  } ] : [];
  items = items.concat(EV.videos.map(function(u, i) {
    return {
      tag: "Video" + (i + 2),
      url: u,
      kind: "video",
      loose: true
    };
  }));
  return items.concat(EV.photos.map(function(u, i) {
    return {
      tag: "Image" + (i + 1),
      url: u,
      kind: "image",
      loose: true
    };
  }));
}, document.getElementById("evPhotos").parentNode, {
  menu: true
});

function evLoadModels() {
  var sel = document.getElementById("evModel");
  if (!sel || sel.options.length) return;
  fetch("/studio/api/edit-video/models?photos=1").then(function(r) {
    return r.json();
  }).then(function(d) {
    var groups = {}, famPhotos = {}, famMixed = {}, famVideos = {};
    (d.models || []).forEach(function(m) {
      EV.models[m.slug] = m;
      if (m.family in famPhotos && !famPhotos[m.family] !== !m.photos) famMixed[m.family] = true;
      famPhotos[m.family] = Math.max(famPhotos[m.family] || 0, m.photos);
      famVideos[m.family] = Math.max(famVideos[m.family] || 0, m.video_refs || 0);
    });
    (d.models || []).forEach(function(m) {
      var g = groups[m.family];
      if (!g) {
        g = groups[m.family] = document.createElement("optgroup");
        g.label = m.family;
        sel.appendChild(g);
      }
      var host = m.provider + (famMixed[m.family] && !m.photos ? " (text only)" : "");
      var o = document.createElement("option");
      o.value = m.slug;
      o.textContent = m.family + " · " + host;
      o.setAttribute("data-name", host);
      if (m.res && m.res.length) {
        o.setAttribute("data-res", m.res.join(","));
        if (m.default_res) o.setAttribute("data-defres", m.default_res);
      }
      if (m.price) o.setAttribute("data-price", m.price);
      if (m.audio) o.setAttribute("data-audio", "1");
      var meta = [ famPhotos[m.family] ? "photo" : "text only" ];
      if (famVideos[m.family]) meta.push("video ref");
      if (m.max_clip_secs) meta.push("clip ≤ " + m.max_clip_secs + "s");
      o.setAttribute("data-meta", meta.join(" · "));
      g.appendChild(o);
    });
    stMiniPicker("evModel");
    evModelChanged();
  }).catch(function() {});
}

function evCur() {
  return EV.models[document.getElementById("evModel").value] || {
    photos: 0,
    video_refs: 0,
    uses_prompt: true
  };
}

function evTakes(m, nPhotos, nVideos) {
  return m.photos >= nPhotos && (m.video_refs || 0) >= nVideos;
}

function evHostFor(nPhotos, nVideos) {
  var sel = document.getElementById("evModel"), cur = evCur();
  if (evTakes(cur, nPhotos, nVideos)) return sel.selectedIndex;
  for (var i = 0; i < sel.options.length; i++) {
    var m = EV.models[sel.options[i].value];
    if (m.family === cur.family && evTakes(m, nPhotos, nVideos)) return i;
  }
  return -1;
}

function evFitHost() {
  var sel = document.getElementById("evModel");
  if (!EV.photos.length && !EV.videos.length) return;
  var i = evHostFor(EV.photos.length, EV.videos.length);
  if (i >= 0 && i !== sel.selectedIndex) {
    sel.selectedIndex = i;
    stMiniPickerRefresh("evModel");
    if (window.tlSyncModel) tlSyncModel();
  }
}

function evPhotoProblem() {
  var cur = evCur(), n = EV.photos.length, v = EV.videos.length;
  if (n > cur.photos) return cur.photos ? "This model takes up to {n} photo(s). Remove some or pick another model.".replace("{n}", cur.photos) : "This model takes no photos. Remove them or pick another model.";
  if (v > (cur.video_refs || 0)) return cur.video_refs ? "This model takes up to {n} reference video(s). Remove some or pick another model.".replace("{n}", cur.video_refs) : "This model takes no reference videos. Remove them or pick another model.";
  return "";
}

function evThumb(box, list, i, tag) {
  var d = document.createElement("div");
  d.className = "ev-photo";
  var im = document.createElement(tag);
  if (tag === "video") {
    im.muted = true;
    im.playsInline = true;
    im.preload = "metadata";
  } else {
    im.alt = "";
  }
  im.src = list[i];
  var x = document.createElement("span");
  x.className = "ev-x";
  x.innerHTML = "&times;";
  x.onclick = function() {
    list.splice(i, 1);
    evRefreshPhotos();
  };
  d.appendChild(im);
  d.appendChild(x);
  box.appendChild(d);
}

function evAddTile(box, id, label, fileId) {
  var add = document.createElement("div");
  add.className = "ev-photo-add";
  add.id = id;
  add.textContent = label;
  add.onclick = function() {
    document.getElementById(fileId).click();
  };
  box.appendChild(add);
}

// The most of one kind any host of the picked model takes, alongside what is already attached of the other kind.
function evLimit(video) {
  var cur = evCur(), max = 0;
  Object.keys(EV.models).forEach(function(k) {
    var m = EV.models[k];
    if (m.family !== cur.family) return;
    if (video ? m.photos >= EV.photos.length : (m.video_refs || 0) >= EV.videos.length) max = Math.max(max, (video ? m.video_refs : m.photos) || 0);
  });
  return max;
}

function evAddCard(box, id, title, video, fileId) {
  evAddTile(box, id, "", fileId);
  var card = box.lastChild;
  card.className += " empty";
  card.innerHTML = '<span class="tl-upico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg></span><b></b><small></small>';
  card.querySelector("b").textContent = title;
  card.querySelector("small").textContent = (!video && evCur().needs_photo ? "(required, up to {n})" : "(optional, up to {n})").replace("{n}", evLimit(video));
}

function evRefreshPhotos() {
  var cur = evCur(), box = document.getElementById("evPhotos");
  box.innerHTML = "";
  var kinds = [
    { list: EV.photos, tag: "img", video: false, room: evHostFor(EV.photos.length + 1, EV.videos.length) >= 0,
      id: "evPhotoAdd", card: "Add reference image", tile: "+ Reference photo", file: "evPhotoFile" },
    { list: EV.videos, tag: "video", video: true, room: evHostFor(EV.photos.length, EV.videos.length + 1) >= 0,
      id: "evVideoAdd", card: "Add reference video", tile: "+ Reference video", file: "evVideoRefFile" }
  ].filter(function(k) { return k.list.length || k.room; });
  // A card while nothing of a kind is attached (two cards share the row), then thumbnails with a small add tile.
  var cardsOnly = kinds.every(function(k) { return !k.list.length; });
  kinds.forEach(function(k, n) {
    if (n && !cardsOnly) {
      var br = document.createElement("span");
      br.className = "ev-br";
      box.appendChild(br);
    }
    if (!k.list.length) {
      evAddCard(box, k.id, k.card, k.video, k.file);
      return;
    }
    k.list.forEach(function(u, i) {
      evThumb(box, k.list, i, k.tag);
    });
    if (k.room) evAddTile(box, k.id, k.tile, k.file);
  });
  var note = evPhotoProblem();
  if (!note && !cur.photos && !cur.video_refs) note = "This model edits from text only.";
  if (!note && !cur.uses_prompt) note = "This model uses only the photo and ignores the text.";
  document.getElementById("evNote").textContent = note;
  document.getElementById("evPrompt").setAttribute("placeholder", cur.photos ? 'Describe the change — e.g. "replace the cat with the dog in the photo"' : 'Describe the change you want — e.g. "make it snow" or "change the background to a beach"');
  evMaybeEnable();
}

function evMaybeEnable() {
  document.getElementById("evGenBtn").disabled = !(EV.videoUrl && !EV.busy && !evPhotoProblem());
}

function evShowErr(msg) {
  var e = document.getElementById("evErr");
  e.textContent = msg;
  e.classList.toggle("show", !!msg);
}

function evUploadRefs(input, list, limitFor) {
  var files = Array.prototype.slice.call(input.files || []);
  input.value = "";
  files.forEach(function(file) {
    if (limitFor(list.length + EV.busy + 1) < 0) return;
    EV.busy++;
    evMaybeEnable();
    stToolUpload(file, document.getElementById("evPhotos")).then(function(res) {
      EV.busy--;
      if (!res.ok) {
        evMaybeEnable();
        evShowErr(res.d.error && res.d.error.message || "Upload failed.");
        return;
      }
      evShowErr("");
      list.push(res.d.url);
      evModelChanged();
    }).catch(function() {
      EV.busy--;
      evMaybeEnable();
      evShowErr("Network error — try again.");
    });
  });
}

function evUploadPhotos(input) {
  evUploadRefs(input, EV.photos, function(n) {
    return evHostFor(n, EV.videos.length);
  });
}

function evUploadVideoRefs(input) {
  evUploadRefs(input, EV.videos, function(n) {
    return evHostFor(EV.photos.length, n);
  });
}

document.addEventListener("DOMContentLoaded", evLoadModels);

(function() {
  var a = document.getElementById("evAudio"), c = document.getElementById("evChips");
  if (a && c) c.appendChild(a);
})();

function evModelChanged() {
  evFitHost();
  evRefreshPhotos();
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
    evMaybeEnable();
  }).catch(function() {});
}

function evGenerate() {
  var errEl = document.getElementById("evErr");
  errEl.textContent = "";
  errEl.classList.remove("show");
  if (!EV.videoUrl) {
    evShowErr("Upload a video first.");
    return;
  }
  var cur = evCur(), problem = evPhotoProblem();
  if (problem) {
    evShowErr(problem);
    return;
  }
  if (cur.needs_photo && !EV.photos.length) {
    evShowErr("Add a reference photo.");
    return;
  }
  var prompt = cur.uses_prompt ? document.getElementById("evPrompt").value.trim() : "";
  if (!prompt && cur.uses_prompt && !cur.needs_photo) {
    evShowErr("Describe the change you want.");
    return;
  }
  var btn = document.getElementById("evGenBtn");
  btn.disabled = true;
  var model = document.getElementById("evModel").value;
  var body = {
    model: model,
    input_video_url: EV.videoUrl,
    studio_tool: "edit_video"
  };
  if (prompt) body.prompt = stToolRefPrompt(prompt, model, EV.photos.length, 1 + EV.videos.length);
  var evAudio = document.getElementById("evAudio");
  if (evAudio.style.display !== "none") body.generate_audio = stAudioIsOn(evAudio);
  var evRes = document.getElementById("evResolution");
  if (evRes.style.display !== "none" && evRes.value) body.resolution = evRes.value;
  var refs = EV.photos.map(function(u) {
    return {
      type: "image_url",
      image_url: {
        url: u
      }
    };
  }).concat(EV.videos.map(function(u) {
    return {
      type: "video_url",
      video_url: {
        url: u
      }
    };
  }));
  if (cur.via_refs) {
    delete body.input_video_url;
    refs.unshift({
      type: "video_url",
      video_url: {
        url: EV.videoUrl
      }
    });
    body.task_type = "edit";
  }
  if (refs.length) body.input_references = refs;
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
