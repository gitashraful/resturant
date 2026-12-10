(() => {
  const $ = (s, r = document) => r.querySelector(s);
  // mobile nav
  const burger = $('.burger'), nav = $('#menu-links');
  burger.addEventListener('click', () => {
    const open = nav.classList.toggle('open');
    burger.setAttribute('aria-expanded', open);
    burger.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  });
  nav.addEventListener('click', e => { if (e.target.tagName === 'A') { nav.classList.remove('open'); burger.setAttribute('aria-expanded', false); } });

  // menu tabs (arrow-key accessible)
  const tabs = [...document.querySelectorAll('[role=tab]')];
  const show = t => {
    tabs.forEach(x => { x.setAttribute('aria-selected', x === t); document.getElementById(x.getAttribute('aria-controls')).hidden = x !== t; });
    t.focus();
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => show(t));
    t.addEventListener('keydown', e => {
      if (e.key === 'ArrowRight') show(tabs[(i + 1) % tabs.length]);
      if (e.key === 'ArrowLeft') show(tabs[(i - 1 + tabs.length) % tabs.length]);
    });
  });

  // reservation form
  const form = $('#res-form'), status = $('#status'), slot = $('#slot');
  const showErrors = errs => {
    form.querySelectorAll('.err').forEach(el => { const m = errs[el.dataset.for] || ''; el.textContent = m;
      const f = form.elements[el.dataset.for]; if (f) { f.setAttribute('aria-invalid', !!m); if (m) f.setAttribute('aria-describedby', ''); } });
    if (errs.form) { status.textContent = errs.form; status.className = 'status bad'; }
  };
  $('#day').addEventListener('change', async e => {
    slot.innerHTML = '<option value="">Loading…</option>';
    try {
      const r = await fetch('/api/slots?day=' + e.target.value);
      const times = await r.json();
      slot.innerHTML = times.length ? '<option value="">Choose a time</option>' + times.map(t => `<option>${t}</option>`).join('') : '<option value="">Choose a valid date</option>';
    } catch { slot.innerHTML = '<option value="">Could not load times</option>'; }
  });
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const btn = form.querySelector('button[type=submit]');
    btn.disabled = true; status.textContent = 'Booking your table…'; status.className = 'status';
    showErrors({});
    try {
      const r = await fetch(form.action, { method: 'POST', body: new FormData(form), headers: { 'X-Requested-With': 'fetch' } });
      const d = await r.json();
      if (d.ok) { status.textContent = d.message || 'Booked.'; status.className = 'status ok'; form.reset(); slot.innerHTML = '<option value="">Choose a date first</option>'; }
      else { showErrors(d.errors || {}); if (!d.errors?.form) { status.textContent = 'Please fix the highlighted fields.'; status.className = 'status bad'; } }
    } catch { status.textContent = 'Network problem. Check your connection and try again.'; status.className = 'status bad'; }
    btn.disabled = false;
  });
  $('#yr').textContent = new Date().getFullYear();
})();
