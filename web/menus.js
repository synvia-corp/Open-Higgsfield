(function() {
  var timer = null;
  function hideAll() {
    Array.prototype.forEach.call(document.querySelectorAll(".km-panel"), function(p) {
      p.style.display = "none";
    });
    Array.prototype.forEach.call(document.querySelectorAll("#vnav [data-kind].km-open"), function(b) {
      b.classList.remove("km-open");
    });
  }
  function show(kind, btn) {
    clearTimeout(timer);
    hideAll();
    var p = document.getElementById("km-" + kind);
    if (!p) return;
    p.style.display = "block";
    btn.classList.add("km-open");
    llmrKmModels(kind);
    var r = btn.getBoundingClientRect(), bar = document.querySelector(".topbar");
    p.style.left = Math.max(12, Math.min(r.left - 8, window.innerWidth - p.offsetWidth - 12)) + "px";
    p.style.top = (bar ? bar.getBoundingClientRect().bottom : r.bottom) + 4 + "px";
  }
  function later() {
    clearTimeout(timer);
    timer = setTimeout(hideAll, 160);
  }
  window.llmrKmInit = function() {
    [ "image", "video", "audio", "nsfw" ].forEach(function(k) {
      var b = document.querySelector('#vnav [data-kind="' + k + '"]'), p = document.getElementById("km-" + k);
      if (!b || !p || !window.matchMedia("(hover:hover)").matches) return;
      b.addEventListener("mouseenter", function() {
        show(k, b);
      });
      b.addEventListener("mouseleave", later);
      p.addEventListener("mouseenter", function() {
        clearTimeout(timer);
      });
      p.addEventListener("mouseleave", later);
    });
    document.addEventListener("keydown", function(e) {
      if (e.key === "Escape") hideAll();
    });
  };
  var MODE = {
    image: "text_to_image",
    video: "text_to_video"
  };
  var FAMILIES = {
    image: [ /gpt-image/i, /nano|gemini/i, /seedream/i, /flux/i, /imagen/i, /qwen/i, /hunyuan/i ],
    video: [ /seedance/i, /veo/i, /kling/i, /wan/i, /hailuo|minimax/i, /sora/i, /pixverse/i, /runway/i ]
  };
  function ver(l) {
    var m = (l || "").match(/(\d+(?:\.\d+)*)/);
    return m ? parseFloat(m[1]) : 0;
  }
  function pick(list, kind) {
    var out = [], left = list.filter(function(g) {
      return !/edit|unrestricted|erase|expand|vector|exp\d/i.test(g.label || "");
    });
    (FAMILIES[kind] || []).forEach(function(re) {
      var ms = left.filter(function(g) {
        return re.test(g.label || "");
      });
      if (!ms.length) return;
      ms.sort(function(a, b) {
        return ver(b.label) - ver(a.label) || a.label.length - b.label.length;
      });
      out.push(ms[0]);
      left = left.filter(function(g) {
        return g !== ms[0];
      });
    });
    return out.concat(left).slice(0, 5);
  }
  window.llmrKmModels = function(kind) {
    if (kind === "nsfw") {
      [ "image", "video" ].forEach(function(k) {
        kmFill("km-models-nsfw-" + k, k, true);
      });
      return;
    }
    kmFill("km-models-" + kind, kind, false);
  };
  function kmFill(boxId, kind, nsfw) {
    var box = document.getElementById(boxId);
    if (!box || box.getAttribute("data-done")) return;
    box.setAttribute("data-done", "1");
    var base = nsfw ? "/studio/nsfw" : "/studio";
    fetch("/studio/api/catalog?kind=" + kind + (nsfw ? "&nsfw=1" : "")).then(function(r) {
      return r.ok ? r.json() : {
        models: []
      };
    }).then(function(d) {
      var mode = MODE[kind], list = (d.models || []).filter(function(g) {
        return g.providers.some(function(p) {
          return p.modes.indexOf(mode) !== -1;
        });
      });
      (nsfw ? list.slice(0, 4) : pick(list, kind)).forEach(function(g) {
        var a = document.createElement("a");
        a.className = "km-item";
        a.href = base + "?kind=" + kind + "&tab=" + mode + "&model=" + encodeURIComponent(g.key);
        var ic = document.createElement("span");
        ic.className = "km-mico";
        ic.textContent = (g.label || "?").charAt(0).toUpperCase();
        var nm = document.createElement("span");
        nm.textContent = g.label;
        a.appendChild(ic);
        a.appendChild(nm);
        if (g.creator) {
          var c = document.createElement("span");
          c.className = "km-msub";
          c.textContent = g.creator;
          a.appendChild(c);
        }
        a.onclick = function(e) {
          llmrKmGo(e, kind, mode, g.key, base);
        };
        box.appendChild(a);
      });
    }).catch(function() {
      box.removeAttribute("data-done");
    });
  }
  window.llmrKmGo = function(e, kind, tab, model, base) {
    hideAll();
    base = base || "/studio";
    if (location.pathname === base && typeof stSetKind === "function" && !e.metaKey && !e.ctrlKey) {
      e.preventDefault();
      history.pushState({}, "", base + "?kind=" + kind + "&tab=" + tab);
      if (model && window.stWantModel) stWantModel(model, tab);
      if (kind === "audio") {
        stSetKind("voicestudio");
        try {
          vstSetSubtab(tab);
        } catch (_) {}
      } else stSetSubtab(kind, tab);
    }
  };
})();

llmrKmInit();
