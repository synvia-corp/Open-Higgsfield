// What the Marketing Studio composer adds around the page script: the quantity stepper, the Hook and Setting
// lists, and the look that follows the current mode.
(function() {
  var $ = function(id) { return document.getElementById(id); };
  var wrap = document.querySelector('.mk-wrap');
  var count = $('mkN');

  function renderCount() {
    var now = Number(count.value) || 1, max = count.options.length || 4;
    $('mkCount').textContent = now + '/' + max;
    $('mkLess').disabled = now <= 1;
    $('mkMore').disabled = now >= max;
  }
  function step(by) {
    var next = Math.min(count.options.length, Math.max(1, (Number(count.value) || 1) + by));
    count.value = String(next);
    count.dispatchEvent(new Event('change'));
    renderCount();
  }
  $('mkLess').onclick = function() { step(-1); };
  $('mkMore').onclick = function() { step(1); };

  function renderMode() {
    var video = $('mkMode').querySelector('.on').getAttribute('data-k') === 'video';
    wrap.classList.toggle('is-video', video);
    var hint = video ? 'Describe the video you want (optional)' : 'Describe the picture you want (optional)';
    $('mkBrief').setAttribute('placeholder', hint);
    var editor = $('mkComp').querySelector('.ref-editor');
    if (editor) {
      editor.setAttribute('data-placeholder', hint);
      editor.setAttribute('aria-placeholder', hint);
    }
  }

  // Generate lights up once there is something of yours to work from.
  function renderReady() {
    var typed = ($('mkBrief').value || '').trim();
    wrap.classList.toggle('is-ready', Boolean(typed || $('mkChipProduct').classList.contains('has')
      || $('mkChipAvatar').classList.contains('has') || $('mkRefs').children.length));
  }

  // the card shows the price alone
  var cost = $('mkCost');
  new MutationObserver(function() {
    if (cost.textContent.indexOf('Est. ') === 0) cost.textContent = cost.textContent.slice(5);
  }).observe(cost, {childList: true});

  new MutationObserver(renderCount).observe(count, {childList: true});
  new MutationObserver(renderMode).observe($('mkMode'), {subtree: true, attributes: true, attributeFilter: ['class']});
  new MutationObserver(renderReady).observe($('mkComp'), {subtree: true, childList: true, characterData: true,
    attributes: true, attributeFilter: ['class']});
  $('mkComp').addEventListener('input', renderReady);

  fetch('/studio/api/marketing/extras').then(function(r) { return r.json(); }).then(function(data) {
    [['mkHook', 'Hook', data.hooks], ['mkSetting', 'Setting', data.settings]].forEach(function(row) {
      var select = $(row[0]);
      select.add(new Option(row[1], ''));
      (row[2] || []).forEach(function(item) { select.add(new Option(item.label, item.id)); });
    });
  });

  renderCount();
  renderMode();
  renderReady();
})();
