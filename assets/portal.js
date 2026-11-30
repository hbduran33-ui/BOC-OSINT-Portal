/* RMO OSINT Seizure Portal — shared UI: agency header + menu, theme, data loading, formatters, maps and charts.
   Loaded in <head> so the saved theme applies before first paint. Requires d3 + topojson for maps. */
(function () {
  const KEY = 'rmo-osint-theme';
  const root = document.documentElement;
  const mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  const stored = () => { try { return localStorage.getItem(KEY); } catch (_) { return null; } };
  const apply = t => { if (t === 'light' || t === 'dark') root.dataset.theme = t; else root.dataset.theme = (mq && mq.matches) ? 'dark' : 'light'; };
  apply(stored());
  const isDark = () => root.dataset.theme === 'dark';
  const listeners = [];
  const emit = () => { syncBtn(); listeners.forEach(fn => { try { fn(); } catch (e) { console.error(e); } }); };
  if (mq && mq.addEventListener) mq.addEventListener('change', () => { if (!stored()) { apply(null); emit(); } });

  const SUN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  const MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
  let btn = null;
  function syncBtn() { if (!btn) return; btn.innerHTML = isDark() ? SUN : MOON; btn.setAttribute('aria-label', isDark() ? 'Switch to light theme' : 'Switch to dark theme'); btn.title = btn.getAttribute('aria-label'); }
  /* ---------------- agency header, menu bar, footer (same on every page) ---------------- */
  const NAV = [
    ['overview', '', 'Overview', ''],
    ['ph', 'seizure-register/', 'Philippine Seizures', ''],
    ['from', 'seizure-register/from-ph.html', 'Seizures from the Philippines', ''],
    ['world', 'seizure-register/world.html', 'World Seizures', ''],
    ['sources', 'source-register/', 'Sources', 'minor'],
  ];
  function pst() {
    return new Date().toLocaleString('en-PH', { timeZone: 'Asia/Manila', day: 'numeric', month: 'long', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true });
  }
  function chrome() {
    const host = document.getElementById('chrome');
    if (!host) return;
    const base = (host.dataset.base || '.').replace(/\/$/, '');
    const active = host.dataset.active;
    const href = p => `${base}/${p}`;
    host.outerHTML = `
      <header class="agency"><div class="agency-inner">
        <span class="agency-mark" aria-hidden="true"><b>RMO</b></span>
        <a class="agency-name" href="${href('')}">
          <strong>RMO OSINT Seizure Portal</strong>
        </a>
        <div class="agency-time">Philippine Standard Time:<br><b id="pst-clock">${pst()}</b><br><span class="upd" id="h-upd">Data updated daily at 12:00 AM &amp; 12:00 PM</span></div>
      </div></header>
      <nav class="menubar" aria-label="Main"><div class="menubar-inner">
        ${NAV.map(([k, p, l, c]) => `<a class="${[c, k === active ? 'active' : ''].join(' ')}" href="${href(p)}"${k === active ? ' aria-current="page"' : ''}>${l}</a>`).join('')}
        <span class="spacer"></span>
      </div></nav>`;
    setInterval(() => { const c = document.getElementById('pst-clock'); if (c) c.textContent = pst(); }, 20000);
    const f = document.getElementById('site-footer');
    if (f) f.outerHTML = `<footer class="site-footer"><div class="site-footer-inner">
        <span><b>RMO OSINT Seizure Portal</b> · Research and Analysis Unit, Risk Management Office, Bureau of Customs<br>
        100% open-source information · every record links to its original public report · no restricted law-enforcement data</span>
        <span>Updated daily at 12:00 AM and 12:00 PM Philippine Standard Time<br>Rolling 3-year data window · <a href="${href('source-register/')}">Reputable sources</a></span>
      </div></footer>`;
  }

  /* label table cells so rows become readable cards on phones */
  new MutationObserver(() => {
    for (const td of document.querySelectorAll('table.stack td:not([data-l])')) {
      let i = 0, p = td; while ((p = p.previousElementSibling)) i += p.colSpan;
      const th = td.closest('table').tHead?.rows[0]?.cells[i];
      td.dataset.l = th ? th.textContent : '';
    }
  }).observe(document, { childList: true, subtree: true });

  document.addEventListener('DOMContentLoaded', () => {
    chrome();
    const nav = document.querySelector('.menubar-inner'); if (!nav) return;
    btn = document.createElement('button'); btn.type = 'button'; btn.className = 'theme-toggle';
    btn.addEventListener('click', () => {
      const next = isDark() ? 'light' : 'dark';
      try { localStorage.setItem(KEY, next); } catch (_) {}
      apply(next); emit();
    });
    nav.appendChild(btn); syncBtn();
  });

  /* ---------------- formatters ---------------- */
  const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  const num = n => (n == null || n === '' ? '—' : Number(n).toLocaleString('en-PH', { maximumFractionDigits: 3 }));
  function php(v, short = true) {
    if (v == null || v === '' || isNaN(v) || Number(v) === 0) return '—';
    v = Number(v);
    if (!short) return '₱' + v.toLocaleString('en-PH', { maximumFractionDigits: 0 });
    if (v >= 1e9) return '₱' + (v / 1e9).toFixed(v >= 1e10 ? 1 : 2).replace(/\.0+$/, '') + 'B';
    if (v >= 1e6) return '₱' + (v / 1e6).toFixed(v >= 1e8 ? 0 : 1).replace(/\.0$/, '') + 'M';
    if (v >= 1e3) return '₱' + (v / 1e3).toFixed(0) + 'K';
    return '₱' + v.toFixed(0);
  }
  function usd(v) {
    if (v == null || v === '' || isNaN(v) || Number(v) === 0) return '—';
    v = Number(v);
    if (v >= 1e9) return 'US$' + (v / 1e9).toFixed(v >= 1e10 ? 1 : 2).replace(/\.0+$/, '') + 'B';
    if (v >= 1e6) return 'US$' + (v / 1e6).toFixed(v >= 1e8 ? 0 : 1).replace(/\.0$/, '') + 'M';
    if (v >= 1e3) return 'US$' + (v / 1e3).toFixed(0) + 'K';
    return 'US$' + v.toFixed(0);
  }
  function local(v, cur) {
    if (v == null || v === '' || !cur) return '';
    v = Number(v);
    const n = v >= 1e9 ? (v / 1e9).toFixed(2).replace(/\.?0+$/, '') + 'B' : v >= 1e6 ? (v / 1e6).toFixed(1).replace(/\.0$/, '') + 'M' : v >= 1e3 ? (v / 1e3).toFixed(0) + 'K' : v.toFixed(0);
    return `${cur} ${n}`;
  }
  const pct = (v, t) => !t ? '' : ((v / t * 100) >= 10 ? (v / t * 100).toFixed(0) : (v / t * 100).toFixed(1)) + '%';
  const fmtDate = iso => { if (!iso) return '—'; const d = new Date(iso.length <= 10 ? iso + 'T00:00:00+08:00' : iso); return d.toLocaleDateString('en-PH', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'Asia/Manila' }); };
  const fmtDateTime = iso => { if (!iso) return '—'; const d = new Date(iso); return d.toLocaleString('en-PH', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Manila' }) + ' PHT'; };
  const qty = r => r.quantity == null ? '—' : `${num(r.quantity)} ${esc(r.unit || '')}`;
  const route = r => {
    const o = r.origin || '', d = r.destination || '';
    if (!o && (!d || d === 'Philippines')) return '<span class="sub">Domestic</span>';
    return `${esc(o || '?')} → ${esc(d || '?')}`;
  };

  /* ---------------- source reputation badge ---------------- */
  const REP_TEXT = {
    A: 'A · Official source (government agency or international body)',
    B: 'B · International news agency / outlet of record',
    C: 'C · Established national media',
    D: 'D · Regional or specialist outlet',
  };
  function rep(label) {
    const k = String(label || '').slice(0, 1);
    return REP_TEXT[k] ? `<span class="rep rep-${k}" title="${REP_TEXT[k]}">${k}</span>` : '';
  }
  const repLegend = () => `<div class="rep-legend"><span><b>Source reputation:</b></span>${Object.entries(REP_TEXT).map(([k, t]) => `<span>${rep(k)}${t.slice(4)}</span>`).join('')}</div>`;

  /* ---------------- tooltip ---------------- */
  function tooltip() {
    let el = document.getElementById('tooltip');
    if (!el) { el = document.createElement('div'); el.id = 'tooltip'; el.className = 'map-tooltip'; document.body.appendChild(el); }
    return {
      show(ev, html) {
        el.innerHTML = html; el.style.display = 'block';
        const w = el.offsetWidth, h = el.offsetHeight;
        let x = ev.clientX + 14, y = ev.clientY + 14;
        if (x + w > innerWidth - 8) x = ev.clientX - w - 14;
        if (y + h > innerHeight - 8) y = ev.clientY - h - 14;
        el.style.left = x + 'px'; el.style.top = y + 'px';
      },
      hide() { el.style.display = 'none'; },
    };
  }
  const tok = n => getComputedStyle(root).getPropertyValue(n).trim();

  /* ---------------- data ---------------- */
  function loadData(base = '.') {
    const j = p => fetch(`${base}/data/${p}?t=${Date.now()}`).then(r => { if (!r.ok) throw new Error(p); return r.json(); });
    return Promise.all([j('meta.json').catch(() => ({})), j('seizures.json'), j('sources.json').catch(() => ({ rows: [] }))])
      .then(([meta, s, src]) => ({ meta, rows: s.rows || [], sources: src.rows || [] }));
  }
  // World files: one compact JSON per month, listed in data/world_index.json
  function loadWorldIndex(base = '.') {
    return fetch(`${base}/data/world_index.json?t=${Date.now()}`).then(r => r.ok ? r.json() : { months: [] }).catch(() => ({ months: [] }));
  }
  function loadWorldMonths(base, months) {
    return Promise.all(months.map(m => fetch(`${base}/data/world/${m}.json`).then(r => r.ok ? r.json() : null).catch(() => null)))
      .then(files => files.filter(Boolean).flatMap(f => f.rows.map(row => {
        const r = Object.fromEntries(f.cols.map((c, i) => [c, row[i]]));
        r.also_reported_by = (r.also || []).map(([d, u]) => ({ domain: d, url: u })); delete r.also;
        r.scope = 'World'; r.year = Number(r.date.slice(0, 4)); r.month = r.date.slice(0, 7);
        return r;
      })));
  }
  let topoP = {};
  const topo = res => topoP[res] || (topoP[res] = fetch(`https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-${res}.json`).then(r => r.json()).catch(() => null));

  function fillUpdateInfo(meta) {
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('u-last', fmtDateTime(meta.last_updated));
    set('u-next', fmtDateTime(meta.next_scheduled));
    set('u-added', meta.records_added_last_run != null ? String(meta.records_added_last_run) : '—');
    const nx = meta.next_scheduled ? new Date(meta.next_scheduled).toLocaleString('en-PH', { timeZone: 'Asia/Manila', hour: 'numeric', minute: '2-digit', hour12: true }) : '';
    set('h-upd', meta.last_updated ? `Data updated ${fmtDateTime(meta.last_updated)}${nx ? ' · next update ' + nx : ''}` : '');
    const bf = meta.backfill || {};
    set('u-backfill', bf.months_total ? (bf.months_done >= bf.months_total ? `complete (${bf.months_total} months)` : `${bf.months_done} of ${bf.months_total} months collected so far`) : 'starting with the next update');
    set('u-window', meta.retention_from ? `${fmtDate(meta.retention_from)} – today (${meta.retention_years || 3} years)` : 'Last 3 years');
  }

  /* ---------------- Philippines bubble map ---------------- */
  // opts: svg, rows, metric 'count'|'value', selected (location), onClick(location), legendEl
  function phMap(opts) {
    if (!window.d3 || !window.topojson) return;
    topo('50m').then(t => {
      if (!t) return;
      const svgEl = opts.svg, svg = d3.select(svgEl);
      const vb = svgEl.viewBox.baseVal, W = vb.width, H = vb.height;
      const feats = topojson.feature(t, t.objects.countries).features;
      const ph = feats.find(f => f.properties.name === 'Philippines');
      const proj = d3.geoMercator().fitExtent([[16, 16], [W - 16, H - 16]], { type: 'MultiPoint', coordinates: [[116.2, 4.4], [127.2, 21.2]] });
      const path = d3.geoPath(proj);
      const tip = tooltip();
      svg.selectAll('*').remove();
      const g = svg.append('g');
      g.append('rect').attr('width', W).attr('height', H).attr('class', 'sphere');
      g.append('g').selectAll('path').data(feats.filter(f => ['Philippines', 'Malaysia', 'Indonesia', 'Taiwan', 'China', 'Vietnam', 'Brunei'].includes(f.properties.name)))
        .join('path').attr('d', path).attr('class', 'land').attr('opacity', d => d === ph ? 1 : .45);

      const agg = {};
      for (const r of opts.rows) {
        if (r.lat == null || !r.location) continue;
        const a = agg[r.location] || (agg[r.location] = { name: r.location, lat: r.lat, lon: r.lon, district: r.district, n: 0, v: 0 });
        a.n++; a.v += Number(r.value_php || 0);
      }
      const pts = Object.values(agg);
      const val = d => opts.metric === 'value' ? d.v : d.n;
      const max = d3.max(pts, val) || 1;
      const rs = d3.scaleSqrt().domain([0, max]).range([0, 26]);
      const totalN = pts.reduce((s, d) => s + d.n, 0), totalV = pts.reduce((s, d) => s + d.v, 0);
      g.append('g').selectAll('circle').data(pts.sort((a, b) => val(b) - val(a))).join('circle')
        .attr('class', d => 'bubble' + (d.name === opts.selected ? ' selected' : ''))
        .attr('cx', d => proj([d.lon, d.lat])[0]).attr('cy', d => proj([d.lon, d.lat])[1])
        .attr('r', d => Math.max(4, rs(val(d))))
        .on('mousemove', (ev, d) => tip.show(ev, `<div class="tt-h">${esc(d.name)}</div>
            <div class="tt-r"><span>Seizure records</span><b>${d.n.toLocaleString()} (${pct(d.n, totalN)})</b></div>
            <div class="tt-r"><span>Reported value</span><b>${php(d.v)} (${pct(d.v, totalV)})</b></div>
            ${d.district ? `<div class="tt-r"><span>BOC district</span><b>${esc(d.district.replace('Manila International Container Port', 'MICP'))}</b></div>` : ''}
            ${opts.onClick ? `<div class="tt-f">${d.name === opts.selected ? 'Click to clear filter' : 'Click to filter'}</div>` : ''}`))
        .on('mouseleave', () => tip.hide())
        .on('click', (ev, d) => opts.onClick && opts.onClick(d.name));

      const zoom = d3.zoom().scaleExtent([1, 8]).translateExtent([[0, 0], [W, H]])
        .filter(ev => ev.type === 'wheel' ? (ev.ctrlKey || ev.metaKey) : !ev.button)
        .on('zoom', ev => { g.attr('transform', ev.transform); g.selectAll('circle').attr('stroke-width', 2 / ev.transform.k); });
      svg.call(zoom).on('dblclick.zoom', null);
      addZoomTools(svgEl, svg, zoom);

      if (opts.legendEl) {
        const ref = [max, max / 4].map(v => Math.max(1, v));
        const lab = v => opts.metric === 'value' ? php(v) : Math.round(v).toLocaleString();
        opts.legendEl.innerHTML = `<span class="legend-title">Bubble size = ${opts.metric === 'value' ? 'reported value' : 'number of seizures'}</span>` +
          ref.map(v => `<span style="display:inline-flex;align-items:center;gap:6px;"><svg width="${2 * Math.max(4, rs(v)) + 4}" height="${2 * Math.max(4, rs(v)) + 4}"><circle cx="${Math.max(4, rs(v)) + 2}" cy="${Math.max(4, rs(v)) + 2}" r="${Math.max(4, rs(v))}" fill="${tok('--series')}" fill-opacity=".78"/></svg>${lab(v)}</span>`).join('') +
          `<span>Drag to pan · ⌘/Ctrl + scroll to zoom</span>`;
      }
    });
  }

  function addZoomTools(svgEl, svg, zoom) {
    const wrap = svgEl.parentElement;
    let tools = wrap.querySelector('.map-tools');
    if (!tools) {
      tools = document.createElement('div'); tools.className = 'map-tools';
      tools.innerHTML = '<button type="button" data-z="in" aria-label="Zoom in">+</button><button type="button" data-z="out" aria-label="Zoom out">−</button><button type="button" data-z="reset" aria-label="Reset view">⟲</button>';
      wrap.appendChild(tools);
    }
    tools.onclick = ev => {
      const b = ev.target.closest('button'); if (!b) return;
      const s = svg.transition().duration(250);
      if (b.dataset.z === 'in') s.call(zoom.scaleBy, 1.6); else if (b.dataset.z === 'out') s.call(zoom.scaleBy, 1 / 1.6); else s.call(zoom.transform, d3.zoomIdentity);
    };
  }

  /* ---------------- world choropleth (origin / linked countries) ---------------- */
  const GEO_ALIASES = { 'United States': 'United States of America', 'Hong Kong': 'China', 'Macau': 'China', 'Czechia': 'Czech Rep.',
    'Dominican Republic': 'Dominican Rep.', "Côte d'Ivoire": "Côte d'Ivoire", 'Bosnia and Herzegovina': 'Bosnia and Herz.',
    'Democratic Republic of the Congo': 'Dem. Rep. Congo', 'Central African Republic': 'Central African Rep.', 'South Sudan': 'S. Sudan',
    'Solomon Islands': 'Solomon Is.', 'Equatorial Guinea': 'Eq. Guinea', 'Timor-Leste': 'Timor-Leste', 'eSwatini': 'eSwatini',
    'Singapore': 'Singapore', 'Bahrain': 'Bahrain', 'Malta': 'Malta', 'Trinidad and Tobago': 'Trinidad and Tobago', 'Macedonia': 'North Macedonia' };
  const P_NOTE = 'Origin of these shipments';
  function worldMap(opts) {
    if (!window.d3 || !window.topojson) return;
    topo('50m').then(t => {
      if (!t) return;
      const svgEl = opts.svg, svg = d3.select(svgEl);
      const vb = svgEl.viewBox.baseVal, W = vb.width, H = vb.height;
      const geo = topojson.feature(t, t.objects.countries);
      const names = new Set(geo.features.map(f => f.properties.name));
      const counts = {}, labels = {};
      for (const [c, n] of Object.entries(opts.counts)) { const g = names.has(c) ? c : (GEO_ALIASES[c] || c); counts[g] = (counts[g] || 0) + n; (labels[g] = labels[g] || []).push(c); }
      const th = opts.thresholds || [1, 2, 3, 5, 10];
      const valueFmt = opts.fmt || (v => v.toLocaleString());
      const ramp = ['--b2', '--b3', '--b4', '--b5', '--b6'].map(tok);
      const band = n => { if (!n) return -1; let b = 0; th.forEach((x, i) => { if (n >= x) b = i; }); return b; };
      const fill = n => band(n) < 0 ? tok('--nodata') : ramp[band(n)];
      const total = Object.values(counts).reduce((a, b) => a + b, 0);
      const tip = tooltip();
      svg.selectAll('*').remove();
      const proj = d3.geoNaturalEarth1().rotate([-150, 0]).fitExtent([[8, 8], [W - 8, H - 8]], { type: 'Sphere' });
      const path = d3.geoPath(proj);
      const g = svg.append('g');
      g.append('path').attr('class', 'sphere').attr('d', path({ type: 'Sphere' }));
      g.append('path').attr('class', 'grat').attr('d', path(d3.geoGraticule10()));
      const cs = g.append('g').selectAll('path').data(geo.features.filter(f => f.properties.name !== 'Antarctica')).join('path')
        .attr('d', path)
        .attr('class', d => 'country' + (counts[d.properties.name] ? ' has' : '') + (d.properties.name === 'Philippines' ? ' ph' : ''))
        .attr('fill', d => d.properties.name === 'Philippines' && !opts.phCounts ? tok('--land') : fill(counts[d.properties.name] || 0))
        .on('mousemove', (ev, d) => {
          const nm = d.properties.name, n = counts[nm] || 0;
          if (nm === 'Philippines' && !opts.phCounts) return tip.show(ev, `<div class="tt-h">Philippines</div><div class="tt-r"><span>${P_NOTE}</span></div>`);
          tip.show(ev, `<div class="tt-h"><i style="background:${fill(n)}"></i>${esc((labels[nm] || [nm]).join(' / '))}</div>` +
            (n ? `<div class="tt-r"><span>${opts.unitLabel || 'Seizures'}</span><b>${valueFmt(n)}</b></div><div class="tt-r"><span>Share</span><b>${pct(n, total)}</b></div>${opts.onClick ? '<div class="tt-f">Click to filter</div>' : ''}` : `<div class="tt-r"><span>No linked seizures</span></div>`));
        })
        .on('mouseleave', () => tip.hide())
        .on('click', (ev, d) => { const l = labels[d.properties.name]; if (l && opts.onClick) opts.onClick(l[0]); });
      cs.filter('.ph').raise();
      const zoom = d3.zoom().scaleExtent([1, 8]).translateExtent([[0, 0], [W, H]])
        .filter(ev => ev.type === 'wheel' ? (ev.ctrlKey || ev.metaKey) : !ev.button)
        .on('zoom', ev => g.attr('transform', ev.transform));
      svg.call(zoom).on('dblclick.zoom', null);
      addZoomTools(svgEl, svg, zoom);
      if (opts.legendEl) {
        const labs = th.map((x, i) => { const nx = th[i + 1]; return nx == null ? `${x}+` : (nx - 1 === x ? `${x}` : `${x}–${nx - 1}`); });
        opts.legendEl.innerHTML = `<span class="legend-title">${opts.legendTitle || 'Seizures per country'}</span><div class="legend-ramp">
          <div class="legend-step"><i style="background:${tok('--nodata')}"></i><span>0</span></div>
          ${labs.map((l, i) => `<div class="legend-step"><i style="background:${ramp[i]}"></i><span>${l}</span></div>`).join('')}</div>
          <span><span style="display:inline-block;width:12px;height:10px;border:1.5px solid ${tok('--gold')};border-radius:2px;vertical-align:-1px;"></span> Philippines</span>${opts.extraLegend || ''}`;
      }
    });
  }

  /* ---------------- ranked bars ---------------- */
  // opts: limit, total, selected, onClick(key), ranks, title, fmt(v)
  function bars(el, counts, opts = {}) {
    const entries = Object.entries(counts).filter(([k, v]) => k && k !== 'undefined' && v > 0).sort((a, b) => b[1] - a[1]);
    const shown = opts.limit ? entries.slice(0, opts.limit) : entries;
    const total = opts.total ?? entries.reduce((a, [, v]) => a + v, 0);
    const max = shown.length ? shown[0][1] : 1;
    const f = opts.fmt || (v => v.toLocaleString());
    if (!shown.length) { el.innerHTML = (opts.title ? `<div class="bar-group-title">${esc(opts.title)}</div>` : '') + '<div class="empty-note">No records in selection.</div>'; return; }
    el.innerHTML = (opts.title ? `<div class="bar-group-title">${esc(opts.title)}</div>` : '') + shown.map(([k, v], i) => {
      const cls = ['bar-row', opts.onClick ? 'clickable' : '', k === opts.selected ? 'selected' : ''].join(' ');
      return `<div class="${cls}" data-k="${esc(k)}" ${opts.onClick ? 'role="button" tabindex="0"' : ''} title="${esc(k)} · ${esc(f(v))} (${pct(v, total)})">
        <div class="bar-label">${opts.ranks ? `<span class="bar-rank">${String(i + 1).padStart(2, '0')}</span>` : ''}<span>${esc(k)}</span></div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.max(0.8, v / max * 100).toFixed(1)}%"></div></div>
        <div class="bar-val">${esc(f(v))}<small>${pct(v, total)}</small></div></div>`;
    }).join('');
    if (opts.onClick) el.querySelectorAll('.bar-row').forEach(row => {
      const go = () => opts.onClick(row.dataset.k);
      row.addEventListener('click', go);
      row.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    });
  }

  /* ---------------- monthly column chart (one measure at a time) ---------------- */
  function monthly(el, rows, metric, endIso, nMonths = 12) {
    const end = endIso ? new Date(endIso) : new Date();
    const months = [];
    for (let i = nMonths - 1; i >= 0; i--) {
      const d = new Date(Date.UTC(end.getUTCFullYear(), end.getUTCMonth() - i, 1));
      months.push(d.toISOString().slice(0, 7));
    }
    const agg = Object.fromEntries(months.map(m => [m, { n: 0, v: 0 }]));
    const vk = metric === 'usd' ? 'value_usd' : 'value_php';
    for (const r of rows) { const a = agg[r.month]; if (a) { a.n++; a.v += Number(r[vk] || 0); } }
    const val = m => metric === 'count' ? agg[m].n : agg[m].v;
    const mf = metric === 'usd' ? usd : php;
    const W = Math.max(320, el.clientWidth || 640), H = 240, L = 56, R = 8, T = 12, B = 30;
    const max = Math.max(1, ...months.map(val));
    const nice = (() => { const p = Math.pow(10, Math.floor(Math.log10(max / 4))); let st = [1, 2, 2.5, 5, 10].find(x => x * p * 4 >= max) * p; if (metric === 'count') st = Math.max(1, Math.ceil(st)); return st; })();
    const top = nice * 4;
    const bw = (W - L - R) / months.length, gap = Math.min(10, bw * 0.28);
    const y = v => T + (H - T - B) * (1 - v / top);
    const fy = v => metric === 'count' ? v.toLocaleString() : mf(v);
    const lbl = m => { const d = new Date(m + '-01T00:00:00Z'); return d.toLocaleDateString('en-PH', { month: 'short', timeZone: 'UTC' }) + (m.endsWith('-01') || (m === months[0] && !months[1].endsWith('-01')) ? ` '${m.slice(2, 4)}` : ''); };
    let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="display:block;max-width:100%" role="img" aria-label="Seizures per month">`;
    for (let i = 0; i <= 4; i++) { const v = nice * i; s += `<line class="gridline" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><g class="axis"><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${fy(v)}</text></g>`; }
    months.forEach((m, i) => {
      const x = L + i * bw + gap / 2, h = (H - T - B) - (y(val(m)) - T);
      if (val(m) > 0) s += `<path class="col" d="M${x},${H - B} V${y(val(m)) + 4} q0,-4 4,-4 h${bw - gap - 8} q4,0 4,4 V${H - B} Z"/>`;
      s += `<rect class="hit" x="${L + i * bw}" y="${T}" width="${bw}" height="${H - T - B}" data-m="${m}"/>`;
      s += `<g class="axis"><text x="${x + (bw - gap) / 2}" y="${H - 10}" text-anchor="middle">${lbl(m)}</text></g>`;
    });
    s += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" stroke="${tok('--axis')}"/></svg>`;
    el.innerHTML = s;
    const tip = tooltip();
    el.querySelectorAll('.hit').forEach(h => {
      h.addEventListener('mousemove', ev => { const m = h.dataset.m, a = agg[m]; tip.show(ev, `<div class="tt-h">${new Date(m + '-01T00:00:00Z').toLocaleDateString('en-PH', { month: 'long', year: 'numeric', timeZone: 'UTC' })}</div><div class="tt-r"><span>Seizure records</span><b>${a.n}</b></div><div class="tt-r"><span>Reported value</span><b>${mf(a.v)}</b></div>`); });
      h.addEventListener('mouseleave', () => tip.hide());
    });
  }

  /* sticky "active filters" strip: items = [{label, clear}] */
  function activeBar(el, o) {
    if (!el) return;
    const items = o.items || [];
    el.innerHTML = `<span class="count">${o.count.toLocaleString()} ${o.count === 1 ? o.unit[0] : o.unit[1]}</span>` +
      (items.length ? items.map((it, i) => `<button type="button" class="fchip" data-i="${i}" title="Remove this filter">${esc(it.label)} <i aria-hidden="true">✕</i></button>`).join('')
        : `<span class="none">No filters — showing everything</span>`) +
      (items.length ? `<button type="button" class="btn btn-sm reset">Clear all</button>` : '');
    el.querySelectorAll('.fchip').forEach(b => b.addEventListener('click', () => items[+b.dataset.i].clear()));
    const r = el.querySelector('.reset'); if (r) r.addEventListener('click', o.onReset);
  }
  // Items for plain <select>/<input> filters: label = field label + chosen option.
  function fieldItems(ids, after) {
    const out = [];
    for (const id of ids) {
      const el = document.getElementById(id); if (!el || !el.value) continue;
      const lab = (document.querySelector(`label[for="${id}"]`)?.textContent || '').replace(/\s*\(.*\)$/, '');
      const val = el.tagName === 'SELECT' ? el.options[el.selectedIndex].text : `"${el.value}"`;
      out.push({ label: `${lab}: ${val}`, clear: () => { el.value = ''; el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input')); after && after(); } });
    }
    return out;
  }

  function downloadCSV(filename, header, rows) {
    const lines = [header.join(',')].concat(rows.map(r => r.map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(',')));
    const blob = new Blob(['﻿' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
  }

  window.PORTAL = { rep, repLegend, activeBar, fieldItems, esc, num, php, usd, local, loadWorldIndex, loadWorldMonths, pct, fmtDate, fmtDateTime, qty, route, tooltip, tok, loadData, fillUpdateInfo, phMap, worldMap, bars, monthly, downloadCSV, onTheme: fn => listeners.push(fn), isDark };
})();
