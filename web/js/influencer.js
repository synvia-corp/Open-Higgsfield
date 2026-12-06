/* AI Influencer: build a character from choices, make the picture, then put the same person in new scenes. */
(function() {
  var $ = function(id) { return document.getElementById(id); };
  var data = window.OH_INFLUENCER.tabs;
  var picks = {}, custom = "", tab = data[0].id, current = "";
  var catalog = [], busy = false;
  var LIKED = ["seedream", "nano", "gpt-image", "flux", "qwen"];

  function el(tag, attrs, kids) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function(k) {
      if (k === "text") node.textContent = attrs[k];
      else if (k === "class") node.className = attrs[k];
      else if (k.slice(0, 2) === "on") node.addEventListener(k.slice(2), attrs[k]);
      else node.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function(c) { if (c) node.appendChild(c); });
    return node;
  }
  function api(method, url, body) {
    return fetch(url, { method: method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined })
      .then(function(r) { return r.json().catch(function() { return {}; }).then(function(d) { return { ok: r.ok, d: d }; }); });
  }
  function message(res, fallback) { return res.d && res.d.error && (res.d.error.message || res.d.error) || fallback; }
  function say(id, text, bad) { var n = $(id); n.textContent = text || ""; n.classList.toggle("err", !!bad); }
  function usd(x) { return x < 0.01 ? "$" + x.toFixed(4) : "$" + x.toFixed(2); }
  function lock(on) { busy = on; ["ijCreate", "ijScene", "ijShuffle", "ijReset"].forEach(function(id) { $(id).disabled = on; }); }

  // ── the builder ──────────────────────────────────────────────────────────
  function words() {
    var out = [];
    data.forEach(function(t) { t.groups.forEach(function(g) {
      var o = g.options[picks[g.id]];
      if (o && o[1]) out.push(o[1]);
    }); });
    return out;
  }
  function buildPrompt() {
    var shotGroup = data[2].groups.filter(function(g) { return g.id === "shot"; })[0];
    var shot = picks.shot !== undefined ? shotGroup.options[picks.shot][1] : "portrait";
    var list = words().filter(function(w) { return w !== shot; });
    return "Photorealistic " + shot + " photograph of an AI influencer, " + list.join(", ") + (custom.trim() ? ", " + custom.trim() : "") +
      ", natural skin texture, sharp focus, highly detailed";
  }
  function renderTabs() {
    var box = $("ijTabs");
    box.textContent = "";
    data.forEach(function(t) {
      box.appendChild(el("button", { type: "button", class: "ij-tab" + (t.id === tab ? " on" : ""), text: t.label, onclick: function() { tab = t.id; renderTabs(); renderGroups(); } }));
    });
  }
  function renderGroups() {
    var box = $("ijGroups");
    box.textContent = "";
    data.filter(function(t) { return t.id === tab; })[0].groups.forEach(function(g) {
      var chips = el("div", { class: "ij-chips" });
      g.options.forEach(function(o, i) {
        chips.appendChild(el("button", { type: "button", class: "ij-chip" + (picks[g.id] === i ? " on" : ""), text: o[0], onclick: function() {
          picks[g.id] = picks[g.id] === i ? undefined : i;
          renderGroups(); renderSummary();
        } }));
      });
      box.appendChild(el("div", { class: "ij-group" }, [el("div", { class: "ij-label", text: g.label }), chips]));
    });
  }
  function renderSummary() {
    var tags = [];
    data.forEach(function(t) { t.groups.forEach(function(g) { if (picks[g.id] !== undefined) tags.push(g.options[picks[g.id]][0]); }); });
    $("ijSummary").textContent = tags.length ? tags.join(" · ") : "Nothing chosen yet: pick a few things, or shuffle.";
  }
  $("ijShuffle").onclick = function() {
    data.forEach(function(t) { t.groups.forEach(function(g) { picks[g.id] = Math.floor(Math.random() * g.options.length); }); });
    renderGroups(); renderSummary();
  };
  $("ijReset").onclick = function() { picks = {}; $("ijCustom").value = ""; custom = ""; renderGroups(); renderSummary(); };
  $("ijCustom").oninput = function() { custom = this.value; };

  // ── models ───────────────────────────────────────────────────────────────
  function hosts(mode) {
    var out = [];
    catalog.forEach(function(row) {
      (row.providers || []).forEach(function(p) {
        if ((p.modes || []).indexOf(mode) >= 0) out.push({ slug: p.slug, key: row.key, text: row.label + " · " + p.provider + (p.price ? " · " + p.price : ""), p: p });
      });
    });
    return out;
  }
  function fillModels(id, mode) {
    var box = $(id), list = hosts(mode), best = null;
    box.textContent = "";
    LIKED.some(function(name) { return list.some(function(h) { if (String(h.key).toLowerCase().indexOf(name) >= 0) { best = h; return true; } }); });
    list.forEach(function(h) { var o = el("option", { value: h.slug, text: h.text }); if (best && h.slug === best.slug) o.selected = true; box.appendChild(o); });
    if (!list.length) box.appendChild(el("option", { value: "", text: "No model with this ability is available" }));
  }
  function hostOf(mode, slug) { return hosts(mode).filter(function(h) { return h.slug === slug; })[0]; }
  function options(mode, slug) {
    var h = hostOf(mode, slug), p = h ? h.p : {}, out = {};
    var tiers = p.img_tiers || [], quals = p.img_qualities || [];
    if (tiers.length > 1) out.resolution = tiers[0];
    if (quals.length > 1) out.quality = quals.indexOf("medium") >= 0 ? "medium" : quals[0];
    return out;
  }
  function quote(body) {
    var q = "kind=image&model=" + encodeURIComponent(body.model) + "&aspect_ratio=" + encodeURIComponent(body.aspect_ratio) + "&n=1" +
      (body.resolution ? "&img_resolution=" + encodeURIComponent(body.resolution) : "") + (body.quality ? "&img_quality=" + encodeURIComponent(body.quality) : "");
    return fetch("/studio/api/estimate?" + q).then(function(r) { return r.json(); }).then(function(d) { return d && d.available ? d.total : null; }, function() { return null; });
  }

  // ── making pictures ──────────────────────────────────────────────────────
  function make(body, statusId, done) {
    if (!body.model) { say(statusId, "Pick a model first.", true); return; }
    lock(true);
    say(statusId, "Checking the price…");
    quote(body).then(function(cost) {
      if (!confirm("Make this picture?" + (cost !== null ? " Estimated cost: about " + usd(cost) + "." : "") + " It is billed to your API key like the same picture on the Image page.")) { say(statusId, ""); return null; }
      say(statusId, "Making the picture…");
      return api("POST", "/studio/api/generate/image", body).then(function(res) {
        if (!res.ok) throw new Error(message(res, "Could not make the picture."));
        var url = res.d.data && res.d.data[0] && res.d.data[0].url;
        if (!url) throw new Error("No picture came back.");
        say(statusId, "");
        done(url);
      });
    }).catch(function(err) { say(statusId, err.message, true); }).then(function() { lock(false); });
  }
  $("ijCreate").onclick = function() {
    var model = $("ijModel").value, ratio = $("ijRatio").value;
    var body = Object.assign({ model: model, prompt: buildPrompt(), n: 1, aspect_ratio: ratio, studio_tool: "ai_influencer" }, options("text_to_image", model));
    make(body, "ijStatus", function(url) { choose(url); loadGallery(); });
  };
  $("ijScene").onclick = function() {
    var text = $("ijSceneText").value.trim();
    if (!current) { say("ijSceneStatus", "Make or pick a character first.", true); return; }
    if (!text) { say("ijSceneStatus", "Describe the scene first.", true); return; }
    var model = $("ijSceneModel").value;
    var body = Object.assign({ model: model, n: 1, aspect_ratio: $("ijRatio").value, studio_tool: "ai_influencer",
      prompt: "The same person as in the reference photo: keep the same face, hair and features. " + text,
      input_references: [{ type: "image_url", image_url: { url: current } }] }, options("reference_to_image", model));
    make(body, "ijSceneStatus", function(url) { choose(url); loadGallery(); });
  };

  // ── the picture and the gallery ──────────────────────────────────────────
  function choose(url) {
    current = url;
    var box = $("ijPreview");
    box.textContent = "";
    box.appendChild(el("img", { src: url, alt: "Your AI influencer" }));
    box.appendChild(el("a", { href: url, download: "ai-influencer.png", class: "ij-dl", text: "Download" }));
    $("ijScenes").hidden = false;
    Array.prototype.forEach.call($("ijGallery").children, function(f) { f.classList.toggle("on", f.dataset.url === url); });
  }
  function loadGallery() {
    api("GET", "/studio/api/history?tool=ai_influencer&kind=image&limit=48").then(function(res) {
      var items = (res.ok && res.d.items || []).filter(function(it) { return it.media_urls && it.media_urls.length; });
      var box = $("ijGallery");
      box.textContent = "";
      $("ijGalleryTitle").hidden = !items.length;
      items.forEach(function(it) {
        var url = it.media_urls[0];
        var fig = el("button", { type: "button", class: "ij-thumb" + (url === current ? " on" : ""), "data-url": url, title: "Use this character", onclick: function() { choose(url); } }, [el("img", { src: url, alt: "", loading: "lazy" })]);
        box.appendChild(fig);
      });
    });
  }

  function start() {
    renderTabs(); renderGroups(); renderSummary(); loadGallery();
    fetch("/studio/api/catalog?kind=image").then(function(r) { return r.json(); }).then(function(d) { return d.models || []; }, function() { return []; }).then(function(models) {
      catalog = models;
      fillModels("ijModel", "text_to_image");
      fillModels("ijSceneModel", "reference_to_image");
    });
  }
  document.addEventListener("DOMContentLoaded", start);
  if (document.readyState !== "loading") start();
})();
