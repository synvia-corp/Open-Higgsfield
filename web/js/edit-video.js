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

// The most of one kind the picked host takes. The host is never changed for the user.
function evLimit(video) {
  return (video ? evCur().video_refs : evCur().photos) || 0;
}

// Whether any host of the picked model takes this kind at all.
function evFamilyTakes(video) {
  var cur = evCur();
  return Object.keys(EV.models).some(function(k) {
    var m = EV.models[k];
    return m.family === cur.family && !!(video ? m.video_refs : m.photos);
  });
}

function evAddCard(box, id, title, video, fileId) {
  evAddTile(box, id, "", fileId);
  var card = box.lastChild, limit = evLimit(video);
  card.className += " empty";
  card.innerHTML = '<span class="tl-upico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg></span><b></b><small></small>';
  card.querySelector("b").textContent = title;
  if (!limit) {
    card.className += " off";
    card.onclick = null;
    card.querySelector("small").textContent = video ? "The host doesn't support reference video" : "The host doesn't support reference images";
    return;
  }
  card.querySelector("small").textContent = (!video && evCur().needs_photo ? "(required, up to {n})" : "(optional, up to {n})").replace("{n}", limit);
}

function evRefreshPhotos() {
  var cur = evCur(), box = document.getElementById("evPhotos");
  box.innerHTML = "";
  var kinds = [
    { list: EV.photos, tag: "img", video: false, room: EV.photos.length < evLimit(false),
      id: "evPhotoAdd", card: "Add reference image", tile: "+ Reference photo", file: "evPhotoFile" },
    { list: EV.videos, tag: "video", video: true, room: EV.videos.length < evLimit(true),
      id: "evVideoAdd", card: "Add reference video", tile: "+ Reference video", file: "evVideoRefFile" }
  ].filter(function(k) { return k.list.length || k.room || evFamilyTakes(k.video); });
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

function evUploadRefs(input, list, limit) {
  var files = Array.prototype.slice.call(input.files || []);
  input.value = "";
  files.forEach(function(file) {
    if (list.length + (list.pending || 0) >= limit) return;
    list.pending = (list.pending || 0) + 1;
    EV.busy++;
    evMaybeEnable();
    stToolUpload(file, document.getElementById("evPhotos")).then(function(res) {
      list.pending--;
      EV.busy--;
      if (!res.ok) {
        evMaybeEnable();
        evShowErr(res.d.error && res.d.error.message || "Upload failed.");
        return;
      }
      evShowErr("");
      list.push(res.d.url);
      evRefreshPhotos();
    }).catch(function() {
      list.pending--;
      EV.busy--;
      evMaybeEnable();
      evShowErr("Network error — try again.");
    });
  });
}

function evUploadPhotos(input) {
  evUploadRefs(input, EV.photos, evLimit(false));
}

function evUploadVideoRefs(input) {
  evUploadRefs(input, EV.videos, evLimit(true));
}

document.addEventListener("DOMContentLoaded", evLoadModels);

(function() {
  var a = document.getElementById("evAudio"), c = document.getElementById("evChips");
  if (a && c) c.appendChild(a);
})();

function evModelChanged() {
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
    evSetClip(res.d.url);
  }).catch(function() {});
}

function evSetClip(url) {
  EV.videoUrl = url;
  document.getElementById("evEmpty").style.display = "none";
  var prev = document.getElementById("evPreview");
  prev.src = url;
  prev.style.display = "";
  document.getElementById("evDrop").classList.add("filled");
  evMaybeEnable();
}

function evReuse(item) {
  var p = item.edit, sel = document.getElementById("evModel");
  if (ST.subtab !== "edit_video" || ST.hub) stSetSubtab("video", "edit_video");
  var at = Array.prototype.map.call(sel.options, function(o) {
    return o.value;
  }).indexOf(p.model);
  if (at >= 0) {
    sel.selectedIndex = at;
    stMiniPickerRefresh("evModel");
  }
  EV.photos.splice.apply(EV.photos, [ 0, EV.photos.length ].concat(p.images || []));
  EV.videos.splice.apply(EV.videos, [ 0, EV.videos.length ].concat(p.videos || []));
  evModelChanged();
  evSetClip(p.clip);
  var prompt = document.getElementById("evPrompt");
  prompt.value = item.prompt || "";
  prompt.dispatchEvent(new Event("input", {
    bubbles: true
  }));
  var res = document.getElementById("evResolution");
  if (p.resolution && Array.prototype.some.call(res.options, function(o) {
    return o.value === p.resolution;
  })) res.value = p.resolution;
  if (typeof p.generate_audio === "boolean") stSetAudio(document.getElementById("evAudio"), p.generate_audio);
  evShowErr(at >= 0 ? "" : "The original model is no longer available here, so {model} was selected.".replace("{model}", sel.options.length ? sel.options[sel.selectedIndex].textContent : "another model"));
  window.scrollTo({
    top: 0,
    behavior: "smooth"
  });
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
  var clip = EV.videoUrl, photos = EV.photos.slice(), videos = EV.videos.slice();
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
      video_id: res.d.id,
      prompt: body.prompt || "",
      edit: {
        model: body.model,
        resolution: body.resolution,
        generate_audio: body.generate_audio,
        clip: clip,
        images: photos,
        videos: videos
      }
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
