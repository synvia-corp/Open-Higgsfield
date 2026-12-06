/* Camera: choose a camera, lens, focal length and aperture; the choice is added to the prompt that is sent. What you
   typed stays as it is, and what is shown in your creations is what you typed. */
(function() {
  var KEY = "oh_camera";
  var GROUPS = [
    { id: "camera", label: "Camera", options: [
      ["Modular 8K digital", "shot on a modular 8K digital cinema camera"],
      ["Full-frame cine digital", "shot on a full-frame digital cinema camera"],
      ["Large format 70mm film", "shot on 70mm large-format film with fine grain"],
      ["Studio digital S35", "shot on a Super 35 digital cinema camera"],
      ["Classic 16mm film", "shot on 16mm film with visible grain"],
      ["Premium large format digital", "shot on a large-format digital cinema camera"] ] },
    { id: "lens", label: "Lens", options: [
      ["Creative tilt", "tilt lens with a slice of sharp focus"],
      ["Compact anamorphic", "compact anamorphic lens with oval bokeh and horizontal flares"],
      ["Extreme macro", "extreme macro lens"],
      ["70s cinema prime", "vintage 1970s cinema prime lens with soft contrast"],
      ["Classic anamorphic", "classic anamorphic lens with a wide cinematic look and blue streak flares"],
      ["Premium modern prime", "premium modern prime lens, clean and sharp"],
      ["Warm cinema prime", "warm cinema prime lens with golden tones"],
      ["Swirl bokeh portrait", "portrait lens with swirling bokeh"],
      ["Vintage prime", "vintage prime lens with gentle softness"],
      ["Halation diffusion", "diffusion filter with glowing highlights"] ] },
    { id: "focal", label: "Focal length", options: [
      ["8mm, ultra wide", "8mm ultra-wide angle"],
      ["14mm", "14mm wide angle"],
      ["24mm", "24mm wide angle"],
      ["35mm, like the human eye", "35mm focal length"],
      ["50mm, portrait", "50mm focal length"],
      ["85mm, tight portrait", "85mm tight portrait focal length"] ] },
    { id: "aperture", label: "Aperture", options: [
      ["f/1.4, shallow focus", "f/1.4 with shallow depth of field"],
      ["f/4, balanced", "f/4 with balanced depth of field"],
      ["f/11, deep focus", "f/11 with deep focus, everything sharp"] ] }
  ];
  var chosen = {};
  try { chosen = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { chosen = {}; }

  function sentence() {
    var parts = [];
    GROUPS.forEach(function(g) {
      var o = g.options[chosen[g.id]];
      if (o) parts.push(o[1]);
    });
    return parts.length ? "Cinematography: " + parts.join(", ") + "." : "";
  }
  function count() { return GROUPS.filter(function(g) { return g.options[chosen[g.id]]; }).length; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(chosen)); } catch (e) {} }

  /* the prompt that is sent: what you typed, then the camera */
  window.ohCameraPrompt = function(prompt) {
    var extra = sentence();
    return extra ? (prompt ? prompt + " " : "") + extra : prompt;
  };

  var button, panel, preview;
  function refresh() {
    var n = count();
    button.classList.toggle("st-chip-on", n > 0);
    button.querySelector("span").textContent = n ? "Camera · " + n : "Camera";
    preview.textContent = sentence() || "Nothing is added to your prompt.";
  }
  function build() {
    panel = document.createElement("div");
    panel.className = "oh-camera-panel";
    panel.style.display = "none";
    GROUPS.forEach(function(g) {
      var row = document.createElement("label");
      row.textContent = g.label;
      var select = document.createElement("select");
      select.appendChild(new Option("None", ""));
      g.options.forEach(function(o, i) { select.appendChild(new Option(o[0], String(i))); });
      select.value = g.options[chosen[g.id]] ? String(chosen[g.id]) : "";
      select.addEventListener("change", function() {
        if (select.value === "") delete chosen[g.id]; else chosen[g.id] = parseInt(select.value, 10);
        save();
        refresh();
      });
      row.appendChild(select);
      panel.appendChild(row);
    });
    preview = document.createElement("p");
    preview.className = "oh-camera-preview";
    panel.appendChild(preview);
    var clear = document.createElement("button");
    clear.type = "button";
    clear.className = "oh-camera-clear";
    clear.textContent = "Clear";
    clear.addEventListener("click", function() {
      chosen = {};
      save();
      Array.prototype.forEach.call(panel.querySelectorAll("select"), function(s) { s.value = ""; });
      refresh();
    });
    panel.appendChild(clear);
    document.body.appendChild(panel);
  }
  function place() {
    var r = button.getBoundingClientRect();
    panel.style.display = "block";
    var w = panel.offsetWidth, h = panel.offsetHeight;
    panel.style.left = Math.max(12, Math.min(r.left, window.innerWidth - w - 12)) + "px";
    var above = r.top - h - 8;
    panel.style.top = (above > 12 ? above : r.bottom + 8) + "px";
  }
  function init() {
    var chips = document.getElementById("stChips");
    if (!chips || document.getElementById("stCameraBtn")) return;
    button = document.createElement("button");
    button.type = "button";
    button.className = "st-chip";
    button.id = "stCameraBtn";
    button.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
      'stroke-linecap="round" stroke-linejoin="round"><path d="M23 7l-7 5 7 5V7z"/><rect x="1" y="5" width="15" height="14" rx="2"/></svg><span>Camera</span>';
    chips.appendChild(button);
    build();
    refresh();
    button.addEventListener("click", function(e) {
      e.stopPropagation();
      if (panel.style.display === "block") panel.style.display = "none"; else place();
    });
    document.addEventListener("click", function(e) {
      if (panel.style.display === "block" && !panel.contains(e.target)) panel.style.display = "none";
    });
    document.addEventListener("keydown", function(e) {
      if (e.key === "Escape") panel.style.display = "none";
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
