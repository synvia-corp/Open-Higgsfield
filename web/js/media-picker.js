var MP = {
  tab: "uploads",
  sub: "recent",
  sort: "newest",
  cat: "all",
  tag: "",
  q: "",
  searching: false,
  items: [],
  offset: 0,
  more: false,
  loading: false,
  failed: false,
  seq: 0,
  opener: null,
  uploading: 0
};

var MP_RECENT = 20, MP_PAGE = 60;

var MP_CATS = {
  all: null,
  characters: [ "characters", "animals" ],
  locations: [ "scenes" ],
  props: [ "items", "costumes" ]
};

var MP_CAT_LABELS = {
  all: "All",
  characters: "Characters",
  locations: "Locations",
  props: "Props"
};

var MP_TYPE_LABELS = {
  characters: "Character",
  animals: "Character",
  scenes: "Location",
  items: "Prop",
  costumes: "Prop"
};

function mpSvg(d, size) {
  return '<svg width="' + (size || 16) + '" height="' + (size || 16) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' + 'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + d + "</svg>";
}

var MP_ICONS = {
  all: '<circle cx="12" cy="12" r="4"/><path d="M16 8v5a3 3 0 0 0 6 0v-1a10 10 0 1 0-4 8"/>',
  characters: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="10" r="3"/><path d="M6.5 18.5a6.5 6.5 0 0 1 11 0"/>',
  locations: '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
  props: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5L12 12l8-4.5M12 12v9"/>',
  sliders: '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.5"/><circle cx="8" cy="17" r="2.5"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  upload: '<path d="M12 15V4M7.5 8.5L12 4l4.5 4.5M5 20h14"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  edit: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  audio: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>'
};

function mpEl(id) {
  return document.getElementById(id);
}

function mpIsOpen() {
  return mpEl("mpPop").classList.contains("open");
}

function mpKinds() {
  return ST.kind === "video" && ST.mode === "reference_to_video" ? [ "image", "video", "audio" ] : [ "image" ];
}

function mpOpen(tab, opener) {
  stCloseMentionPop();
  if (MP.opener) MP.opener.classList.remove("mp-on");
  MP.opener = opener || null;
  if (MP.opener) MP.opener.classList.add("mp-on");
  mpEl("mpPop").classList.add("open");
  mpSetTab(tab);
}

function mpToggle(tab, opener) {
  if (mpIsOpen() && MP.tab === tab) mpClose(); else mpOpen(tab, opener);
}

function mpClose() {
  mpEl("mpPop").classList.remove("open");
  mpCloseMenu();
  if (MP.opener) MP.opener.classList.remove("mp-on");
  MP.opener = null;
}

function mpSetTab(tab) {
  MP.tab = tab;
  MP.sub = "recent";
  MP.cat = "all";
  MP.tag = "";
  MP.q = "";
  MP.searching = false;
  document.querySelectorAll("#mpPop .mp-tab").forEach(function(b) {
    var on = b.getAttribute("data-tab") === tab;
    b.classList.toggle("on", on);
    b.setAttribute("aria-selected", on);
  });
  if (MP.opener && MP.opener.id === "stAtBtn") MP.opener.classList.toggle("mp-on", tab === "elements");
  if (MP.opener && MP.opener.id === "stAddRef") MP.opener.classList.toggle("mp-on", tab === "uploads");
  mpRenderBar();
  mpRenderSide();
  mpLoad(true);
}

function mpRenderBar() {
  var bar = mpEl("mpBar"), html = "";
  mpCloseMenu();
  if (MP.tab === "uploads" || MP.tab === "generations") {
    html = [ "recent", "all" ].map(function(s) {
      return '<button type="button" class="mp-sub' + (MP.sub === s ? " on" : "") + '" onclick="mpSetSub(\'' + s + "')\">" + (s === "recent" ? "Recent" : "All") + "</button>";
    }).join("") + '<span class="mp-sp"></span>';
    if (MP.tab === "uploads") html += '<button type="button" class="mp-act" onclick="mpSortMenu(this)">' + mpSvg(MP_ICONS.sliders) + "Sort by</button>";
  } else if (MP.tab === "elements") {
    html = '<button type="button" class="mp-act mp-title" onclick="mpSourceMenu(this)"><span class="mp-ic">' + mpSvg(MP_ICONS.all, 14) + "</span>My elements" + mpSvg(MP_ICONS.down, 14) + '</button><span class="mp-sp"></span>' + '<button type="button" class="mp-act" onclick="mpFilterMenu(this)">' + mpSvg(MP_ICONS.sliders) + (MP.tag ? escapeHtml(EL_TAG_LABELS[MP.tag]) : "Filter") + "</button>" + (MP.searching ? '<input class="mp-search" id="mpSearch" placeholder="Search" oninput="MP.q=this.value;mpRenderGrid()"/>' : "") + '<button type="button" class="mp-act" onclick="mpToggleSearch()" aria-label="Search">' + mpSvg(MP_ICONS.search) + "</button>";
  }
  bar.innerHTML = html;
  if (MP.searching && mpEl("mpSearch")) {
    mpEl("mpSearch").value = MP.q;
    mpEl("mpSearch").focus();
  }
}

function mpRenderSide() {
  var side = mpEl("mpSide");
  side.classList.toggle("show", MP.tab === "elements");
  side.innerHTML = MP.tab !== "elements" ? "" : Object.keys(MP_CATS).map(function(c) {
    return '<button type="button" class="mp-cat' + (MP.cat === c && !MP.tag ? " on" : "") + '" onclick="mpSetCat(\'' + c + "')\">" + mpSvg(MP_ICONS[c], 17) + MP_CAT_LABELS[c] + "</button>";
  }).join("");
}

function mpSetSub(s) {
  MP.sub = s;
  mpRenderBar();
  mpLoad(true);
}

function mpSetCat(c) {
  MP.cat = c;
  MP.tag = "";
  mpRenderBar();
  mpRenderSide();
  mpRenderGrid();
}

function mpToggleSearch() {
  MP.searching = !MP.searching;
  MP.q = "";
  mpRenderBar();
  mpRenderGrid();
}

function mpCloseMenu() {
  mpEl("mpMenu").classList.remove("open");
}

function mpMenu(btn, rows) {
  var m = mpEl("mpMenu"), pop = mpEl("mpPop");
  if (m.classList.contains("open") && m.mpFor === btn) {
    mpCloseMenu();
    return;
  }
  m.mpFor = btn;
  m.innerHTML = "";
  rows.forEach(function(r) {
    var it = document.createElement(r.href ? "a" : "button");
    if (r.href) {
      it.href = r.href;
      it.target = "_blank";
    } else {
      it.type = "button";
      it.onclick = function() {
        mpCloseMenu();
        r.run();
      };
    }
    if (r.on) it.className = "on";
    it.textContent = r.label;
    m.appendChild(it);
  });
  m.classList.add("open");
  var b = btn.getBoundingClientRect(), p = pop.getBoundingClientRect();
  m.style.top = b.bottom - p.top + 4 + "px";
  m.style.left = Math.max(8, Math.min(b.left - p.left, p.width - m.offsetWidth - 8)) + "px";
}

function mpSortMenu(btn) {
  mpMenu(btn, [ [ "newest", "Newest" ], [ "oldest", "Oldest" ], [ "name", "Name" ] ].map(function(s) {
    return {
      label: s[1],
      on: MP.sort === s[0],
      run: function() {
        MP.sort = s[0];
        mpLoad(true);
      }
    };
  }));
}

function mpSourceMenu(btn) {
  mpMenu(btn, [ {
    label: "My elements",
    on: true,
    run: function() {}
  }, {
    label: "Manage in Assets",
    href: "/studio/assets"
  } ]);
}

function mpFilterMenu(btn) {
  mpMenu(btn, [ "" ].concat(ELEMENT_TAGS).map(function(t) {
    return {
      label: t ? EL_TAG_LABELS[t] : "All types",
      on: MP.tag === t,
      run: function() {
        MP.tag = t;
        MP.cat = "all";
        mpRenderBar();
        mpRenderSide();
        mpRenderGrid();
      }
    };
  }));
}

function mpLoad(reset, keep) {
  if (reset) {
    MP.offset = 0;
    MP.more = false;
    MP.failed = false;
    MP.seq++;
    MP.loading = false;
    if (!keep) {
      MP.items = [];
      mpEl("mpScroll").scrollTop = 0;
    }
  }
  if (MP.tab === "elements") {
    if (stElementsStale()) {
      MP.loading = true;
      mpRenderGrid();
      stLoadElements(function() {
        MP.loading = false;
        mpRenderGrid();
      });
    } else mpRenderGrid();
    return;
  }
  if (MP.loading) return;
  var seq = MP.seq, tab = MP.tab, all = MP.sub === "all", limit = all ? MP_PAGE : MP_RECENT;
  var url = "/studio/api/" + (tab === "uploads" ? "uploads" : "history") + "?limit=" + limit + "&offset=" + MP.offset;
  if (tab === "uploads" && all) url += "&sort=" + MP.sort;
  if (tab === "generations" && mpKinds().length === 1) url += "&kind=image";
  if (tab === "influencer") url = "/studio/api/history?tool=ai_influencer&limit=" + (limit = MP_PAGE) + "&offset=" + MP.offset;
  MP.loading = true;
  mpRenderGrid();
  fetch(url).then(function(r) {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }).then(function(d) {
    if (seq !== MP.seq) return;
    var rows = d.items || [];
    if (!MP.offset) MP.items = [];
    if (tab === "uploads") {
      if (!all && MP.sort === "oldest") rows.reverse();
      if (!all && MP.sort === "name") rows.sort(function(a, b) {
        return String(a.filename || "").localeCompare(String(b.filename || ""));
      });
      rows.forEach(function(u) {
        MP.items.push({
          url: u.url,
          kind: u.media_type,
          name: u.filename
        });
      });
    } else {
      rows.forEach(function(h) {
        var kind = h.mode === "video" ? "video" : "image";
        (h.media_urls || []).forEach(function(u) {
          MP.items.push({
            url: u,
            kind: kind,
            name: h.prompt
          });
        });
      });
    }
    MP.offset += rows.length;
    MP.more = (all || tab === "influencer") && rows.length === limit;
    MP.loading = false;
    mpRenderGrid();
    mpOnScroll();
  }).catch(function() {
    if (seq !== MP.seq) return;
    MP.loading = false;
    MP.failed = true;
    MP.more = false;
    mpRenderGrid();
  });
}

function mpOnScroll() {
  var s = mpEl("mpScroll");
  if (mpIsOpen() && MP.more && !MP.loading && s.scrollTop + s.clientHeight >= s.scrollHeight - 120) mpLoad(false);
}

function mpPath(url) {
  return String(url).split("?")[0];
}

function mpAttached(url) {
  return ST.refs.find(function(r) {
    return mpPath(r.url) === mpPath(url);
  });
}

function mpPick(item) {
  var ref = mpAttached(item.url);
  if (ref) {
    ref.el.querySelector(".rm").click();
    if (mpIsOpen()) mpRenderGrid();
    return;
  }
  stClearErr();
  stAddRefEntry(item.url, item.kind, null, item.name);
  if (ST.mode === "image_to_video") mpClose(); else mpRenderGrid();
}

function mpElementRefs(el) {
  return el.ref_video_url ? [ el.ref_video_url ] : el.ref_image_urls || [];
}

function mpPickElement(el) {
  stClearErr();
  var have = mpElementRefs(el).some(mpAttached);
  mpClose();
  if (!have) stAddElementRef(el);
  if (stMentionAllowed()) mpInsertMention(el.name);
}

function mpInsertMention(name) {
  var ta = mpEl("stPrompt");
  if (ta.value.indexOf("@" + name) !== -1) return;
  var at = ta.selectionStart, before = ta.value.slice(0, at);
  var ins = (before && !/\s$/.test(before) ? " @" : "@") + name + " ";
  ta.value = before + ins + ta.value.slice(at);
  ta.focus();
  ta.setSelectionRange(at + ins.length, at + ins.length);
}

function mpButton(cls, label, html, run) {
  var b = document.createElement("button");
  b.type = "button";
  b.className = cls;
  b.innerHTML = html;
  b.title = label || "";
  b.setAttribute("aria-label", label || "");
  b.onclick = run;
  return b;
}

function mpNote(text) {
  var n = document.createElement("div");
  n.className = "mp-note";
  n.textContent = text;
  return n;
}

function mpNewTile(icon, label, run) {
  return mpButton("mp-tile mp-new", label, '<span class="mp-circle">' + mpSvg(MP_ICONS[icon], 20) + "</span><span>" + label + "</span>", run);
}

function mpSpinner() {
  var d = document.createElement("div");
  d.className = "mp-tile mp-busy";
  d.innerHTML = '<div class="ref-busy" style="display:flex;position:static;background:none"><div class="spin" style="border-color:var(--border-2);border-top-color:var(--accent)"></div></div>';
  return d;
}

function mpMediaHtml(item) {
  var src = escapeHtml(item.url);
  if (item.kind === "video") return '<video src="' + src + '#t=0.1" muted preload="metadata"></video><span class="mp-play">▶</span>';
  if (item.kind === "audio") return '<span class="mp-av">' + mpSvg(MP_ICONS.audio, 24) + escapeHtml(item.name || "") + "</span>";
  return '<img src="' + src + '" loading="lazy" alt=""/>';
}

function mpRenderGrid() {
  if (!mpIsOpen()) return;
  var grid = mpEl("mpGrid");
  grid.innerHTML = "";
  grid.classList.toggle("els", MP.tab === "elements");
  if (MP.tab === "elements") mpRenderElements(grid); else {
    if (MP.tab === "uploads") {
      grid.appendChild(mpNewTile("upload", "Upload media", function() {
        mpEl("stFile").click();
      }));
      for (var i = 0; i < MP.uploading; i++) grid.appendChild(mpSpinner());
    }
    if (MP.tab === "influencer") grid.appendChild(mpNewTile("plus", "Create influencer", function() {
      mpClose();
      stSetSubtab("image", "ai_influencer");
    }));
    var kinds = mpKinds(), shown = MP.items.filter(function(it) {
      return kinds.indexOf(it.kind) !== -1;
    });
    shown.forEach(function(it) {
      var on = !!mpAttached(it.url);
      var b = mpButton("mp-tile" + (on ? " on" : ""), it.name || "", mpMediaHtml(it), function() {
        mpPick(it);
      });
      b.setAttribute("aria-pressed", on);
      grid.appendChild(b);
    });
    if (MP.loading) grid.appendChild(mpSpinner()); else if (MP.failed) grid.appendChild(mpNote("Couldn't load. Please reopen to try again.")); else if (!shown.length && MP.tab === "generations") grid.appendChild(mpNote("No generations yet.")); else if (!shown.length && MP.tab === "influencer") grid.appendChild(mpNote("No AI influencers yet."));
  }
  mpPlace();
}

function mpRenderElements(grid) {
  grid.appendChild(mpNewTile("plus", "New element", function() {
    var cat = MP.cat;
    elOpenModal(null);
    if (MP_CATS[cat]) mpEl("elTag").value = MP_CATS[cat][0];
  }));
  if (MP.loading) {
    grid.appendChild(mpSpinner());
    return;
  }
  var tags = MP.tag ? [ MP.tag ] : MP_CATS[MP.cat], q = MP.q.trim().toLowerCase();
  var videoOk = ST.kind === "video" && ST.mode === "reference_to_video";
  var shown = (ST.elements || []).filter(function(el) {
    return (videoOk || !el.video_url) && (!tags || tags.indexOf(el.tag) !== -1) && (!q || el.name.toLowerCase().indexOf(q) !== -1);
  });
  shown.forEach(function(el) {
    var box = document.createElement("div");
    box.className = "mp-el";
    var on = mpElementRefs(el).some(mpAttached);
    var cover = el.video_url || (el.image_urls || [])[0] || "";
    var thumb = mpButton("mp-tile" + (on ? " on" : ""), el.name, cover ? mpMediaHtml({
      url: cover,
      kind: el.video_url ? "video" : "image"
    }) : "", function() {
      mpPickElement(el);
    });
    var edit = mpButton("mp-edit", "Edit Element", mpSvg(MP_ICONS.edit, 13), function() {
      elOpenModal(el);
    });
    var cap = document.createElement("div");
    cap.className = "mp-cap";
    cap.textContent = (MP_TYPE_LABELS[el.tag] || EL_TAG_LABELS[el.tag] || el.tag) + " • " + el.name;
    var name = document.createElement("div");
    name.className = "mp-name";
    name.textContent = "@" + el.name;
    var frame = document.createElement("div");
    frame.className = "mp-frame";
    frame.appendChild(thumb);
    frame.appendChild(edit);
    box.appendChild(frame);
    box.appendChild(cap);
    box.appendChild(name);
    grid.appendChild(box);
  });
  if (!shown.length && (q || tags)) grid.appendChild(mpNote("No matching elements."));
}

function mpElementsChanged() {
  if (mpIsOpen() && MP.tab === "elements" && !MP.loading) mpRenderGrid();
}

function mpUploadStarted() {
  MP.uploading++;
  mpRenderGrid();
}

function mpUploadEnded() {
  MP.uploading = Math.max(0, MP.uploading - 1);
  if (!mpIsOpen()) return;
  if (ST.mode === "image_to_video") mpClose(); else if (MP.tab === "uploads") mpLoad(true, true);
}

function mpPlace() {
  if (!mpIsOpen()) return;
  var pop = mpEl("mpPop"), s = pop.style, card = document.querySelector("#stGenView .studio-card");
  var r = card.getBoundingClientRect(), vw = document.documentElement.clientWidth, vh = window.innerHeight;
  s.left = s.right = s.top = s.bottom = s.width = s.maxHeight = "";
  if (ST.kind === "image" && vw > 760) {
    s.left = r.left + "px";
    s.width = r.width + "px";
    s.bottom = vh - r.top + 10 + "px";
    s.maxHeight = Math.max(220, r.top - 18) + "px";
  } else if (vw > 760 && vw - r.right >= 480) {
    var top = Math.max(r.top, 72);
    s.left = r.right + 12 + "px";
    s.width = Math.min(880, vw - r.right - 24) + "px";
    s.top = top + "px";
    s.maxHeight = vh - top - 14 + "px";
  } else {
    var w = Math.min(680, vw - 16);
    s.left = (vw - w) / 2 + "px";
    s.width = w + "px";
    if (r.top >= 360) {
      s.bottom = vh - r.top + 8 + "px";
      s.maxHeight = r.top - 16 + "px";
    } else {
      s.bottom = "8px";
      s.maxHeight = Math.round(vh * .75) + "px";
    }
  }
}

window.addEventListener("resize", mpPlace);

window.addEventListener("scroll", mpPlace, {
  passive: true
});

if (window.ResizeObserver) new ResizeObserver(mpPlace).observe(document.querySelector("#stGenView .studio-card"));

document.addEventListener("pointerdown", function(e) {
  if (!mpIsOpen() || !e.target.closest) return;
  if (!e.target.closest("#mpMenu, #mpBar")) mpCloseMenu();
  if (e.target.closest("#mpPop, #stAddRef, #stAtBtn, #stElementsBtn, #stChoose, .el-modal-overlay, .el-picker-overlay, .modal-overlay")) return;
  mpClose();
}, true);

if (location.pathname.indexOf("/studio/nsfw") === 0) document.querySelector('#mpPop .mp-tab[data-tab="influencer"]').remove();

document.addEventListener("keydown", function(e) {
  if (e.key === "Escape" && mpIsOpen() && !document.querySelector(".el-modal-overlay.open, .el-picker-overlay.open")) mpClose();
});
