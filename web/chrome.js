// The top bar, side rail and menus every page shares.

function llmrToggleStudios(event) {
  if (event) event.stopPropagation();
  var panel = document.getElementById('studiosPanel'), shade = document.getElementById('studiosOv');
  var button = document.getElementById('nav-studios');
  var open = panel.style.display === 'none';
  panel.style.display = open ? 'block' : 'none';
  shade.classList.toggle('open', open);
  button.classList.toggle('open', open);
  button.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (open) {
    var box = button.getBoundingClientRect();
    panel.style.left = Math.max(12, Math.min(box.left - 8, window.innerWidth - panel.offsetWidth - 12)) + 'px';
    panel.style.top = (box.bottom + 8) + 'px';
  }
}

document.addEventListener('keydown', function(event) {
  if (event.key === 'Escape' && document.getElementById('studiosPanel').style.display !== 'none') llmrToggleStudios();
});

// Image / Video / Audio switch in place on the create page; elsewhere they are ordinary links.
function ohGo(event, kind) {
  if (location.pathname !== '/studio' || typeof stSetKind !== 'function' || event.metaKey || event.ctrlKey) return;
  event.preventDefault();
  history.pushState({}, '', '/studio?kind=' + kind);
  stSetKind(kind === 'audio' ? 'voicestudio' : kind);
}

function ohToggleTheme() {
  var next = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', next);
  try { localStorage.setItem('llmr-theme', next); } catch (e) {}
}

function ohToggleMenu(event) {
  event.stopPropagation();
  document.getElementById('ohMenu').classList.toggle('open');
}

document.addEventListener('click', function(event) {
  var menu = document.getElementById('ohMenu');
  if (!menu.contains(event.target)) menu.classList.remove('open');
});

// Trying to generate without a key opens Settings; what you typed is there again when you come back.
var OH_DRAFT = 'oh-draft';
var ohLeaving = false;

function ohHere() { return location.pathname + location.search; }

// What is in the text fields at the moment of a click or Enter: a chat box empties itself as it sends.
var ohTyped = {};
function ohSnapshot() {
  ohTyped = {};
  document.querySelectorAll('textarea[id], input[id]:not([type]), input[id][type="text"], input[id][type="url"]')
    .forEach(function(field) { if (field.value) ohTyped[field.id] = field.value; });
}
document.addEventListener('click', ohSnapshot, true);
document.addEventListener('keydown', function(event) { if (event.key === 'Enter') ohSnapshot(); }, true);

function ohNeedKey() {
  if (ohLeaving) return;
  ohLeaving = true;
  try { sessionStorage.setItem(OH_DRAFT, JSON.stringify({page: ohHere(), values: ohTyped})); } catch (e) {}
  location.assign('/settings?next=' + encodeURIComponent(ohHere()));
}

function ohNeedKeyIfNone() {
  fetch('/studio/api/providers').then(function(r) { return r.json(); }).then(function(d) { if (!d.has_key) ohNeedKey(); });
}

(function() {
  var plainFetch = window.fetch.bind(window);
  window.fetch = function() {
    return plainFetch.apply(null, arguments).then(function(response) {
      if (response.status !== 401) return response;
      return response.clone().json().then(function(d) {
        if (!d.error || d.error.code !== 'api_key_required') return response;
        ohNeedKey();
        return new Promise(function() {});   // the page is leaving: show no error on the way out
      }, function() { return response; });
    });
  };
  // the live voice changer is a WebSocket; it closes with 4401 when there is no key
  window.WebSocket = class extends window.WebSocket {
    constructor(url, protocols) {
      super(url, protocols);
      this.addEventListener('close', function(event) { if (event.code === 4401) ohNeedKeyIfNone(); });
    }
  };
})();

window.addEventListener('load', function() {
  var draft = null;
  try { draft = JSON.parse(sessionStorage.getItem(OH_DRAFT)); } catch (e) {}
  if (!draft || draft.page !== ohHere()) return;
  sessionStorage.removeItem(OH_DRAFT);
  setTimeout(function() {   // after the page has set itself up
    Object.keys(draft.values).forEach(function(id) {
      var field = document.getElementById(id);
      if (!field) return;
      field.value = draft.values[id];
      field.dispatchEvent(new Event('input', {bubbles: true}));
    });
  }, 600);
});

(function() {
  var page = document.body.getAttribute('data-page');
  if (!page || page === 'settings') return;
  var link = page === 'agent' ? document.querySelector('.vn-item[data-page="agent"]') : document.getElementById('nav-studios');
  if (link) link.classList.add('active');
})();
