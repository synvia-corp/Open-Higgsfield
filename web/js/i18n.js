/* Languages. The pages are written in English; for another language this swaps each piece of English text for its
   translation in /js/i18n-<code>.js (a table of English -> translated). Text that has no entry stays English, so a
   language can be added a page at a time. An entry may hold {0}, {1}… for the parts that change ("Step {0} of {1}…").
   To add a language: add it to NAMES, write /js/i18n-<code>.js (copy any other one) and translate the entries.
   Picked in the menu, remembered in this browser. */
(function() {
  var KEY = "oh_lang";
  var NAMES = { en: "English", zh: "简体中文", ja: "日本語", ko: "한국어", es: "Español", pt: "Português", fr: "Français",
                de: "Deutsch", ru: "Русский" };
  var HTML_LANG = { zh: "zh-CN", pt: "pt-BR" };
  var lang = "en";
  try { lang = localStorage.getItem(KEY) || "en"; } catch (e) {}
  if (!NAMES[lang]) lang = "en";
  // the table is a script next to this one: write it into the page so it runs before the page does, then start
  if (lang !== "en" && document.currentScript) {
    document.write('<script src="' + document.currentScript.src.replace(/i18n\.js(\?.*)?$/, "i18n-" + lang + ".js") +
                   '"><\/script><script>window.ohI18nStart()<\/script>');
    window.ohI18nStart = start;
  } else start();

  function start() {
  var table = lang === "en" ? null : (window.OH_I18N || {})[lang];
  if (!table) lang = "en";
  window.ohLang = lang;
  window.ohSetLang = function(code) { try { localStorage.setItem(KEY, code); } catch (e) {} location.reload(); };

  var exact = {}, patterns = [];
  function squash(s) { return String(s).replace(/\s+/g, " ").trim(); }
  if (table) {
    Object.keys(table).forEach(function(k) {
      if (/\{\d+\}/.test(k)) {
        var rx = squash(k).split(/\{\d+\}/).map(function(p) { return p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("(.+?)");
        patterns.push({ rx: new RegExp("^" + rx + "$", "s"), to: table[k] });
      } else exact[squash(k)] = table[k];
    });
    document.documentElement.lang = HTML_LANG[lang] || lang;
  }

  function translate(text) {
    if (!table || !text) return text;
    var core = squash(text);
    if (!core || !/[A-Za-z]{2}/.test(core)) return text;
    var out = exact[core];
    if (out === undefined) {
      for (var i = 0; i < patterns.length && out === undefined; i++) {
        var m = patterns[i].rx.exec(core);
        if (m) out = patterns[i].to.replace(/\{(\d+)\}/g, function(_, n) { return translate(m[+n + 1]); });
      }
    }
    if (out === undefined) return text;
    return text.match(/^\s*/)[0] + out + text.match(/\s*$/)[0];
  }
  window.ohT = translate;

  var ATTRS = ["placeholder", "title", "aria-label", "alt"];
  var SKIP = /^(SCRIPT|STYLE|TEXTAREA|CODE|PRE)$/;
  function skipped(node) {
    for (var n = node.parentNode; n && n.nodeType === 1; n = n.parentNode)
      if (SKIP.test(n.tagName) || n.isContentEditable || n.hasAttribute("data-no-i18n")) return true;
    return false;
  }
  function fixElement(el) {
    ATTRS.forEach(function(a) {
      var v = el.getAttribute && el.getAttribute(a);
      if (v) { var t = translate(v); if (t !== v) el.setAttribute(a, t); }
    });
  }
  function fix(node) {
    if (!table || !node) return;
    if (node.nodeType === 3) {
      if (!skipped(node)) { var t = translate(node.nodeValue); if (t !== node.nodeValue) node.nodeValue = t; }
      return;
    }
    if (node.nodeType !== 1) return;
    fixElement(node);                         // a textarea's placeholder is shown; only its text is left alone
    if (SKIP.test(node.tagName)) return;
    var walker = document.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, null);
    for (var n = walker.nextNode(); n; n = walker.nextNode()) {
      if (n.nodeType === 3) fix(n); else fixElement(n);
    }
  }

  if (table) {
    ["alert", "confirm", "prompt"].forEach(function(name) {
      var original = window[name];
      window[name] = function(message) { var args = [].slice.call(arguments); args[0] = translate(String(message)); return original.apply(window, args); };
    });
    new MutationObserver(function(list) {
      list.forEach(function(m) {
        if (m.type === "childList") m.addedNodes.forEach(fix);
        else if (m.type === "characterData") fix(m.target);
        else if (m.type === "attributes") fixElement(m.target);
      });
    }).observe(document, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  document.addEventListener("DOMContentLoaded", function() {
    if (table) { document.title = translate(document.title); fix(document.body); }
    var menu = document.getElementById("ohMenu");
    if (!menu) return;
    var label = document.createElement("label");
    label.className = "um-item"; label.setAttribute("data-no-i18n", "");
    label.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:10px";
    var text = document.createElement("span");
    text.textContent = "🌐";
    var select = document.createElement("select");
    select.setAttribute("aria-label", "Language");
    select.style.cssText = "background:transparent;color:inherit;border:1px solid var(--border-2);border-radius:6px;padding:2px 4px;font:inherit";
    Object.keys(NAMES).forEach(function(code) {
      var o = document.createElement("option");
      o.value = code; o.textContent = NAMES[code]; o.selected = code === lang;
      select.appendChild(o);
    });
    select.onchange = function() { window.ohSetLang(select.value); };
    label.appendChild(text); label.appendChild(select);
    menu.appendChild(label);
  });
  }
})();
