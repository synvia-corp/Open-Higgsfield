function stOpenHistoryPicker(mode) {
  stCloseRefMenu();
  ST.historyPickerMode = mode || "ref";
  document.getElementById("stHistoryPickerTitle").textContent = mode === "angle" ? "Select an image from History" : "Select from History";
  fetch("/studio/api/history?limit=60&offset=0").then(function(r) {
    return r.json();
  }).then(function(d) {
    var items = (d.items || []).filter(function(it) {
      return (it.mode === "images" || it.mode === "chat_image_output") && (it.media_urls || []).length;
    });
    var box = document.getElementById("stHistoryPickerGallery");
    box.innerHTML = "";
    items.forEach(function(it) {
      var url = it.media_urls[0];
      var card = document.createElement("div");
      card.className = "el-card";
      card.innerHTML = '<div class="thumb"><img src="' + url + '" loading="lazy"/></div>';
      card.onclick = function() {
        if (ST.historyPickerMode === "angle") {
          elAddHistoryImage(url);
        } else {
          stAddRefEntry(url, "image");
        }
        stCloseHistoryPicker();
      };
      box.appendChild(card);
    });
    document.getElementById("stHistoryPicker").classList.add("open");
  }).catch(function() {});
}

function stCloseHistoryPicker() {
  document.getElementById("stHistoryPicker").classList.remove("open");
}

function stMentionAllowed() {
  return ST.mode === "reference_to_video" || ST.mode === "reference_to_image";
}

function stPromptInput(ta) {
  if (!stMentionAllowed()) {
    stCloseMentionPop();
    return;
  }
  var pos = ta.selectionStart;
  var pre = ta.value.slice(0, pos);
  var m = pre.match(/@([^\s@]*)$/);
  if (!m) {
    stCloseMentionPop();
    return;
  }
  ST.mentionFrom = pos - m[0].length;
  ST.mentionTo = pos;
  var q = m[1].toLowerCase();
  var pop = document.getElementById("stMentionPop");
  var matches = q ? ST.elements.filter(function(el) {
    return el.name.toLowerCase().indexOf(q) !== -1;
  }) : ST.elements;
  var tags = [];
  [ "image", "video", "audio" ].forEach(function(k) {
    stRefsOfKind(k).forEach(function(r, i) {
      var tag = ST_KIND_LABEL[k] + (i + 1);
      if (!q || tag.toLowerCase().indexOf(q) === 0) tags.push({
        tag: tag,
        ref: r,
        kind: k
      });
    });
  });
  var html = "";
  if (tags.length) {
    html += '<div class="sec">References</div>' + tags.map(function(t) {
      var thumb = t.kind === "image" ? '<img src="' + t.ref.url + '"/>' : '<span class="ico">' + (t.kind === "video" ? "▶" : "♪") + "</span>";
      return '<div class="row" onclick="stPickRefTag(\'' + t.tag + "')\">" + thumb + "<span>@" + t.tag + (t.ref.label ? ' <span style="color:var(--text-faint)">· ' + escapeHtml(t.ref.label) + "</span>" : "") + "</span></div>";
    }).join("");
  }
  html += '<div class="hd" onclick="stOpenElementPicker()">Add from Element Library…</div>';
  if (!ST.elements.length) {
    if (!tags.length) html += '<div class="empty">No saved elements yet.</div>';
  } else if (!matches.length) {
    if (!tags.length) html += '<div class="empty">' + 'No matches for "{q}".'.replace("{q}", "@" + escapeHtml(m[1])) + "</div>";
  } else {
    html += '<div class="sec">Elements</div>' + matches.map(function(el) {
      var thumb = (el.image_urls || [])[0] || el.video_url || "";
      return '<div class="row" onclick="stPickMention(\'' + el.id + "')\">" + (thumb ? '<img src="' + thumb + '"/>' : "") + "<span>" + escapeHtml(el.name) + "</span></div>";
    }).join("") + '<div class="empty">This element already exists in the Library. Type its name to select it.</div>';
  }
  pop.innerHTML = html;
  pop.style.top = ta.offsetTop + ta.offsetHeight + "px";
  pop.style.left = "0px";
  pop.classList.add("open");
  if (stElementsStale()) stLoadElements(function() {
    stPromptInput(ta);
  });
}

function stPromptKeydown(e) {
  if (e.key === "Escape") stCloseMentionPop();
}

refThumbs(document.getElementById("stPrompt"), function() {
  if (!stMentionAllowed()) return [];
  var tags = [], names = [];
  [ "image", "video", "audio" ].forEach(function(k) {
    stRefsOfKind(k).forEach(function(r, i) {
      tags.push({
        tag: ST_KIND_LABEL[k] + (i + 1),
        url: r.url,
        kind: k,
        loose: true
      });
      if (r.label) names.push({
        tag: r.label,
        url: r.url,
        kind: k
      });
    });
  });
  return tags.concat(names);
}, document.getElementById("stRefs"));

function stCloseMentionPop() {
  document.getElementById("stMentionPop").classList.remove("open");
}

function stPickRefTag(tag) {
  var ta = document.getElementById("stPrompt");
  var before = ta.value.slice(0, ST.mentionFrom);
  var after = ta.value.slice(ST.mentionTo);
  var ins = "@" + tag + " ";
  ta.value = before + ins + after;
  var caret = (before + ins).length;
  ta.focus();
  ta.setSelectionRange(caret, caret);
  stCloseMentionPop();
}

function stPickMention(elementId) {
  if (!stMentionAllowed()) {
    stCloseMentionPop();
    return;
  }
  var el = ST.elements.find(function(e) {
    return String(e.id) === String(elementId);
  });
  if (!el) return;
  var ta = document.getElementById("stPrompt");
  var before = ta.value.slice(0, ST.mentionFrom);
  var after = ta.value.slice(ST.mentionTo);
  ta.value = before + "@" + el.name + " " + after;
  var caret = (before + "@" + el.name + " ").length;
  ta.focus();
  ta.setSelectionRange(caret, caret);
  stAddElementRef(el);
  stCloseMentionPop();
}
