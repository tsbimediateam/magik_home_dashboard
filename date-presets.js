// Date range buttons shared by the data pages: Today, Yesterday, Last 7 Days, This Month, Custom.
// Usage: const dp = DatePresets.attach({ mount, from, to, fields, initial });
//   mount  – element the buttons go into
//   from/to – the page's <input type="date"> elements; a button fills them and fires 'change'
//   fields – elements holding those inputs, shown only for Custom
// Call dp.select(dp.initial) once the page has loaded its data.
(function () {
  const css = `
  .dp-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .dp-chip { border: 1px solid #E7DFD3; background: #fff; color: #273D36; border-radius: 999px; padding: 7px 16px;
    font: 500 13px Inter, sans-serif; cursor: pointer; transition: all .15s; white-space: nowrap; }
  .dp-chip:hover { border-color: #E87524; color: #E87524; }
  .dp-chip.on { background: #273D36; border-color: #273D36; color: #fff; }
  .dp-range { font: 12px Inter, sans-serif; color: #6B7570; margin-left: 4px; }`;
  const style = document.createElement('style');
  style.textContent = css;
  document.head.appendChild(style);

  const PRESETS = [['today', 'Today'], ['yesterday', 'Yesterday'], ['7d', 'Last 7 Days'], ['month', 'This Month'], ['custom', 'Custom']];
  const istToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
  const shift = (iso, days) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + days); return d.toISOString().slice(0, 10); };
  const nice = iso => new Date(iso + 'T00:00:00Z').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });

  function rangeFor(p) {
    const t = istToday();
    if (p === 'today') return [t, t];
    if (p === 'yesterday') { const y = shift(t, -1); return [y, y]; }
    if (p === '7d') return [shift(t, -6), t];
    if (p === 'month') return [t.slice(0, 8) + '01', t];
    return null;
  }

  function attach({ mount, from, to, fields = [], initial = 'today' }) {
    const row = document.createElement('div');
    row.className = 'dp-row';
    row.innerHTML = PRESETS.map(([k, l]) => `<button type="button" class="dp-chip" data-p="${k}">${l}</button>`).join('') +
      '<span class="dp-range"></span>';
    mount.prepend(row);
    const label = row.querySelector('.dp-range');
    let current = null;

    const showLabel = () => {
      const f = from.value, t = to.value;
      label.textContent = current === 'custom' ? '' : f && t ? (f === t ? nice(f) : `${nice(f)} – ${nice(t)}`) : '';
    };
    function select(p, fire = true) {
      current = p;
      row.querySelectorAll('.dp-chip').forEach(c => c.classList.toggle('on', c.dataset.p === p));
      fields.forEach(el => { el.style.display = p === 'custom' ? '' : 'none'; });
      const r = rangeFor(p);
      if (r) { from.value = r[0]; to.value = r[1]; }
      showLabel();
      if (fire) to.dispatchEvent(new Event('change', { bubbles: true }));
    }
    row.addEventListener('click', e => { const b = e.target.closest('.dp-chip'); if (b) select(b.dataset.p); });
    // Typing a date by hand is a custom range
    [from, to].forEach(el => el.addEventListener('input', () => { if (current !== 'custom') select('custom', false); }));
    fields.forEach(el => { el.style.display = 'none'; });
    return { select, initial, get preset() { return current; } };
  }

  window.DatePresets = { attach };
})();
