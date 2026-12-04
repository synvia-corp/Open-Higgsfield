var _TOOL_SLUG_TO_KIND = {
  "face-swap": "faceswap",
  "avatar-video": "avatarvideo",
  act: "act",
  remix: "remix",
  "photo-enhance": "photoenhance",
  "video-enhance": "videoenhance",
  "video-upscale": "videoupscale",
  "pet-lip-sync": "petlipsync",
  "voice-studio": "voicestudio",
  "edit-video": "editvideo",
  "extend-video": "extendvideo",
  "lip-sync": "lipsync"
};

var _KIND_TO_TOOL_SLUG = {};

Object.keys(_TOOL_SLUG_TO_KIND).forEach(function(slug) {
  _KIND_TO_TOOL_SLUG[_TOOL_SLUG_TO_KIND[slug]] = slug;
});

function stOpenTool(toolId) {
  var slug = _KIND_TO_TOOL_SLUG[toolId];
  if (slug && location.pathname !== "/studio/tools/" + slug) {
    history.pushState({
      kind: toolId
    }, "", "/studio/tools/" + slug);
  }
  stSetKind(toolId);
}

window.addEventListener("popstate", function() {
  stSetKind(_kindForPathname(location.pathname));
  _applyTabParam();
});

function _kindForPathname(pathname) {
  if (pathname === "/studio/assets") return "elements";
  var q = pathname === "/studio" || pathname === "/studio/nsfw" ? location.search.match(/[?&]kind=(image|video|audio)(?:&|$)/) : null;
  if (q) return q[1] === "audio" ? "voicestudio" : q[1];
  var m = pathname.match(/^\/studio\/tools\/([a-z0-9-]+)$/);
  if (m && _TOOL_SLUG_TO_KIND[m[1]]) return _TOOL_SLUG_TO_KIND[m[1]];
  return "video";
}

function stWantModel(modelKey, tab) {
  var f = function() {
    if (ST.subtab !== tab) {
      ST.afterApply = f;
      return;
    }
    var g = modelsForMode().find(function(m) {
      return m.key === modelKey;
    });
    if (g) stPickModel(g);
  };
  ST.afterApply = f;
}

window.stWantModel = stWantModel;

function _applyTabParam() {
  if (location.pathname !== "/studio" && location.pathname !== "/studio/nsfw") return;
  var m = location.search.match(/[?&]tab=([a-z_]+)(?:&|$)/);
  if (!m) return;
  var k = _kindForPathname(location.pathname);
  var mm = location.search.match(/[?&]model=([^&]+)/);
  if (mm) {
    stWantModel(decodeURIComponent(mm[1]), m[1]);
    history.replaceState(history.state, "", location.pathname + location.search.replace(/&model=[^&]*/, ""));
  }
  try {
    if (k === "voicestudio") {
      if (typeof vstSetSubtab === "function") vstSetSubtab(m[1]);
    } else if ((k === "image" || k === "video") && SUBTABS[k].some(function(s) {
      return s.id === m[1];
    })) stSetSubtab(k, m[1]);
  } catch (e) {}
}

stSetKind(_kindForPathname(location.pathname));

_applyTabParam();

loadHistory();
