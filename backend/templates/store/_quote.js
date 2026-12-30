(function () {
  var form = document.getElementById('buy'), turn = 0;
  function set(id, text) { document.getElementById(id).textContent = text; }
  function update() {
    var mine = ++turn, q = new URLSearchParams(new FormData(form));
    q.delete('csrfmiddlewaretoken');
    fetch(form.dataset.quote + '?' + q).then(function (r) { return r.json(); }).then(function (d) {
      if (mine !== turn || !d.ok) return;
      set('qPrice', d.price); set('qShipping', d.shipping); set('qTotal', d.total);
      document.querySelectorAll('.each').forEach(function (e, i) { e.textContent = d.lines[i]; });
    }).catch(function () { set('qShipping', form.dataset.later); set('qTotal', form.dataset.later); });
  }
  form.addEventListener('change', update);
  // One press is enough; coming back from the payment page with the back button enables them again.
  form.addEventListener('submit', function () { setTimeout(function () { lock(true); }, 0); });
  window.addEventListener('pageshow', function () { lock(false); });
  function lock(on) { form.querySelectorAll('button:not([data-closed])').forEach(function (b) { b.disabled = on; }); }
  update();
})();
