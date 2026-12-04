function refPlainPrompt(text, counts) {
  return text.replace(/@(image|video)\s?(\d+)(?![A-Za-z0-9_])/gi, function(m, kind, n) {
    kind = kind.toLowerCase();
    return +n >= 1 && +n <= (counts[kind] || 0) ? kind + " " + n : m;
  });
}

function refThumbs(ta, getItems, watch, opts) {
  if (!ta || ta._refThumbs) return;
  opts = opts || {};
  var ed = document.createElement("div");
  try {
    ed.contentEditable = "plaintext-only";
  } catch (e) {
    return;
  }
  if (ed.contentEditable !== "plaintext-only") return;
  ta._refThumbs = ed;
  var proto = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
  function getValue() {
    return proto.get.call(ta);
  }
  function setValue(v) {
    proto.set.call(ta, v);
  }
  ed.id = ta.id + "Rich";
  ed.className = (ta.className ? ta.className + " " : "") + "ref-editor";
  ed.spellcheck = ta.spellcheck;
  ed.setAttribute("role", "textbox");
  ed.setAttribute("aria-multiline", "true");
  Array.prototype.forEach.call(ta.attributes, function(a) {
    if (a.name.indexOf("data-") === 0) ed.setAttribute(a.name, a.value);
  });
  ta.parentNode.insertBefore(ed, ta.nextSibling);
  ta.style.setProperty("display", "none", "important");
  var saved = [ getValue().length, getValue().length ], composing = false;
  function isChip(n) {
    return n.nodeType === 1 && n.hasAttribute("data-raw");
  }
  function isTailBreak(n) {
    if (!n || n.nodeName !== "BR" || n.parentNode !== ed) return false;
    for (var s = n.nextSibling; s; s = s.nextSibling) if (s.nodeType !== 3 || s.data) return false;
    return true;
  }
  function tailBreak() {
    var n = ed.lastChild;
    while (n && n.nodeType === 3 && !n.data) n = n.previousSibling;
    return isTailBreak(n) ? n : null;
  }
  var GUARD = "​";
  function guardAt(n) {
    return n.refGuard ? n.data.lastIndexOf(GUARD) : -1;
  }
  function textOf(n) {
    if (n.nodeType === 3) {
      var g = guardAt(n);
      return g < 0 ? n.data : n.data.slice(0, g) + n.data.slice(g + 1);
    }
    if (n.nodeType !== 1) return "";
    if (isChip(n)) return n.getAttribute("data-raw");
    if (n.nodeName === "BR") return isTailBreak(n) ? "" : "\n";
    var s = "";
    Array.prototype.forEach.call(n.childNodes, function(c) {
      s += textOf(c);
    });
    return s;
  }
  function offsetOf(container, off) {
    var acc = 0, found = null;
    function inText(n, o) {
      var g = guardAt(n);
      return g >= 0 && o > g ? o - 1 : o;
    }
    (function walk(node) {
      var kids = node.childNodes;
      if (node === container) {
        if (node.nodeType === 3) {
          found = acc + inText(node, off);
          return;
        }
        for (var j = 0; j < off && j < kids.length; j++) acc += textOf(kids[j]).length;
        found = acc;
        return;
      }
      for (var i = 0; i < kids.length && found === null; i++) {
        var c = kids[i];
        if (c === container && c.nodeType === 3) {
          found = acc + inText(c, off);
          return;
        }
        if (c === container || c.contains(container)) {
          if (isChip(c)) {
            found = acc + (off ? textOf(c).length : 0);
            return;
          }
          walk(c);
          return;
        }
        acc += textOf(c).length;
      }
    })(ed);
    return found === null ? acc : found;
  }
  function pointAt(offset) {
    var kids = ed.childNodes;
    for (var i = 0; i < kids.length; i++) {
      var c = kids[i], n = textOf(c).length;
      if (c.nodeType === 3) {
        var g = guardAt(c);
        if (offset <= n) return [ c, g >= 0 && offset >= g ? offset + 1 : offset ];
      } else if (offset < n) return [ ed, offset ? i + 1 : i ];
      offset -= n;
    }
    var tail = tailBreak();
    return [ ed, tail ? Array.prototype.indexOf.call(kids, tail) : kids.length ];
  }
  function readSelection() {
    var s = window.getSelection();
    if (!s.rangeCount || !ed.contains(s.anchorNode) || !ed.contains(s.focusNode)) return;
    var a = offsetOf(s.anchorNode, s.anchorOffset), b = offsetOf(s.focusNode, s.focusOffset);
    saved = a <= b ? [ a, b ] : [ b, a ];
  }
  function applySelection() {
    var r = document.createRange(), a = pointAt(saved[0]), b = pointAt(saved[1]), s = window.getSelection();
    r.setStart(a[0], a[1]);
    r.setEnd(b[0], b[1]);
    s.removeAllRanges();
    s.addRange(r);
  }
  function setCaret(a, b) {
    var len = getValue().length;
    saved = [ Math.min(a, len), Math.min(b === undefined ? a : b, len) ];
    if (document.activeElement === ed) applySelection();
  }
  function items() {
    return (getItems() || []).filter(function(i) {
      return i && i.tag;
    });
  }
  function pattern(item) {
    var tag = item.tag.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (item.loose) tag = tag.replace(/(\d+)$/, "\\s?$1");
    return new RegExp("@" + tag + "(?![A-Za-z0-9_])", "iy");
  }
  function tokens(value) {
    var out = [];
    if (value.indexOf("@") < 0) return out;
    var list = items().sort(function(a, b) {
      return b.tag.length - a.tag.length;
    });
    var pats = list.map(pattern), last = 0;
    for (var at = value.indexOf("@"); at >= 0 && list.length; at = value.indexOf("@", at + 1)) {
      if (at < last) continue;
      for (var i = 0; i < list.length; i++) {
        pats[i].lastIndex = at;
        var m = pats[i].exec(value);
        if (!m) continue;
        out.push({
          at: at,
          raw: m[0],
          item: list[i]
        });
        last = at + m[0].length;
        break;
      }
    }
    return out;
  }
  function media(item) {
    var el;
    if (item.kind === "audio" || !item.url) {
      el = document.createElement("i");
      el.textContent = "♪";
    } else if (item.kind === "video") {
      el = document.createElement("video");
      el.muted = true;
      el.playsInline = true;
      el.preload = "metadata";
      el.src = item.url.indexOf("#") < 0 && item.url.indexOf("blob:") !== 0 ? item.url + "#t=0.1" : item.url;
    } else {
      el = document.createElement("img");
      el.alt = "";
      el.src = item.url;
      el.draggable = false;
    }
    return el;
  }
  function decorate() {
    var v = getValue();
    ed.classList.toggle("is-empty", !v);
    ed.classList.toggle("has-chips", !!ed.querySelector("[data-raw]"));
  }
  function render() {
    var value = getValue(), list = tokens(value), scroll = ed.scrollTop, last = 0;
    ed.textContent = "";
    list.forEach(function(t) {
      var chip = document.createElement("span"), name = document.createElement("span");
      chip.className = "ref-chip";
      chip.contentEditable = "false";
      chip.setAttribute("data-raw", t.raw);
      chip.setAttribute("data-url", t.item.url || "");
      name.textContent = t.raw.slice(1);
      chip.appendChild(media(t.item));
      chip.appendChild(name);
      var before = value.slice(last, t.at), guard = before.slice(-1) === "\n";
      var node = document.createTextNode(guard ? before + GUARD : before);
      node.refGuard = guard;
      ed.appendChild(node);
      ed.appendChild(chip);
      last = t.at + t.raw.length;
    });
    ed.appendChild(document.createTextNode(value.slice(last)));
    if (value.slice(-1) === "\n" || list.length && last === value.length) ed.appendChild(document.createElement("br"));
    ed.scrollTop = scroll;
    decorate();
  }
  function stale() {
    var value = getValue(), acc = 0, have = [], foreign = false;
    Array.prototype.forEach.call(ed.childNodes, function(c) {
      if (isChip(c)) have.push([ acc, c.getAttribute("data-raw"), c.getAttribute("data-url") ]); else if (c.nodeType === 1 && c.nodeName !== "BR") foreign = true;
      acc += textOf(c).length;
    });
    var want = tokens(value).map(function(t) {
      return [ t.at, t.raw, t.item.url || "" ];
    });
    return foreign || textOf(ed) !== value || JSON.stringify(have) !== JSON.stringify(want) || value.slice(-1) === "\n" && !tailBreak();
  }
  function refresh() {
    if (composing) return;
    readSelection();
    if (!stale()) {
      decorate();
      return;
    }
    render();
    if (document.activeElement === ed) applySelection();
  }
  var past = [ {
    v: getValue(),
    c: saved[0]
  } ], pos = 0, typedAt = 0;
  function record(run) {
    var v = getValue();
    if (past[pos].v === v) {
      past[pos].c = saved[1];
      return;
    }
    past.length = pos + 1;
    var now = Date.now(), entry = {
      v: v,
      c: saved[1],
      run: run
    };
    if (run && pos && past[pos].run === run && Math.abs(saved[1] - past[pos].c) === 1 && now - typedAt < 500) past[pos] = entry; else {
      past.push(entry);
      pos++;
    }
    if (past.length > 200) {
      past.shift();
      pos--;
    }
    typedAt = now;
  }
  function step(by) {
    if (!past[pos + by]) return;
    pos += by;
    var entry = past[pos];
    setValue(entry.v);
    render();
    setCaret(by < 0 && entry.back !== undefined ? entry.back : entry.c);
    emit();
  }
  function emit() {
    ta.dispatchEvent(new Event("input", {
      bubbles: true
    }));
    updateMenu();
  }
  function clip(v) {
    return ta.maxLength >= 0 ? v.slice(0, ta.maxLength) : v;
  }
  function afterGuard() {
    var s = window.getSelection(), n = s.anchorNode;
    return !!n && s.isCollapsed && n.nodeType === 3 && guardAt(n) >= 0 && s.anchorOffset === guardAt(n) + 1;
  }
  function markCaret() {
    readSelection();
    if (past[pos].v === getValue()) past[pos].back = saved[1];
  }
  function replaceRange(a, b, text) {
    var v = getValue();
    if (ta.maxLength >= 0) text = text.slice(0, Math.max(0, ta.maxLength - (v.length - (b - a))));
    setValue(v.slice(0, a) + text + v.slice(b));
    render();
    setCaret(a + text.length);
    record(null);
    emit();
  }
  function sync(inputType) {
    setValue(clip(textOf(ed)));
    readSelection();
    if (!composing && stale()) {
      render();
      if (document.activeElement === ed) applySelection();
    } else decorate();
    if (!composing) record(/^(insertText|deleteContent)/.test(inputType || "") ? inputType : null);
    emit();
  }
  var menu = null;
  function closeMenu() {
    if (menu) {
      menu.el.remove();
      menu = null;
    }
  }
  function pick(i) {
    var m = menu;
    if (!m) return;
    closeMenu();
    replaceRange(m.from, m.to, "@" + m.rows[i].tag + " ");
    ta.focus();
  }
  function highlight() {
    Array.prototype.forEach.call(menu.el.children, function(c, i) {
      c.classList.toggle("on", i === menu.idx);
    });
  }
  function updateMenu() {
    if (!opts.menu || composing) return;
    closeMenu();
    if (document.activeElement !== ed || saved[0] !== saved[1]) return;
    var m = getValue().slice(0, saved[0]).match(/@([^\s@]*)$/);
    if (!m) return;
    var q = m[1].toLowerCase();
    var rows = items().filter(function(i) {
      return i.tag.toLowerCase().indexOf(q) === 0;
    });
    if (!rows.length || rows.length === 1 && rows[0].tag.toLowerCase() === q) return;
    var el = document.createElement("div");
    el.className = "ref-menu";
    menu = {
      el: el,
      rows: rows,
      idx: 0,
      from: saved[0] - m[0].length,
      to: saved[0]
    };
    rows.forEach(function(item, i) {
      var row = document.createElement("div"), name = document.createElement("span");
      name.textContent = "@" + item.tag;
      row.appendChild(media(item));
      row.appendChild(name);
      row.onmousedown = function(e) {
        e.preventDefault();
        pick(i);
      };
      el.appendChild(row);
    });
    document.body.appendChild(el);
    highlight();
    var s = window.getSelection(), rect = s.rangeCount && s.getRangeAt(0).getClientRects()[0];
    if (!rect) rect = ed.getBoundingClientRect();
    var h = el.offsetHeight, below = rect.bottom + 6;
    el.style.top = (below + h > window.innerHeight && rect.top - h - 6 > 0 ? rect.top - h - 6 : below) + "px";
    el.style.left = Math.max(8, Math.min(rect.left, window.innerWidth - el.offsetWidth - 8)) + "px";
  }
  function menuKey(e) {
    if (!menu) return false;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      menu.idx += e.key === "ArrowDown" ? 1 : menu.rows.length - 1;
      if (menu.idx >= menu.rows.length) menu.idx -= menu.rows.length;
      highlight();
    } else if (e.key === "Escape") closeMenu(); else if ((e.key === "Enter" || e.key === "Tab") && !e.shiftKey && !e.metaKey && !e.ctrlKey) pick(menu.idx); else return false;
    e.preventDefault();
    return true;
  }
  ed.addEventListener("input", function(e) {
    e.stopPropagation();
    sync(e.inputType);
  });
  ed.addEventListener("compositionstart", function() {
    composing = true;
    closeMenu();
  });
  ed.addEventListener("compositionend", function() {
    composing = false;
    sync();
  });
  ed.addEventListener("beforeinput", function(e) {
    if (!composing && !/^history/.test(e.inputType)) markCaret();
    if (e.inputType === "insertParagraph" || e.inputType === "insertLineBreak") {
      e.preventDefault();
      readSelection();
      replaceRange(saved[0], saved[1], "\n");
    } else if (e.inputType === "deleteContentBackward" && afterGuard()) {
      e.preventDefault();
      readSelection();
      replaceRange(saved[0] - 1, saved[0], "");
    } else if (e.inputType === "historyUndo" || e.inputType === "historyRedo") {
      e.preventDefault();
      step(e.inputType === "historyUndo" ? -1 : 1);
    } else if (!composing && ta.maxLength >= 0 && e.inputType === "insertText" && getValue().length >= ta.maxLength) {
      readSelection();
      if (saved[0] === saved[1]) e.preventDefault();
    }
  });
  ed.addEventListener("keydown", function(e) {
    e.stopPropagation();
    if (e.isComposing || e.keyCode === 229) return;
    if (menuKey(e)) return;
    var k = (e.key || "").toLowerCase();
    if ((e.metaKey || e.ctrlKey) && !e.altKey && (k === "z" || k === "y")) {
      e.preventDefault();
      step(k === "y" || e.shiftKey ? 1 : -1);
      return;
    }
    readSelection();
    var copy = new KeyboardEvent("keydown", {
      key: e.key,
      code: e.code,
      shiftKey: e.shiftKey,
      metaKey: e.metaKey,
      ctrlKey: e.ctrlKey,
      altKey: e.altKey,
      repeat: e.repeat,
      bubbles: true,
      cancelable: true
    });
    if (!ta.dispatchEvent(copy)) e.preventDefault();
  });
  ed.addEventListener("paste", function(e) {
    var cd = e.clipboardData;
    if (!cd || cd.files.length) return;
    e.preventDefault();
    readSelection();
    replaceRange(saved[0], saved[1], cd.getData("text/plain").replace(/\r\n?/g, "\n"));
  });
  [ "copy", "cut" ].forEach(function(type) {
    ed.addEventListener(type, function(e) {
      readSelection();
      if (saved[0] === saved[1]) return;
      e.preventDefault();
      e.clipboardData.setData("text/plain", getValue().slice(saved[0], saved[1]));
      if (type === "cut") replaceRange(saved[0], saved[1], "");
    });
  });
  ed.addEventListener("focus", function() {
    refresh();
    ta.dispatchEvent(new FocusEvent("focus"));
  });
  ed.addEventListener("blur", function() {
    closeMenu();
    ta.dispatchEvent(new FocusEvent("blur"));
  });
  ed.addEventListener("click", updateMenu);
  var attached = false;
  function onSelection() {
    if (!ed.isConnected) {
      if (attached) {
        closeMenu();
        document.removeEventListener("selectionchange", onSelection);
      }
      return;
    }
    attached = true;
    if (!composing) readSelection();
  }
  document.addEventListener("selectionchange", onSelection);
  function define(name, get, set) {
    Object.defineProperty(ta, name, {
      configurable: true,
      get: get,
      set: set
    });
  }
  define("value", getValue, function(v) {
    setValue(v);
    closeMenu();
    render();
    setCaret(getValue().length);
    record(null);
  });
  define("selectionStart", function() {
    readSelection();
    return saved[0];
  }, function(v) {
    setCaret(v, Math.max(v, saved[1]));
  });
  define("selectionEnd", function() {
    readSelection();
    return saved[1];
  }, function(v) {
    setCaret(Math.min(saved[0], v), v);
  });
  [ "offsetTop", "offsetLeft", "offsetWidth", "offsetHeight", "offsetParent" ].forEach(function(p) {
    define(p, function() {
      return ed[p];
    });
  });
  ta.getBoundingClientRect = function() {
    return ed.getBoundingClientRect();
  };
  ta.setSelectionRange = function(a, b) {
    setCaret(a, b);
  };
  ta.focus = function(o) {
    var keep = saved.slice();
    ed.focus(o);
    saved = keep;
    applySelection();
  };
  ta.blur = function() {
    ed.blur();
  };
  function attrs() {
    ed.setAttribute("data-placeholder", ta.getAttribute("placeholder") || "");
    ed.setAttribute("aria-label", ta.getAttribute("placeholder") || "");
    ed.contentEditable = ta.disabled || ta.readOnly ? "false" : "plaintext-only";
  }
  new MutationObserver(attrs).observe(ta, {
    attributes: true,
    attributeFilter: [ "placeholder", "disabled", "readonly" ]
  });
  [].concat(watch || []).forEach(function(node) {
    if (node) new MutationObserver(refresh).observe(node, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: [ "src", "class" ]
    });
  });
  attrs();
  render();
}
