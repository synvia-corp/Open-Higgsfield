// Models that run on this computer: under the composer, offer the download and show its progress.
(function() {
  var box = document.getElementById('ohLocal'), text = document.getElementById('ohLocalText'),
      bar = document.getElementById('ohLocalBar'), button = document.getElementById('ohLocalBtn');
  var wan = document.getElementById('ohLocalWan'), wanPath = document.getElementById('ohLocalWanPath'),
      wanSave = document.getElementById('ohLocalWanSave');
  var current = '', timer = null;

  function gb(bytes) { return (bytes / 1e9).toFixed(1) + ' GB'; }

  function url(slug) { return '/studio/api/local/models/' + encodeURIComponent(slug.split('/')[1]); }

  function show(state) {
    if (state.slug !== current) return;
    var engine = state.engine || {}, video = state.kind === 'video';
    if (state.wan2gp) {
      // Wan2GP runs on your own graphics card: all this app needs to know is where it is
      box.hidden = false; bar.hidden = true; button.hidden = true; wan.hidden = false;
      if (document.activeElement !== wanPath) wanPath.value = state.wan2gp.target || '';
      text.textContent = state.installed
        ? 'Runs through your Wan2GP. Free, nothing is uploaded. The first use of a model downloads it (several GB) and one run takes minutes.'
        : 'This runs on your own NVIDIA or AMD graphics card with Wan2GP. Enter the folder where you installed it, or the address of its MCP server on another computer.';
      return;
    }
    wan.hidden = true;
    var needsFfmpeg = video && engine.installed && !engine.ffmpeg;
    var needsEngine = !state.installed && !needsFfmpeg;
    box.hidden = false;
    bar.hidden = !(state.downloading || engine.installing);
    button.hidden = needsEngine ? !engine.installable || engine.installing
      : needsFfmpeg || state.ready || state.downloading;
    button.dataset.action = needsEngine ? 'engine' : 'download';
    if (needsEngine) {
      button.textContent = (engine.done_bytes ? 'Continue install' : 'Install engine') + ' (' + gb(engine.total_bytes - engine.done_bytes) + ')';
      bar.value = engine.total_bytes ? engine.done_bytes / engine.total_bytes : 0;
    } else {
      button.textContent = (state.done_bytes ? 'Continue download' : 'Download') + ' (' + gb(state.total_bytes - state.done_bytes) + ')';
      bar.value = state.done_bytes / state.total_bytes;
    }
    var build = video ? 'build the video engine and restart: sh scripts/build_video_engine.sh'
      : 'install the engine and restart: pip install -r requirements-local.txt';
    text.textContent = needsFfmpeg ? 'Install ffmpeg to make videos on this computer (brew install ffmpeg, or winget install ffmpeg), then restart the app.'
      : needsEngine ? (engine.installing ? 'Installing the engine: ' + gb(engine.done_bytes) + ' of ' + gb(engine.total_bytes)
        : engine.error || (engine.installable ? 'One click installs the engine that runs models on this computer.'
          : 'To run it on this computer, ' + build + ' (see the README).'))
      : state.ready ? 'Runs on this computer. Free, no API key, nothing is uploaded.' + (video ? ' One video takes several minutes. License: ' + state.license + '.' : '')
      : state.downloading ? 'Downloading ' + gb(state.done_bytes) + ' of ' + gb(state.total_bytes)
      : state.error || 'Download the model once to use it. License: ' + state.license + '.';
    clearTimeout(timer);
    if (state.downloading || engine.installing) timer = setTimeout(refresh, 1500);
  }

  function ask(path, options) {
    var slug = current;
    fetch(path, options).then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); })
      .then(function(res) {
        if (res.ok) return show(res.d);
        if (slug === current) text.textContent = res.d.error && res.d.error.message || 'Something went wrong.';
      }).catch(function() { if (slug === current) timer = setTimeout(refresh, 5000); });
  }

  function refresh() { if (current) ask(url(current)); }

  function sync() {
    var slug = ST.provider && ST.provider.slug || '';
    var next = slug.indexOf('local/') === 0 ? slug : '';
    if (next === current) return;
    current = next;
    clearTimeout(timer);
    box.hidden = true;
    refresh();
  }

  wanSave.onclick = function() {
    var slug = current;
    wanSave.disabled = true; text.textContent = 'Checking Wan2GP…';
    fetch('/studio/api/local/wan2gp', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({target: wanPath.value})})
      .then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); })
      .then(function(res) {
        wanSave.disabled = false;
        if (res.ok) return refresh();
        if (slug === current) text.textContent = res.d.error && res.d.error.message || 'Something went wrong.';
      }).catch(function() { wanSave.disabled = false; text.textContent = 'Could not check Wan2GP.'; });
  };

  button.onclick = function() {
    button.hidden = true;
    if (button.dataset.action !== 'engine') return ask(url(current) + '/download', {method: 'POST'});
    var slug = current;
    fetch('/studio/api/local/engine/install', {method: 'POST'}).then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); })
      .then(function(res) {
        if (!res.ok && slug === current) text.textContent = res.d.error && res.d.error.message || 'Something went wrong.';
        else refresh();
      }).catch(function() { if (slug === current) timer = setTimeout(refresh, 5000); });
  };

  var select = window.stSelectModel;
  window.stSelectModel = function() {
    select.apply(this, arguments);
    sync();
  };
  sync();
})();
