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

// Trying to generate without a key asks for it right there, then does what you clicked.
(function() {
  var plainFetch = window.fetch.bind(window);
  var asking = null;   // the open question: settles to true once a key is saved, false when it is closed

  var CSS = '.oh-key{position:fixed;inset:0;z-index:10000;display:flex;align-items:center;justify-content:center;'
    + 'background:rgba(0,0,0,.62);backdrop-filter:blur(6px);padding:16px}'
    + '.oh-key-card{width:min(440px,100%);box-sizing:border-box;background:var(--surface,#141417);color:var(--text,#f4f4f5);'
    + 'border:1px solid var(--border-2,#303038);border-radius:22px;padding:34px 32px 28px;text-align:center;'
    + 'box-shadow:0 24px 80px rgba(0,0,0,.5)}'
    + '.oh-key-icon{width:56px;height:56px;margin:0 auto 18px;border-radius:16px;display:flex;align-items:center;'
    + 'justify-content:center;background:var(--accent-soft,rgba(124,108,255,.14));color:var(--accent,#8b7cff);'
    + 'border:1px solid var(--border-2,#303038)}'
    + '.oh-key-card h2{margin:0 0 8px;font-size:22px;font-weight:700}'
    + '.oh-key-card p{margin:0;color:var(--text-muted,#a1a1aa);font-size:14px;line-height:1.5}'
    + '.oh-key-card form{margin-top:26px;text-align:left}'
    + '.oh-key-card label{display:block;margin-bottom:8px;font-size:11.5px;font-weight:700;letter-spacing:.06em;'
    + 'text-transform:uppercase;color:var(--text-faint,#71717a)}'
    + '.oh-key-card input{width:100%;box-sizing:border-box;padding:13px 14px;border-radius:12px;font:inherit;font-size:14px;'
    + 'color:var(--text,#f4f4f5);background:var(--surface-2,#1a1a1f);border:1px solid var(--border-2,#303038);outline:none}'
    + '.oh-key-card input:focus{border-color:var(--accent,#8b7cff)}'
    + '.oh-key-card button[type=submit]{width:100%;margin-top:18px;padding:13px;border:0;border-radius:12px;font:inherit;'
    + 'font-size:15px;font-weight:700;cursor:pointer;color:var(--accent-fg,#fff);background:var(--accent,#8b7cff)}'
    + '.oh-key-card button[type=submit]:disabled{opacity:.6;cursor:default}'
    + '.oh-key-error{min-height:18px;margin-top:10px;font-size:13px;color:#f87171}'
    + '.oh-key-get{display:block;margin-top:12px;text-align:center;font-size:13px;color:var(--text-muted,#a1a1aa)}'
    + '.oh-key-get a{color:var(--text,#f4f4f5);text-decoration:underline}';

  function ask() {
    if (asking) return asking;
    asking = new Promise(function(resolve) {
      plainFetch('/studio/api/providers').then(function(r) { return r.json(); }).then(function(d) {
        if (d.has_key) return resolve(true);
        var provider = d.providers.filter(function(p) { return p.id === d.current; })[0] || d.providers[0];
        if (!document.getElementById('ohKeyStyle')) {
          var style = document.createElement('style');
          style.id = 'ohKeyStyle';
          style.textContent = CSS;
          document.head.appendChild(style);
        }
        var overlay = document.createElement('div');
        overlay.className = 'oh-key';
        overlay.innerHTML = '<div class="oh-key-card" role="dialog" aria-modal="true" aria-labelledby="ohKeyTitle">'
          + '<div class="oh-key-icon"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          + 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4"/>'
          + '<path d="M10.8 12.2 20 3M16 7l3 3M14 9l2 2"/></svg></div>'
          + '<h2 id="ohKeyTitle">API Key Required</h2><p></p>'
          + '<form><label for="ohKeyInput">API key</label>'
          + '<input id="ohKeyInput" type="password" autocomplete="off" spellcheck="false">'
          + '<div class="oh-key-error" role="alert"></div>'
          + '<button type="submit">Connect &amp; Start Creating</button></form>'
          + '<span class="oh-key-get">Don\u2019t have a key? <a target="_blank" rel="noopener"></a></span></div>';
        var input = overlay.querySelector('input'), error = overlay.querySelector('.oh-key-error');
        var button = overlay.querySelector('button');
        overlay.querySelector('p').textContent = 'Enter your ' + provider.name + ' API key to start generating';
        input.placeholder = provider.placeholder || 'Paste your API key here...';
        var link = overlay.querySelector('.oh-key-get a');
        link.href = provider.key_url;
        link.textContent = 'Get one at ' + provider.name + ' \u2192';

        function close(saved) {
          document.removeEventListener('keydown', onKey, true);
          overlay.remove();
          resolve(saved);
        }
        function onKey(event) { if (event.key === 'Escape') close(false); }
        document.addEventListener('keydown', onKey, true);
        overlay.addEventListener('mousedown', function(event) { if (event.target === overlay) close(false); });
        overlay.querySelector('form').addEventListener('submit', function(event) {
          event.preventDefault();
          error.textContent = '';
          button.disabled = true;
          plainFetch('/studio/api/key', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({provider: provider.id, key: input.value})})
            .then(function(r) { return r.json().then(function(body) { return {ok: r.ok, body: body}; }); })
            .then(function(res) {
              if (res.ok) return close(true);
              error.textContent = res.body.error && res.body.error.message || 'That key was not accepted.';
              button.disabled = false;
            })
            .catch(function() { error.textContent = 'The app is not responding.'; button.disabled = false; });
        });
        document.body.appendChild(overlay);
        input.focus();
      }, function() { resolve(false); });
    }).then(function(saved) { asking = null; return saved; });
    return asking;
  }
  window.ohAskKey = ask;

  window.fetch = function() {
    var args = arguments;
    return plainFetch.apply(null, args).then(function(response) {
      if (response.status !== 401) return response;
      return response.clone().json().then(function(d) {
        if (!d.error || d.error.code !== 'api_key_required') return response;
        // once the key is saved, the click that needed it goes through; closing the box shows the usual error
        return ask().then(function(saved) { return saved ? plainFetch.apply(null, args) : response; });
      }, function() { return response; });
    });
  };
  // the live voice changer is a WebSocket; it closes with 4401 when there is no key
  window.WebSocket = class extends window.WebSocket {
    constructor(url, protocols) {
      super(url, protocols);
      this.addEventListener('close', function(event) { if (event.code === 4401) ask(); });
    }
  };
})();

function ohNeedKeyIfNone() { window.ohAskKey(); }

(function() {
  var page = document.body.getAttribute('data-page');
  if (!page || page === 'settings') return;
  var link = page === 'agent' ? document.querySelector('.vn-item[data-page="agent"]') : page === 'mcp-cli' ? document.getElementById('nav-cli') : document.getElementById('nav-studios');
  if (link) link.classList.add('active');
})();
