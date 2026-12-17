// Qualified leads (QL), shared by every page.
// A QL is a call center row with Floor Plan = Yes and Meeting Status = Active, Meeting Postponed,
// Meeting Scheduled, Waiting for floor plan or Meeting Done (any "Meeting Done …"). It counts in its QL month: its date is the later of
// the row's Created On date and the first day of its QL month, so a lead created in November but
// qualified in December counts in December. A phone counts once per QL month.
const Qualified = (() => {
  const MON = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
  const txt = v => String(v == null ? '' : v).replace(/\s+/g, ' ').trim();
  const STATUS = /^(active|meeting postponed|meeting scheduled|waiting for floor ?plan|meeting done\b.*)$/i;
  const phones = v => (String(v || '').match(/\d{10,}/g) || []).map(d => d.slice(-10));

  // First day of the QL month ("Dec-2026", "Dec-26", "December 2026") as YYYY-MM-DD
  function monthStart(v) {
    const m = txt(v).match(/^([a-z]{3})[a-z]*[-\s'.]*(\d{2,4})$/i);
    const mo = m && MON[m[1].toLowerCase()];
    if (!mo) return '';
    const y = m[2].length === 2 ? '20' + m[2] : m[2];
    return `${y}-${String(mo).padStart(2, '0')}-01`;
  }

  // Call center rows (parsed CSV objects) -> [{ date, phones, row }]
  function rows(cc) {
    const seen = new Set(), out = [];
    cc.forEach(r => {
      if (!/^yes/i.test(txt(r['Floor Plan'])) || !STATUS.test(txt(r['Meeting Status']))) return;
      const start = monthStart(r['QL month']);
      const date = [txt(r['Created On']), start].filter(Boolean).sort().pop();
      const ps = phones(r['Phone number']);
      if (!date) return;
      const k = (ps[0] || txt(r['Customer Name'])) + '|' + date.slice(0, 7);
      if (seen.has(k)) return;
      seen.add(k);
      out.push({ date, phones: ps, row: r });
    });
    return out;
  }

  return { rows, phones };
})();
