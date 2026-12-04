var VC = {
  loaded: false,
  avatars: [],
  maxCustom: 0,
  shareReview: true,
  manage: null,
  cAvatar: null,
  sampleBlob: null,
  recFor: null,
  voices: [],
  models: [],
  voice: null,
  model: null,
  mode: "file",
  filter: "all",
  favs: [],
  state: "idle",
  run: 0,
  ws: null,
  ac: null,
  stream: null,
  node: null,
  src: null,
  gain: null,
  playAt: 0,
  chunks: [],
  billed: 0,
  restart: false,
  watch: null,
  preview: null,
  previewId: null,
  rec: null,
  recBlob: null
};

var VC_FAV_KEY = "llmr-vc-favs", VC_VOICE_KEY = "llmr-vc-voice";

function vcStore(k, v) {
  try {
    localStorage.setItem(k, JSON.stringify(v));
  } catch (e) {}
}

function vcLoad(k) {
  try {
    return JSON.parse(localStorage.getItem(k));
  } catch (e) {
    return null;
  }
}

function vcEl(id) {
  return document.getElementById(id);
}

function vcError(msg) {
  var el = vcEl("vcErr");
  el.textContent = msg || "";
  el.classList.toggle("show", !!msg);
}

function vcInit() {
  if (VC.loaded) return;
  VC.loaded = true;
  VC.favs = vcLoad(VC_FAV_KEY) || [];
  vcEl("vcTabs").onclick = function(e) {
    var b = e.target.closest("button");
    if (!b) return;
    VC.filter = b.getAttribute("data-f");
    Array.prototype.forEach.call(this.children, function(x) {
      x.className = x === b ? "active" : "";
    });
    vcRenderGrid();
  };
  vcLoadOptions(true);
}

function vcLoadOptions(first) {
  return fetch("/studio/api/voice-changer/options").then(function(r) {
    return r.json().then(function(d) {
      return {
        ok: r.ok,
        d: d
      };
    });
  }).then(function(res) {
    if (!res.ok) {
      VC.loaded = false;
      vcError(res.d.error && res.d.error.message || "Network error — try again.");
      return;
    }
    VC.voices = res.d.voices;
    VC.models = res.d.models;
    VC.avatars = res.d.avatars;
    VC.maxCustom = res.d.max_custom_voices;
    VC.shareReview = res.d.share_review;
    var wanted = first ? vcLoad(VC_VOICE_KEY) : VC.voice;
    VC.voice = VC.voices.some(function(v) {
      return v.id === wanted;
    }) ? wanted : res.d.default_voice;
    if (first) {
      VC.model = res.d.default_model;
      var names = {
        eleven_multilingual_sts_v2: "Multilingual",
        eleven_english_sts_v2: "English only"
      };
      Array.prototype.forEach.call(document.querySelectorAll(".vc-model"), function(sel) {
        sel.innerHTML = VC.models.slice().sort(function(a) {
          return a.id === VC.model ? -1 : 1;
        }).map(function(m) {
          return '<option value="' + m.id + '">' + escapeHtml(names[m.id] || m.id) + "</option>";
        }).join("");
      });
    }
    vcRenderGrid();
    vcRenderBar();
    vcRenderPrice();
  }).catch(function() {
    VC.loaded = false;
    vcError("Network error — try again.");
  });
}

function vcById(id) {
  return VC.voices.filter(function(v) {
    return v.id === id;
  })[0];
}

function vcVoice() {
  return vcById(VC.voice) || {
    name: "",
    id: "",
    avatar_url: ""
  };
}

function vcPerMinute() {
  var m = VC.models.filter(function(m) {
    return m.id === VC.model;
  })[0];
  return m ? m.usd_per_minute : 0;
}

function vcRenderPrice() {
  var p = "$" + vcPerMinute().toFixed(3);
  vcEl("vcLivePrice").textContent = "{price} per minute of speech; silence is free.".replace("{price}", p);
  vcEl("vcFilePrice").textContent = "{price} per minute of audio.".replace("{price}", p);
}

var VC_PEOPLE_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2a6.5 6.5 0 0 1 3.5 5.8"/></svg>';

var VC_STATUS = {
  private: "Private",
  pending: "In review",
  public: "Shared",
  rejected: "Not approved"
};

function vcMeta(v) {
  if (v.mine) return '<span class="vc-tag ' + v.status + '">' + escapeHtml(VC_STATUS[v.status] || v.status) + "</span>";
  if (v.source === "community") return VC_PEOPLE_ICON + "Community";
  return '<span class="vc-clip">' + escapeHtml([ v.accent, (v.style || "").split(",")[0] ].filter(Boolean).join(" · ")) + "</span>";
}

function vcRenderGrid() {
  var q = vcEl("vcSearch").value.trim().toLowerCase(), g = vcEl("vcGender").value;
  var list = VC.voices.filter(function(v) {
    if (VC.filter === "fav" && VC.favs.indexOf(v.id) < 0) return false;
    if (VC.filter === "mine" && !v.mine) return false;
    if (VC.filter === "community" && v.source !== "community" && !(v.mine && v.status === "public")) return false;
    if (g && v.gender !== g) return false;
    return !q || (v.name + " " + v.accent + " " + v.style).toLowerCase().indexOf(q) >= 0;
  });
  var grid = vcEl("vcGrid");
  var createTile = (VC.filter === "all" || VC.filter === "mine") && !q && !g ? '<div class="vc-voice vc-new" role="button" tabindex="0" data-new="1"><span class="vc-ava">+</span><span class="vc-name">Create Voice</span></div>' : "";
  var empty = list.length ? "" : '<div class="vc-empty">' + (VC.filter === "fav" ? "No favourites yet. Tap the star on a voice." : VC.filter === "mine" ? "You have no voices of your own yet. Create one to get started." : "No voices match.") + "</div>";
  grid.innerHTML = createTile + list.map(function(v) {
    var sel = v.id === VC.voice, fav = VC.favs.indexOf(v.id) >= 0;
    return '<div class="vc-voice' + (sel ? " sel" : "") + '" role="button" tabindex="0" aria-pressed="' + sel + '" data-id="' + v.id + '">' + '<span class="vc-ava"><img src="' + v.avatar_url + '" alt="" loading="lazy">' + '<span class="vc-dot vc-fav' + (fav ? " on" : "") + '" data-act="fav" title="Add to favourites">&#9733;</span>' + (v.can_manage ? '<span class="vc-dot vc-more" data-act="manage" title="Manage voice">&#8943;</span>' : "") + (v.preview_url ? '<span class="vc-dot vc-play" data-act="play" title="Preview">' + (VC.previewId === v.id ? "&#10074;&#10074;" : "&#9654;") + "</span>" : "") + (sel ? '<span class="vc-dot vc-check">&#10003;</span>' : "") + "</span>" + '<span class="vc-name">' + escapeHtml(v.name) + "</span>" + '<span class="vc-meta" title="' + escapeHtml(v.style || "") + '">' + vcMeta(v) + "</span></div>";
  }).join("") + empty;
  Array.prototype.forEach.call(grid.querySelectorAll(".vc-voice"), function(el) {
    var id = el.getAttribute("data-id");
    el.onclick = function(e) {
      if (el.getAttribute("data-new")) {
        vcOpenCreate();
        return;
      }
      var actEl = e.target.closest("[data-act]"), act = actEl && actEl.getAttribute("data-act");
      if (act === "fav") {
        var i = VC.favs.indexOf(id);
        if (i < 0) VC.favs.push(id); else VC.favs.splice(i, 1);
        vcStore(VC_FAV_KEY, VC.favs);
        vcRenderGrid();
        return;
      }
      if (act === "play") {
        vcPreview(id);
        return;
      }
      if (act === "manage") {
        vcOpenManage(id);
        return;
      }
      if (VC.voice === id) return;
      VC.voice = id;
      vcStore(VC_VOICE_KEY, id);
      vcRenderGrid();
      vcRenderBar();
      vcSettingChanged();
    };
    el.onkeydown = function(e) {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        el.click();
      }
    };
  });
}

function vcStopPreview() {
  if (VC.preview) {
    VC.preview.pause();
    VC.preview = null;
    VC.previewId = null;
  }
}

function vcPreview(id) {
  var was = VC.previewId;
  vcStopPreview();
  if (was !== id) {
    var v = vcById(id);
    VC.preview = new Audio(v.preview_url);
    VC.previewId = id;
    VC.preview.onended = function() {
      VC.previewId = null;
      vcRenderGrid();
    };
    VC.preview.play().catch(function() {});
  }
  vcRenderGrid();
}

function vcErrIn(id, msg) {
  var el = vcEl(id);
  el.textContent = msg || "";
  el.classList.toggle("show", !!msg);
}

function vcOpenCreate() {
  vcStopLive();
  vcStopRecord();
  vcStopPreview();
  vcErrIn("vcCErr", "");
  vcEl("vcCName").value = "";
  vcEl("vcCFile").value = "";
  vcEl("vcCConsent").checked = false;
  vcEl("vcCShare").checked = false;
  vcSetSample(null);
  VC.cAvatar = VC.avatars[0];
  vcEl("vcCAvatars").innerHTML = VC.avatars.map(function(a) {
    return '<img src="/assets/voice-changer/avatars/' + a + '.jpg" data-a="' + a + '" alt="' + a + '"' + (a === VC.cAvatar ? ' class="on"' : "") + ">";
  }).join("");
  vcEl("vcCAvatars").onclick = function(e) {
    var a = e.target.getAttribute("data-a");
    if (!a) return;
    VC.cAvatar = a;
    Array.prototype.forEach.call(this.children, function(x) {
      x.className = x.getAttribute("data-a") === a ? "on" : "";
    });
  };
  vcEl("vcCShareLbl").textContent = VC.shareReview ? "Share with the community. Others will be able to hear my sample and use this voice, after our review." : "I may share this voice: others will be able to hear my sample and use it.";
  vcEl("vcCreateModal").classList.add("open");
}

function vcCloseCreate() {
  vcStopRecord();
  vcEl("vcCreateModal").classList.remove("open");
}

function vcSetSample(blob) {
  VC.sampleBlob = blob;
  vcSetPlayer("vcCPreview", blob);
}

function vcSampleChosen() {
  vcErrIn("vcCErr", "");
  vcSetSample(vcEl("vcCFile").files[0] || null);
}

function vcApi(url, opts) {
  return fetch(url, opts).then(function(r) {
    return r.json().then(function(d) {
      if (!r.ok) throw new Error(d.error && d.error.message || "Conversion failed.");
      return d;
    });
  });
}

function vcCreate() {
  var name = vcEl("vcCName").value.trim();
  if (!name) {
    vcErrIn("vcCErr", "Give the voice a name.");
    return;
  }
  if (!VC.sampleBlob) {
    vcErrIn("vcCErr", "Choose an audio file or record one first.");
    return;
  }
  if (!vcEl("vcCConsent").checked) {
    vcErrIn("vcCErr", "Please tick the permission box.");
    return;
  }
  vcErrIn("vcCErr", "");
  var btn = vcEl("vcCSubmit");
  btn.disabled = true;
  btn.textContent = "Cloning voice…";
  function reset() {
    btn.disabled = false;
    btn.textContent = "Create Voice";
  }
  var fd = new FormData;
  fd.append("file", VC.sampleBlob, VC.sampleBlob.name || "sample.webm");
  fd.append("name", name);
  fd.append("gender", vcEl("vcCGender").value);
  fd.append("avatar", VC.cAvatar);
  fd.append("consent", "true");
  fd.append("share", vcEl("vcCShare").checked ? "true" : "");
  var wantShare = vcEl("vcCShare").checked;
  vcApi("/studio/api/voice-changer/voices", {
    method: "POST",
    body: fd
  }).then(function(v) {
    reset();
    vcCloseCreate();
    VC.voice = v.id;
    vcStore(VC_VOICE_KEY, v.id);
    vcError(wantShare && v.status === "private" ? "Your voice was created, but it could not be shared because the sample was not saved. It stays private." : "");
    vcEl("vcTabs").querySelector('[data-f="mine"]').click();
    return vcLoadOptions(false);
  }).catch(function(e) {
    reset();
    vcErrIn("vcCErr", e.message);
  });
}

function vcOpenManage(id) {
  var v = vcById(id);
  if (!v) return;
  VC.manage = id;
  vcErrIn("vcMErr", "");
  vcEl("vcMId").textContent = v.id;
  vcEl("vcMTitle").textContent = v.name;
  vcEl("vcMAvatar").src = v.avatar_url;
  vcEl("vcMStatus").textContent = VC_STATUS[v.status] || "";
  vcEl("vcMStatus").className = "vc-tag " + v.status;
  var shared = v.status === "pending" || v.status === "public";
  vcEl("vcMShare").textContent = shared ? "Stop sharing" : "Share with community";
  vcEl("vcMShare").style.display = shared || v.preview_url ? "" : "none";
  vcEl("vcMConsentLine").style.display = !shared && v.preview_url ? "" : "none";
  vcEl("vcMConsent").checked = false;
  vcEl("vcManageModal").classList.add("open");
}

function vcCloseManage() {
  vcEl("vcManageModal").classList.remove("open");
}

function vcShareVoice() {
  var v = vcById(VC.manage), share = !(v.status === "pending" || v.status === "public");
  if (share && !vcEl("vcMConsent").checked) {
    vcErrIn("vcMErr", "Please tick the permission box.");
    return;
  }
  vcApi("/studio/api/voice-changer/voices/" + v.id + "/share", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      share: share,
      consent: share
    })
  }).then(function() {
    vcCloseManage();
    return vcLoadOptions(false);
  }).catch(function(e) {
    vcErrIn("vcMErr", e.message);
  });
}

function vcDeleteVoice() {
  var id = VC.manage;
  stConfirm("Delete this voice? Anyone using it will lose access. This cannot be undone.", function() {
    vcApi("/studio/api/voice-changer/voices/" + id, {
      method: "DELETE"
    }).then(function() {
      if (VC.voice === id) {
        vcStopLive();
        VC.voice = null;
      }
      return vcLoadOptions(false);
    }).catch(function(e) {
      vcError(e.message);
    });
  }, {
    title: "Delete voice",
    confirmLabel: "Delete voice"
  });
  vcCloseManage();
}

function vcSetMode(mode) {
  if (mode !== "live") vcStopLive(); else vcStopRecord();
  VC.mode = mode;
  vcError("");
  vcEl("vcModeLive").className = mode === "live" ? "active" : "";
  vcEl("vcModeFile").className = mode === "file" ? "active" : "";
  vcEl("vcLiveBox").style.display = mode === "live" ? "" : "none";
  vcEl("vcFileBox").style.display = mode === "file" ? "" : "none";
}

function vcModelChanged(sel) {
  VC.model = sel.value;
  Array.prototype.forEach.call(document.querySelectorAll(".vc-model"), function(s) {
    s.value = VC.model;
  });
  vcRenderPrice();
  vcSettingChanged();
}

function vcSettingChanged() {
  if (VC.state === "live" || VC.state === "connecting") {
    VC.restart = true;
    vcStopLive(true);
  }
}

function vcHearChanged() {
  var on = vcEl("vcHear").checked;
  vcEl("vcHearLbl").textContent = on ? "On" : "Off";
  if (VC.gain) VC.gain.gain.value = on ? 1 : 0;
}

function vcRenderBar() {
  var live = VC.state === "live";
  vcEl("vcMainPill").classList.toggle("live", live);
  var btn = vcEl("vcGoBtn");
  btn.innerHTML = VC.state === "idle" ? "&#9654;" : "&#9632;";
  btn.disabled = VC.state === "stopping";
  var label = {
    idle: "Start voice changer",
    connecting: "Connecting…",
    live: "Voice changer active",
    stopping: "Finishing the last clip…"
  }[VC.state];
  vcEl("vcGoKicker").textContent = label;
  var sb = vcEl("vcStartBtn");
  if (sb) {
    sb.textContent = {
      idle: "Start voice changer",
      connecting: "Connecting…",
      live: "Stop",
      stopping: "Finishing the last clip…"
    }[VC.state];
    sb.disabled = VC.state === "stopping";
  }
  btn.setAttribute("aria-label", label);
  var v = vcVoice();
  vcEl("vcGoVoice").innerHTML = (v.avatar_url ? '<img src="' + v.avatar_url + '" alt="">' : "") + escapeHtml(v.name);
  var pn = vcEl("vcPickName");
  if (pn) pn.textContent = v.name;
}

function vcToggleLive() {
  if (VC.state === "idle") vcStartLive(); else vcStopLive();
}

var VC_WORKLET = [ "class VcCapture extends AudioWorkletProcessor{", " constructor(){super();this.step=sampleRate/16000;this.pos=0;this.sum=0;this.n=0;this.out=new Int16Array(1600);this.len=0;this.peak=0}", " process(inputs){const ch=inputs[0]&&inputs[0][0];if(!ch)return true;", "  for(let i=0;i<ch.length;i++){this.sum+=ch[i];this.n++;this.pos+=1;", "   while(this.pos>=this.step){const v=Math.max(-1,Math.min(1,this.n?this.sum/this.n:ch[i]));this.pos-=this.step;", "    this.out[this.len++]=v*32767;this.peak=Math.max(this.peak,Math.abs(v));", "    if(this.pos<this.step){this.sum=0;this.n=0}", "    if(this.len===1600){this.port.postMessage({pcm:this.out.buffer,peak:this.peak},[this.out.buffer]);", "     this.out=new Int16Array(1600);this.len=0;this.peak=0}}}", "  return true}}", "registerProcessor('vc-capture',VcCapture);" ].join("\n");

function vcStartLive() {
  if (VC.state !== "idle" || !VC.voices.length) return;
  vcError("");
  var AC = window.AudioContext || window.webkitAudioContext;
  if (!AC || !window.AudioWorkletNode || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    vcError("Microphone recording is not supported in this browser.");
    return;
  }
  if (VC.preview) {
    vcStopPreview();
    vcRenderGrid();
  }
  var run = ++VC.run;
  VC.state = "connecting";
  VC.chunks = [];
  VC.billed = 0;
  VC.restart = false;
  VC.ac = new AC;
  VC.ac.resume();
  VC.gain = VC.ac.createGain();
  VC.gain.gain.value = vcEl("vcHear").checked ? 1 : 0;
  VC.gain.connect(VC.ac.destination);
  VC.playAt = 0;
  vcEl("vcStatus").textContent = "";
  vcRenderBar();
  VC.watch = setInterval(function() {
    if (!vcEl("vstVcPane").offsetParent) vcStopLive();
  }, 1e3);
  var url = URL.createObjectURL(new Blob([ VC_WORKLET ], {
    type: "application/javascript"
  }));
  navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true
    }
  }).then(function(stream) {
    if (run !== VC.run || VC.state !== "connecting") {
      stream.getTracks().forEach(function(t) {
        t.stop();
      });
      return;
    }
    VC.stream = stream;
    return VC.ac.audioWorklet.addModule(url).then(function() {
      URL.revokeObjectURL(url);
      if (run === VC.run && VC.state === "connecting") vcOpenSocket(run);
    });
  }).catch(function() {
    if (run !== VC.run) return;
    vcError("Microphone permission denied.");
    vcFinishLive(run);
  });
}

function vcOpenSocket(run) {
  var ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/studio/api/voice-changer/live?voice=" + encodeURIComponent(VC.voice) + "&model=" + encodeURIComponent(VC.model) + "&max_segment_ms=" + vcEl("vcResponse").value);
  ws.binaryType = "arraybuffer";
  VC.ws = ws;
  var ready = false, done = false;
  ws.onmessage = function(e) {
    if (run !== VC.run) return;
    if (typeof e.data !== "string") {
      vcPlay(e.data);
      return;
    }
    var m = JSON.parse(e.data);
    if (m.type === "session.ready") {
      ready = true;
      VC.state = "live";
      vcRenderBar();
      vcEl("vcStatus").textContent = "Start speaking.";
      VC.src = VC.ac.createMediaStreamSource(VC.stream);
      VC.node = new AudioWorkletNode(VC.ac, "vc-capture");
      VC.node.port.onmessage = function(ev) {
        vcEl("vcMeter").style.width = Math.min(100, Math.round(ev.data.peak * 140)) + "%";
        if (VC.state === "live" && ws.readyState === 1) ws.send(ev.data.pcm);
      };
      VC.src.connect(VC.node);
      VC.node.connect(VC.ac.destination);
    } else if (m.type === "segment.done") {
      VC.billed += m.input_seconds;
      vcEl("vcStatus").textContent = "{secs}s converted · about {cost}".replace("{secs}", VC.billed.toFixed(1)).replace("{cost}", "$" + (VC.billed / 60 * vcPerMinute()).toFixed(4));
    } else if (m.type === "session.done") {
      done = true;
      VC.finalCost = m.cost_usd;
      vcEl("vcStatus").textContent = "Session ended: {secs}s converted, charged {cost}.".replace("{secs}", m.billed_input_seconds.toFixed(1)).replace("{cost}", "$" + m.cost_usd.toFixed(4));
    } else if (m.type === "error") {
      done = true;
      vcError(m.message);
    }
  };
  ws.onclose = function(e) {
    if (run !== VC.run) return;
    if (!done && VC.state !== "stopping") vcError(e.reason || (ready ? "The connection was lost." : "Could not start the voice changer. Try again."));
    vcFinishLive(run);
  };
}

function vcPlay(buf) {
  if (!VC.ac || !buf.byteLength) return;
  var pcm = new Int16Array(buf);
  VC.chunks.push(pcm);
  var a = VC.ac.createBuffer(1, pcm.length, 16e3), ch = a.getChannelData(0);
  for (var i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
  var s = VC.ac.createBufferSource();
  s.buffer = a;
  s.connect(VC.gain);
  VC.playAt = Math.max(VC.playAt, VC.ac.currentTime + .05);
  s.start(VC.playAt);
  VC.playAt += a.duration;
}

function vcReleaseMic() {
  if (VC.node) {
    VC.node.port.onmessage = null;
    VC.node.disconnect();
    VC.node = null;
  }
  if (VC.src) {
    VC.src.disconnect();
    VC.src = null;
  }
  if (VC.stream) {
    VC.stream.getTracks().forEach(function(t) {
      t.stop();
    });
    VC.stream = null;
  }
  vcEl("vcMeter").style.width = "0";
}

function vcStopLive(keepRestart) {
  if (!keepRestart) VC.restart = false;
  if (VC.state === "idle" || VC.state === "stopping") return;
  var run = VC.run, ws = VC.ws, wasLive = VC.state === "live";
  VC.state = "stopping";
  vcReleaseMic();
  vcRenderBar();
  if (wasLive && ws && ws.readyState === 1) {
    ws.send(JSON.stringify({
      type: "end"
    }));
    setTimeout(function() {
      if (run === VC.run && VC.state === "stopping") ws.close();
    }, 3e4);
  } else if (ws && ws.readyState < 2) {
    ws.close();
  } else vcFinishLive(run);
}

function vcFinishLive(run) {
  if (run !== VC.run || VC.state === "idle") return;
  vcReleaseMic();
  clearInterval(VC.watch);
  var ac = VC.ac, tail = ac ? Math.max(0, VC.playAt - ac.currentTime) : 0, restart = VC.restart;
  if (ac) setTimeout(function() {
    ac.close();
  }, restart ? 0 : tail * 1e3 + 200);
  if (VC.billed > 0) vcAddResult(vcWav(VC.chunks), vcVoice().name, "live session", "wav");
  VC.ac = null;
  VC.gain = null;
  VC.ws = null;
  VC.chunks = [];
  VC.state = "idle";
  VC.restart = false;
  vcRenderBar();
  if (restart) vcStartLive();
}

function vcWav(chunks) {
  var n = chunks.reduce(function(a, c) {
    return a + c.length;
  }, 0), h = new DataView(new ArrayBuffer(44));
  function str(o, s) {
    for (var i = 0; i < s.length; i++) h.setUint8(o + i, s.charCodeAt(i));
  }
  str(0, "RIFF");
  h.setUint32(4, 36 + n * 2, true);
  str(8, "WAVE");
  str(12, "fmt ");
  h.setUint32(16, 16, true);
  h.setUint16(20, 1, true);
  h.setUint16(22, 1, true);
  h.setUint32(24, 16e3, true);
  h.setUint32(28, 32e3, true);
  h.setUint16(32, 2, true);
  h.setUint16(34, 16, true);
  str(36, "data");
  h.setUint32(40, n * 2, true);
  return new Blob([ h.buffer ].concat(chunks), {
    type: "audio/wav"
  });
}

function vcAddResult(blob, voiceName, detail, ext) {
  var url = URL.createObjectURL(blob), item = document.createElement("div");
  item.className = "vc-result";
  item.innerHTML = '<div class="t"><span>' + escapeHtml(voiceName + " · " + detail) + "</span>" + '<a href="' + url + '" download="voice-' + escapeHtml(voiceName.toLowerCase()) + "." + ext + '">Download</a></div>' + '<audio controls preload="metadata" src="' + url + '"></audio>';
  vcEl("vcResults").insertBefore(item, vcEl("vcResults").firstChild);
}

function vcSetPlayer(id, blob) {
  var a = vcEl(id);
  if (a.src) URL.revokeObjectURL(a.src);
  if (blob) {
    a.src = URL.createObjectURL(blob);
    a.style.display = "block";
    a.style.width = "100%";
    a.style.marginTop = "8px";
  } else {
    a.removeAttribute("src");
    a.style.display = "none";
  }
}

function vcSetSource(blob) {
  VC.recBlob = blob;
  vcSetPlayer("vcSource", blob);
  var n = vcEl("vcClipName");
  if (n) n.textContent = blob ? blob.name || "Recorded clip" : "Add your clip";
}

function vcFileChosen() {
  vcError("");
  vcSetSource(vcEl("vcFile").files[0] || null);
}

function vcStopRecord() {
  if (VC.rec && VC.rec.state !== "inactive") VC.rec.stop();
}

function vcToggleRecord(target) {
  if (VC.rec && VC.rec.state !== "inactive") {
    vcStopRecord();
    return;
  }
  var sample = target === "sample", report = sample ? function(m) {
    vcErrIn("vcCErr", m);
  } : vcError;
  report("");
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    report("Microphone recording is not supported in this browser.");
    return;
  }
  navigator.mediaDevices.getUserMedia({
    audio: true
  }).then(function(stream) {
    var parts = [], mr = new MediaRecorder(stream), btn = vcEl(sample ? "vcCRecBtn" : "vcRecBtn");
    var limit = setTimeout(function() {
      vcStopRecord();
    }, sample ? 118e3 : 295e3);
    VC.rec = mr;
    mr.ondataavailable = function(e) {
      if (e.data.size) parts.push(e.data);
    };
    mr.onstop = function() {
      clearTimeout(limit);
      stream.getTracks().forEach(function(t) {
        t.stop();
      });
      btn.textContent = "Record";
      var blob = new Blob(parts, {
        type: mr.mimeType || "audio/webm"
      });
      vcEl(sample ? "vcCFile" : "vcFile").value = "";
      if (sample) vcSetSample(blob); else vcSetSource(blob);
    };
    mr.start();
    btn.textContent = "Stop recording";
  }).catch(function() {
    report("Microphone permission denied.");
  });
}

function vcConvert() {
  vcError("");
  if (!VC.recBlob) {
    vcError("Choose an audio file or record one first.");
    return;
  }
  var btn = vcEl("vcConvertBtn");
  btn.disabled = true;
  btn.textContent = "Converting…";
  var voiceName = vcVoice().name, fd = new FormData;
  fd.append("file", VC.recBlob, VC.recBlob.name || "recording.webm");
  fd.append("voice", VC.voice);
  fd.append("model", VC.model);
  function reset() {
    btn.disabled = false;
    btn.textContent = "Change voice";
  }
  fetch("/studio/api/voice-changer/convert", {
    method: "POST",
    body: fd
  }).then(function(r) {
    if (!r.ok) return r.json().then(function(d) {
      reset();
      vcError(d.error && d.error.message || "Conversion failed.");
    });
    var cost = Number(r.headers.get("x-llmrouter-cost-usd") || 0);
    return r.blob().then(function(b) {
      reset();
      vcAddResult(b, voiceName, "$" + cost.toFixed(4), "mp3");
    });
  }).catch(function() {
    reset();
    vcError("Network error — try again.");
  });
}
