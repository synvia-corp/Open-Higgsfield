(function() {
  var root = document.documentElement, mq = window.matchMedia("(max-width:980px)");
  var card = document.querySelector("#stGenView .studio-card");
  if (!card) return;
  var q = function(s) {
    return document.querySelector(s);
  };
  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html) e.innerHTML = html;
    return e;
  }
  function button(label, fn, cls) {
    var b = el("button", cls);
    b.type = "button";
    b.textContent = label;
    b.onclick = function(ev) {
      ev.stopPropagation();
      fn();
    };
    return b;
  }
  function sheet(open) {
    root.classList.toggle("m-sheet", open);
    if (open) card.scrollTop = 0;
  }
  var head = el("div", "mc-head"), title = el("span");
  title.textContent = "Settings";
  head.appendChild(title);
  head.appendChild(button("Done", function() {
    sheet(false);
  }));
  var chips = el("div", "mc-chips");
  var cMedia = button("", function() {
    sheet(true);
  });
  var cModel = button("", function() {
    sheet(true);
    setTimeout(function() {
      stToggleDD();
    }, 0);
  });
  var cSet = button("", function() {
    sheet(true);
  });
  [ cMedia, cModel, cSet ].forEach(function(b) {
    chips.appendChild(b);
  });
  card.appendChild(head);
  card.appendChild(chips);
  var dim = el("div", "mc-dim");
  dim.onclick = function() {
    sheet(false);
  };
  document.body.appendChild(dim);
  function shown(id) {
    var s = document.getElementById(id);
    if (!s) return null;
    var wrap = s.closest("label,.studio-imgsel") || s;
    return wrap.style.display === "none" || s.style.display === "none" ? null : s;
  }
  function set(b, text) {
    if (b.textContent !== text) b.textContent = text;
  }
  function refresh() {
    var n = card.querySelectorAll(".st-choose button.filled").length;
    set(cMedia, "+ Image" + (n ? " ✓" : ""));
    var m = q("#stModelLbl");
    set(cModel, (m && m.textContent || "—") + " ▾");
    var parts = [ "stAspect", "stDuration", "stResolution" ].map(shown).filter(Boolean).map(function(s) {
      var o = s.options[s.selectedIndex];
      return o ? o.text : s.value;
    });
    var count = shown("stN");
    if (count && count.value > 1) parts.push("×" + count.value);
    set(cSet, (parts.join(" · ") || "Settings") + " ▾");
    root.style.setProperty("--mc-h", root.classList.contains("m-sheet") ? root.style.getPropertyValue("--mc-h") : card.offsetHeight + "px");
  }
  var vv = window.visualViewport;
  function keyboard() {
    var kb = vv ? Math.max(0, window.innerHeight - vv.height - vv.offsetTop) : 0;
    var f = document.activeElement, typing = !!f && card.contains(f) && (f.isContentEditable || f.tagName === "TEXTAREA" || f.tagName === "INPUT" && !/checkbox|radio|file/.test(f.type));
    root.classList.toggle("m-typing", typing);
    if (typing) root.style.setProperty("--mc-bottom", kb + "px"); else root.style.removeProperty("--mc-bottom");
  }
  if (vv) {
    vv.addEventListener("resize", keyboard);
    vv.addEventListener("scroll", keyboard);
  }
  document.addEventListener("focusin", keyboard);
  document.addEventListener("focusout", function() {
    setTimeout(keyboard, 100);
  });
  var gen = document.getElementById("stGenBtn");
  if (gen) gen.addEventListener("click", function() {
    if (!root.classList.contains("m-compose")) return;
    setTimeout(function() {
      var err = document.getElementById("stErr");
      if (err && err.textContent && err.offsetHeight) return;
      stSetRTab("history", false);
      window.scrollTo(0, 0);
    }, 400);
  });
  var timer = null;
  function sync() {
    var on = mq.matches && root.getAttribute("data-st-kind") === "video" && root.getAttribute("data-st-grp") === "create";
    if (on === root.classList.contains("m-compose")) return;
    root.classList.toggle("m-compose", on);
    clearInterval(timer);
    if (on) {
      refresh();
      timer = setInterval(refresh, 400);
    } else root.classList.remove("m-sheet", "m-typing");
  }
  new MutationObserver(sync).observe(root, {
    attributes: true,
    attributeFilter: [ "data-st-kind", "data-st-grp" ]
  });
  if (mq.addEventListener) mq.addEventListener("change", sync);
  sync();
})();
