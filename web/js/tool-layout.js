function tlSetRTab(btn, t, byUser) {
  var g = btn.closest ? btn.closest(".tl-grid") : btn;
  if (!g) return;
  g.setAttribute("data-tab", t);
  if (byUser !== false) g.setAttribute("data-chosen", "1");
}

function tlSyncModel() {
  Array.prototype.forEach.call(document.querySelectorAll(".tl-hero[data-model]"), function(h) {
    var sel = document.getElementById(h.getAttribute("data-model")), ml = h.querySelector(".tl-ml");
    if (!sel || !ml) return;
    var o = sel.options[sel.selectedIndex];
    if (h.hasAttribute("data-big") && o) {
      var grp = o.parentNode.tagName === "OPTGROUP" ? o.parentNode.label : o.textContent;
      h.querySelector(".st-mname").textContent = grp;
      h.querySelector(".st-msub").textContent = o.getAttribute("data-name") || "";
      ml.style.display = "none";
      var hint = document.getElementById("evClipHint"), m = /(\d+(?:\.\d+)?)s/.exec(o.getAttribute("data-meta") || "");
      if (hint) hint.textContent = m ? "Video duration: up to {n} seconds".replace("{n}", m[1]) : "";
    } else {
      ml.textContent = o ? o.textContent.replace(/\s+[—–-]\s+.*$/, "") : "";
    }
    var ch = h.querySelector(".st-change");
    if (ch) ch.style.display = sel.options.length > 1 ? "" : "none";
  });
}

function tlPlaceDD(dd) {
  var panel = dd.closest(".tl-left");
  if (!panel) return;
  var r = panel.getBoundingClientRect(), top = Math.max(72, r.top);
  dd.style.position = "fixed";
  dd.style.left = r.right + 10 + "px";
  dd.style.top = top + "px";
  dd.style.bottom = "auto";
  dd.style.maxHeight = "calc(100vh - " + (top + 16) + "px)";
}

(function() {
  Array.prototype.forEach.call(document.querySelectorAll(".tl-hero[data-model]"), function(h) {
    var sel = document.getElementById(h.getAttribute("data-model"));
    if (!sel) return;
    sel.addEventListener("change", tlSyncModel);
    new MutationObserver(tlSyncModel).observe(sel, {
      childList: true,
      subtree: true,
      characterData: true
    });
  });
  tlSyncModel();
})();

function tlDefaultTab(viewId) {
  setTimeout(function() {
    var v = document.getElementById(viewId);
    if (!v) return;
    var g = v.querySelector(".tl-grid");
    if (!g || g.getAttribute("data-chosen")) return;
    g.setAttribute("data-tab", v.querySelector(".studio-gallery").children.length ? "history" : "how");
  }, 1500);
}

function tlOpenPick(selId, ev) {
  if (ev) {
    ev.stopPropagation();
    ev.preventDefault();
  }
  var sel = document.getElementById(selId);
  if (!sel) return;
  var mini = document.getElementById(selId + "Btn");
  if (mini) {
    mini.click();
    return;
  }
  var dd = document.getElementById("tlDD");
  if (!dd) {
    dd = document.createElement("div");
    dd.id = "tlDD";
    document.body.appendChild(dd);
    document.addEventListener("click", function(e) {
      if (!e.target.closest("#tlDD")) dd.classList.remove("open");
    });
    document.addEventListener("keydown", function(e) {
      if (e.key === "Escape") dd.classList.remove("open");
    });
  }
  if (dd.classList.contains("open") && dd.getAttribute("data-for") === selId) {
    dd.classList.remove("open");
    return;
  }
  dd.setAttribute("data-for", selId);
  var list = document.createElement("div");
  list.className = "studio-dd-list";
  Array.prototype.forEach.call(sel.options, function(o, i) {
    if (o.disabled) return;
    var parts = o.textContent.split(/\s+[—–]\s+/), name = parts.shift();
    var h = 0;
    for (var k = 0; k < name.length; k++) {
      h = (h * 31 + name.charCodeAt(k)) % 360;
    }
    var row = document.createElement("div");
    row.className = "studio-dd-item" + (i === sel.selectedIndex ? " sel" : "");
    row.innerHTML = '<div class="studio-dd-ico">' + (name.replace(/[^A-Za-z0-9]/g, "").charAt(0) || "?").toUpperCase() + "</div>" + '<div class="studio-dd-main"><div class="studio-dd-name"></div><div class="studio-dd-chips">' + parts.map(function(p) {
      return '<span class="studio-dd-chip"></span>';
    }).join("") + "</div></div>" + '<svg class="studio-dd-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
    row.querySelector(".studio-dd-name").textContent = name;
    Array.prototype.forEach.call(row.querySelectorAll(".studio-dd-chip"), function(c, n) {
      c.textContent = parts[n];
    });
    row.onclick = function() {
      sel.selectedIndex = i;
      sel.dispatchEvent(new Event("change", {
        bubbles: true
      }));
      tlSyncModel();
      dd.classList.remove("open");
    };
    list.appendChild(row);
  });
  dd.innerHTML = "";
  dd.appendChild(list);
  var panel = sel.closest(".tl-left, .act-floating, .vst-left"), r = (panel || sel).getBoundingClientRect(), top = Math.max(72, r.top);
  dd.style.left = r.right + 10 + "px";
  dd.style.top = top + "px";
  dd.style.maxHeight = "calc(100vh - " + (top + 16) + "px)";
  dd.classList.add("open");
}

(function() {
  [ "actModel" ].forEach(function(id) {
    var sel = document.getElementById(id), tile = sel && sel.closest(".st-tile");
    if (!tile) return;
    tile.classList.add("pretty");
    tile.addEventListener("click", function(e) {
      tlOpenPick(id, e);
    });
  });
})();
