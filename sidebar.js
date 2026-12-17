// The side menu for pages that don't have it built in (CRM, Call Center, Leads and Campaign dashboards).
// Same links and look as the Overview; on phones it slides in from a menu button.
(() => {
  const here = location.pathname.split('/').pop() || 'index.html';
  const links = [
    ['index.html', 'space_dashboard', 'Overview'],
    'Data',
    ['crm.html', 'group', 'CRM Data'],
    ['call-center.html', 'headset_mic', 'Call Center Data'],
    'Dashboards',
    ['leads-dashboard.html', 'target', 'Leads Dashboard'],
    ['campaign-dashboard.html', 'campaign', 'Campaign Dashboard'],
    'Calendars',
    ['calendar.html?type=scheduled', 'event', 'Meetings Scheduled'],
    ['calendar.html?type=done', 'event_available', 'Meetings Done'],
    'Leads',
    ['dead-leads.html', 'person_off', 'Dead Leads'],
  ];
  const css = `
  .mh-side { position: fixed; inset: 0 auto 0 0; width: 240px; background: #fff; border-right: 1px solid #E7DFD3; display: flex; flex-direction: column; z-index: 45; transition: transform .2s; font-family: Inter, sans-serif; }
  .mh-side .mh-logo { height: 72px; display: flex; align-items: center; padding: 0 20px; border-bottom: 2px solid #E87524; flex: none; }
  .mh-side .mh-logo img { height: 34px; }
  .mh-side nav { padding: 16px 12px; display: flex; flex-direction: column; gap: 4px; overflow-y: auto; }
  .mh-side nav a { display: flex; align-items: center; gap: 12px; padding: 11px 14px; border-radius: 10px; font-size: 14px; font-weight: 500; color: #6B7570; text-decoration: none; }
  .mh-side nav a:hover { background: #F7F4EF; color: #273D36; }
  .mh-side nav a.on { background: #273D36; color: #fff; }
  .mh-side nav a .material-symbols-outlined { font-size: 20px; }
  .mh-side .mh-sep { margin: 10px 14px 4px; font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: #9AA19D; }
  body.mh-has-side { padding-left: 240px; }
  /* These pages have a full-width fixed header; start it after the menu */
  body.mh-has-side > header.fixed { left: 240px !important; width: auto !important; right: 0 !important; }
  .mh-menu { display: none; position: fixed; left: 12px; bottom: 16px; z-index: 46; width: 48px; height: 48px; border-radius: 50%; border: 0; background: #273D36; color: #fff; box-shadow: 0 6px 20px rgba(0,0,0,.2); cursor: pointer; align-items: center; justify-content: center; }
  @media (max-width: 1024px) {
    body.mh-has-side { padding-left: 0; }
    body.mh-has-side > header.fixed { left: 0 !important; }
    .mh-side { transform: translateX(-100%); box-shadow: 0 0 40px rgba(0,0,0,.15); }
    .mh-side.open { transform: none; }
    .mh-menu { display: inline-flex; }
  }`;
  const style = document.createElement('style');
  style.textContent = css;
  document.head.appendChild(style);
  if (!document.querySelector('link[href*="Material+Symbols"]')) {
    const l = document.createElement('link');
    l.rel = 'stylesheet';
    l.href = 'https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap';
    document.head.appendChild(l);
  }
  const side = document.createElement('aside');
  side.className = 'mh-side';
  side.innerHTML = `<div class="mh-logo"><a href="index.html"><img alt="Magick Home" src="logo.png"></a></div><nav>` +
    links.map(x => typeof x === 'string' ? `<div class="mh-sep">${x}</div>`
      : `<a href="${x[0]}"${x[0] === here ? ' class="on"' : ''}><span class="material-symbols-outlined">${x[1]}</span>${x[2]}</a>`).join('') +
    '</nav>';
  const btn = document.createElement('button');
  btn.className = 'mh-menu';
  btn.setAttribute('aria-label', 'Menu');
  btn.innerHTML = '<span class="material-symbols-outlined">menu</span>';
  btn.addEventListener('click', e => { e.stopPropagation(); side.classList.toggle('open'); });
  document.addEventListener('click', e => { if (!e.target.closest('.mh-side')) side.classList.remove('open'); });
  document.body.prepend(side, btn);
  document.body.classList.add('mh-has-side');
})();
