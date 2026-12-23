(() => {
  'use strict';
  const D = window.OPCP;
  const $ = (sel, root = document) => root.querySelector(sel);
  const SVGNS = 'http://www.w3.org/2000/svg';
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function make(ns, tag, attrs, kids) {
    const node = ns ? document.createElementNS(ns, tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === 'text') node.textContent = v;
      else if (k === 'html') node.innerHTML = v;
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of [].concat(kids || [])) if (kid != null) node.append(kid);
    return node;
  }
  const h = (tag, attrs, ...kids) => make(null, tag, attrs, kids.flat());
  const s = (tag, attrs, ...kids) => make(SVGNS, tag, attrs, kids.flat());
  const esc = (str) => String(str).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));

  function hlJSON(src) {
    return esc(src).replace(/("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|(-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)/g,
      (m, str, colon, kw, num) => str
        ? (colon ? `<span class="t-key">${str}</span>${colon}` : `<span class="t-str">${str}</span>`)
        : kw ? `<span class="t-kw">${kw}</span>` : `<span class="t-num">${num}</span>`);
  }
  function hlText(src) {
    return esc(src).split('\n').map((line, i) => {
      if (i === 0 && /^(GET|POST|PUT|DELETE|HTTP\/|M-SEARCH|NOTIFY|CONNECT|CONNACK|SUBSCRIBE|SUBACK|PUBLISH|PINGREQ|PINGRESP|DISCONNECT)\b/.test(line)) return `<span class="t-kw">${line}</span>`;
      return line.replace(/^([A-Za-z][A-Za-z0-9_.-]*)(\s*[:=])/, '<span class="t-key">$1</span>$2');
    }).join('\n');
  }
  // Returns {text, html}: text is what Copy puts on the clipboard.
  function payloadView(p) {
    if (p == null || p === '') return null;
    if (typeof p === 'object') { const text = JSON.stringify(p, null, 2); return { text, html: hlJSON(text) }; }
    try { const text = JSON.stringify(JSON.parse(p), null, 2); return { text, html: hlJSON(text) }; }
    catch (e) { return { text: p, html: hlText(p) }; }
  }
  function copyButton(getText) {
    const btn = h('button', { class: 'btn', type: 'button', text: 'Copy' });
    btn.addEventListener('click', () => {
      const done = (ok) => { btn.textContent = ok ? 'Copied' : 'Select and copy'; setTimeout(() => { btn.textContent = 'Copy'; }, 1400); };
      try { navigator.clipboard.writeText(getText()).then(() => done(true), () => done(false)); } catch (e) { done(false); }
    });
    return btn;
  }
  function segmented(root, options, value, onChange) {
    root.replaceChildren(...options.map(([val, label]) => h('button', {
      type: 'button', 'aria-pressed': String(val === value), text: label,
      onclick: () => { for (const b of root.children) b.setAttribute('aria-pressed', String(b.dataset.v === val)); onChange(val); },
      'data-v': val,
    })));
  }
  const arrowHead = (x, y, deg, size = 9) =>
    s('polygon', { points: `0,0 ${-size},${-size * 0.5} ${-size},${size * 0.5}`, transform: `translate(${x} ${y}) rotate(${deg})` });

  /* ---------------- header and learning route ---------------- */
  // Text with `code` spans, as the route's data writes identifiers.
  const md = (str) => esc(str).replace(/`([^`]+)`/g, '<code>$1</code>');
  $('#ver').textContent = D.version;
  $('#lede').textContent = D.lede;
  $('#facts').replaceChildren(...D.facts.map(([k, v]) => h('div', {}, h('dt', { text: k }), h('dd', { text: v }))));
  $('#foot').innerHTML = D.footer;

  for (const sec of document.querySelectorAll('section.panel')) {
    if (!D[sec.id] && !(sec.id === 'flows' || sec.id === 'map')) sec.remove();
  }
  const sections = [...document.querySelectorAll('section.panel')];
  const stops = D.path.stops.filter((st) => document.getElementById(st.id));
  const refs = D.path.reference.filter((r) => document.getElementById(r.id));
  const stopNo = Object.fromEntries(stops.map((st, i) => [st.id, i + 1]));
  const navName = (id) => document.getElementById(id).dataset.nav;
  // Stops the reader has reached are remembered in this browser, so a returning reader sees where they left off.
  const SEEN_KEY = 'opcp-explorer-seen';
  let seen = new Set();
  try { seen = new Set(JSON.parse(localStorage.getItem(SEEN_KEY) || '[]')); } catch (e) { /* storage unavailable */ }
  const paintSeen = () => { for (const el of document.querySelectorAll('[data-stop-id]')) el.classList.toggle('seen', seen.has(el.dataset.stopId)); };

  const nav = $('#nav');
  nav.replaceChildren(
    h('span', { class: 'nav-group', text: 'Learn' }),
    ...stops.map((st) => h('a', { href: '#' + st.id, 'data-stop-id': st.id, 'aria-label': `Stop ${stopNo[st.id]}: ${st.title}` },
      h('span', { class: 'n', text: String(stopNo[st.id]) }), navName(st.id))),
    h('span', { class: 'nav-group', text: 'Look up' }),
    ...refs.map((r) => h('a', { href: '#' + r.id, 'aria-label': r.title }, navName(r.id))));

  // The route: a strand of filament from the spool to the nozzle, one stop per section.
  const spool = s('svg', { class: 'route-end spool', viewBox: '0 0 40 40', 'aria-hidden': 'true' },
    s('circle', { cx: 20, cy: 20, r: 17 }), s('circle', { class: 'hub', cx: 20, cy: 20, r: 6 }),
    s('path', { class: 'wind', d: 'M20 5 A15 15 0 0 1 35 20 M20 9 A11 11 0 0 1 31 20' }));
  const nozzle = s('svg', { class: 'route-end nozzle', viewBox: '0 0 40 40', 'aria-hidden': 'true' },
    s('rect', { x: 8, y: 6, width: 24, height: 16, rx: 3 }), s('path', { d: 'M13 22 H27 L22 33 H18 Z' }), s('circle', { class: 'hub', cx: 20, cy: 36, r: 2.2 }));
  $('#route').replaceChildren(spool, h('ol', {}, stops.map((st) => h('li', { 'data-stop-id': st.id },
    h('a', { href: '#' + st.id },
      h('span', { class: 'dot', text: String(stopNo[st.id]) }),
      h('b', { text: st.title }),
      h('span', { class: 'short', html: md(st.short) }))))), nozzle);
  const refLinks = () => refs.flatMap((r, i) => [i ? (i === refs.length - 1 ? ' and ' : ', ') : '', h('a', { href: '#' + r.id, text: r.title.toLowerCase() })]);
  $('#intro-ref').replaceChildren('While you build, look things up in ', ...refLinks(), '.');

  // Each stop opens with its number and its one-sentence idea, and ends with the way to the next stop.
  stops.forEach((st, i) => {
    const sec = document.getElementById(st.id), head = sec.querySelector('.panel-head');
    head.querySelector('h2').prepend(h('span', { class: 'stop-n', 'data-stop-id': st.id, title: `Stop ${i + 1} of ${stops.length}`, text: String(i + 1) }));
    head.append(h('p', { class: 'idea', html: md(st.idea) }));
    const next = stops[i + 1];
    sec.querySelector('.wrap').append(next
      ? h('a', { class: 'next-stop', href: '#' + next.id },
        h('span', { class: 'nx-label', text: `Next stop, ${i + 2} of ${stops.length}` }), h('span', { class: 'nx-title', text: next.title }))
      : h('p', { class: 'next-stop done' }, 'That is the whole model. Keep ', ...refLinks(), ' at hand while you build.'));
  });

  // Highlight the section whose top has most recently passed under the bar, and count its stop as reached.
  let navTick = 0;
  const markNav = () => {
    navTick = 0;
    let current = null;
    for (const sec of sections) if (sec.getBoundingClientRect().top <= 140) current = sec.id;
    for (const a of nav.querySelectorAll('a')) {
      const on = a.getAttribute('href') === '#' + current;
      if ((a.getAttribute('aria-current') === 'true') !== on) {
        a.setAttribute('aria-current', String(on));
        if (on && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = a.offsetLeft - nav.offsetLeft - 40;
      }
    }
    if (current && stopNo[current] && !seen.has(current)) {
      seen.add(current);
      try { localStorage.setItem(SEEN_KEY, JSON.stringify([...seen])); } catch (e) { /* storage unavailable */ }
      paintSeen();
    }
  };
  window.addEventListener('scroll', () => { if (!navTick) navTick = requestAnimationFrame(markNav); }, { passive: true });
  paintSeen();
  markNav();

  /* ---------------- map ---------------- */
  let playFlow = () => {};
  (function map() {
    const NODES = {
      slicer: { x: 40, y: 40, w: 190, h: 96 },
      printer: { x: 730, y: 40, w: 190, h: 96 },
      firmware: { x: 790, y: 188, w: 130, h: 44, sub: true },
    };
    const GEO = {
      ssdp: { d: 'M230 60 H730', lx: 480, ly: 54, heads: [[730, 60, 0], [230, 60, 180]], dash: '6 5' },
      http: { d: 'M230 90 H730', lx: 480, ly: 84, heads: [[730, 90, 0]] },
      mqtt: { d: 'M230 120 H730', lx: 480, ly: 114, heads: [[730, 120, 0], [230, 120, 180]] },
      camera: { d: 'M135 136 C135 256 745 256 745 136', lx: 440, ly: 246, heads: [[745, 136, -90]], dash: '2 5' },
      klipper: { d: 'M855 136 V188', lx: 846, ly: 167, anchor: 'end', heads: [[855, 188, 90], [855, 136, -90]], dash: '3 3' },
    };
    const svg = s('svg', { viewBox: '0 0 960 260', role: 'img', 'aria-label': D.mapCaption });
    const linkEls = {};
    for (const link of D.links) {
      const g = GEO[link.id];
      if (!g) continue;
      const grp = s('g', { class: 'map-link', 'data-ch': link.ch, tabindex: 0, role: 'button', 'aria-label': link.title },
        s('path', { class: 'wire', d: g.d, 'stroke-dasharray': g.dash }),
        g.heads.map(([x, y, deg]) => arrowHead(x, y, deg)),
        s('text', { x: g.lx, y: g.ly, 'text-anchor': g.anchor || 'middle', text: link.label }),
        s('path', { class: 'hit', d: g.d }));
      const pick = () => select(link.id);
      grp.addEventListener('click', pick);
      grp.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
      linkEls[link.id] = grp;
      svg.append(grp);
    }
    for (const [id, n] of Object.entries(NODES)) {
      const a = D.actors[id];
      svg.append(s('g', { class: 'map-node' + (n.sub ? ' sub' : '') },
        s('rect', { x: n.x, y: n.y, width: n.w, height: n.h, rx: 6 }),
        s('text', { class: 't', x: n.x + n.w / 2, y: n.y + n.h / 2 + (n.sub ? 0 : -3), 'text-anchor': 'middle', 'dominant-baseline': n.sub ? 'middle' : 'auto', text: a.name }),
        n.sub ? null : s('text', { class: 's', x: n.x + n.w / 2, y: n.y + n.h / 2 + 16, 'text-anchor': 'middle', text: a.sub })));
    }
    $('#map-svg').append(svg);
    $('#map-cap').textContent = D.mapCaption;

    let current = 'mqtt';
    function paint() {
      for (const link of D.links) {
        const node = linkEls[link.id];
        if (node) node.classList.toggle('on', link.id === current);
      }
    }
    function select(id) {
      current = id;
      paint();
      const link = D.links.find((l) => l.id === id);
      const kids = [
        h('div', {}, h('span', { class: 'chip', 'data-ch': link.ch, text: link.chLabel || link.ch })),
        h('h3', { text: link.title }),
        h('p', { text: link.text }),
        h('dl', { class: 'kv' }, link.rows.flatMap(([k, v]) => [h('dt', { text: k }), h('dd', { html: v })])),
      ];
      if (link.flow && D.flows[link.flow]) {
        kids.push(h('div', {}, h('button', { class: 'btn primary', type: 'button', text: 'Play “' + D.flows[link.flow].title + '”', onclick: () => playFlow(link.flow) })));
      }
      $('#map-detail').replaceChildren(...kids);
    }
    select(current);
  })();

  if (D.ports && D.ports.length) {
    $('#ports').hidden = false;
    $('#ports-table').replaceChildren(
      h('thead', {}, h('tr', {}, ['What', 'Where', 'Specified in'].map((t) => h('th', { text: t })))),
      h('tbody', {}, D.ports.map(([what, where, file]) => h('tr', {},
        h('td', { text: what }), h('td', { class: 'mono', style: 'font-size:12.5px', text: where }),
        h('td', { class: 'note', text: file ? file.replace(/\.md$/, '') : '' })))));
  }

  /* ---------------- flow player ---------------- */
  (function player() {
    const ORDER = ['user', 'slicer', 'printer', 'firmware'];
    const SHORT = { WebSocket: 'WS', internal: 'INT' };
    const body = $('#trace-body');
    let id = D.flowGroups[0].ids[0], cur = 0, playing = false, presenting = false, view = 'ladder', speed = 1, timer = null, raf = 0;
    let rows = [], geom = null;

    const flow = () => D.flows[id];
    const actorsOf = (f) => ORDER.filter((a) => f.steps.some((st) => st.from === a || st.to === a));

    function drawScenarios() {
      $('#scn').replaceChildren(...D.flowGroups.map((g) => h('div', { class: 'scn-row' },
        h('span', { text: g.name }),
        h('div', { class: 'opts' }, g.ids.filter((fid) => D.flows[fid]).map((fid) => h('button', {
          type: 'button', 'aria-pressed': String(fid === id), text: D.flows[fid].title, onclick: () => load(fid),
        }))))));
    }

    function drawLadder() {
      const f = flow(), actors = actorsOf(f), n = actors.length;
      const W = Math.max(body.clientWidth || 640, 110 + n * 150);
      const gut = 34, padL = gut + 58, padR = 64, head = 54, rowH = 46;
      const xs = {};
      actors.forEach((a, i) => { xs[a] = n === 1 ? W / 2 : padL + i * ((W - padL - padR) / (n - 1)); });
      const H = head + f.steps.length * rowH + 14;
      const svg = s('svg', { class: 'ladder', width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'group', 'aria-label': f.title + ' ladder diagram' });
      for (const a of actors) {
        svg.append(s('line', { class: 'life', x1: xs[a], y1: 40, x2: xs[a], y2: H - 6 }),
          s('g', { class: 'actor' }, s('rect', { x: xs[a] - 52, y: 12, width: 104, height: 28, rx: 5 }),
            s('text', { x: xs[a], y: 31, 'text-anchor': 'middle', text: D.actors[a].name })));
      }
      rows = []; geom = { xs, head, rowH, W };
      f.steps.forEach((st, i) => {
        const y0 = head + i * rowH, y = y0 + 31, x1 = xs[st.from], x2 = xs[st.to];
        const g = s('g', { class: 'row', 'data-ch': st.channel, tabindex: 0, role: 'button', 'aria-label': `Step ${i + 1}: ${st.label}` });
        g.append(s('rect', { class: 'band', x: 2, y: y0 + 1, width: W - 4, height: rowH - 2, rx: 4 }),
          s('text', { class: 'num', x: gut - 10, y: y0 + rowH / 2 + 4, 'text-anchor': 'end', text: String(i + 1) }));
        let lx;
        if (st.from === st.to) {
          g.append(s('rect', { class: 'selfbox', x: x1 - 7, y: y0 + 9, width: 14, height: rowH - 16, rx: 3 }));
          lx = x1 + 16;
        } else {
          const dir = x2 > x1 ? 1 : -1;
          const dash = st.channel === 'SSDP' || st.channel === 'mDNS' ? '6 4' : st.channel === 'internal' ? '2 3' : st.channel === 'UI' ? '1 4' : null;
          g.append(s('line', { class: 'wire', x1, y1: y, x2: x2 - dir * 7, y2: y, 'stroke-dasharray': dash }),
            s('polygon', { class: 'head', points: `${x2},${y} ${x2 - dir * 9},${y - 4.5} ${x2 - dir * 9},${y + 4.5}` }));
          lx = Math.min(x1, x2) + 10;
        }
        const label = s('text', { class: 'lbl', x: lx, y: y0 + 21 },
          s('tspan', { fill: 'var(--c)', 'font-weight': 600, text: (SHORT[st.channel] || st.channel) + '  ' }),
          s('tspan', { text: st.label }));
        g.append(label);
        g.addEventListener('click', () => { pause(); go(i, true); });
        g.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); pause(); go(i, true); } });
        svg.append(g);
        rows.push({ g, label, lx });
      });
      body.replaceChildren(svg);
      // Keep labels inside the drawing: shift left first, then truncate.
      for (const r of rows) {
        let len = r.label.getComputedTextLength();
        if (r.lx + len > W - 8) {
          const shifted = Math.max(gut + 2, W - 8 - len);
          r.label.setAttribute('x', shifted);
          const tail = r.label.lastChild;
          let text = tail.textContent;
          while (shifted + len > W - 8 && text.length > 8) { text = text.slice(0, -2); tail.textContent = text + '…'; len = r.label.getComputedTextLength(); }
        }
      }
    }

    function drawList() {
      const f = flow();
      const tb = h('tbody');
      rows = f.steps.map((st, i) => {
        const tr = h('tr', { tabindex: 0 },
          h('td', { text: String(i + 1) }),
          h('td', { text: D.actors[st.from].name }),
          h('td', { text: st.from === st.to ? '—' : D.actors[st.to].name }),
          h('td', {}, h('span', { class: 'chip', 'data-ch': st.channel, text: st.channel })),
          h('td', { class: 'info', text: st.label }));
        tr.addEventListener('click', () => { pause(); go(i, false); });
        tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') { pause(); go(i, false); } });
        tb.append(tr);
        return { g: tr };
      });
      geom = null;
      body.replaceChildren(h('table', { class: 'plist' },
        h('thead', {}, h('tr', {}, ['#', 'From', 'To', 'Channel', 'Message'].map((t) => h('th', { text: t })))), tb));
    }

    function draw() { if (view === 'ladder') drawLadder(); else drawList(); paint(); }

    function paint() {
      rows.forEach((r, i) => {
        r.g.classList.toggle('cur', i === cur);
        r.g.classList.toggle('future', presenting && i > cur);
      });
      const f = flow(), st = f.steps[cur];
      $('#scrub').max = f.steps.length - 1;
      $('#scrub').value = cur;
      $('#count').textContent = `${cur + 1} / ${f.steps.length}`;
      $('#b-prev').disabled = cur === 0;
      $('#b-next').disabled = cur === f.steps.length - 1;
      const pv = payloadView(st.payload);
      const kids = [
        h('div', { class: 'meta' },
          h('span', { text: `Step ${cur + 1} of ${f.steps.length}` }),
          h('span', { class: 'chip', 'data-ch': st.channel, text: st.channel }),
          h('span', { class: 'route', text: st.from === st.to ? D.actors[st.from].name : `${D.actors[st.from].name} → ${D.actors[st.to].name}` })),
        h('h4', { text: st.label }),
        h('p', { class: 'why', text: st.detail }),
      ];
      if (pv) {
        kids.push(h('div', { class: 'pay-head' }, h('span', { text: st.payloadTitle || 'On the wire' }), copyButton(() => pv.text)),
          h('pre', { class: 'code', html: pv.html }));
      }
      kids.push(h('p', { class: 'keys', html: '<kbd>←</kbd> <kbd>→</kbd> step &nbsp;·&nbsp; <kbd>space</kbd> play / pause' }));
      $('#insp').replaceChildren(...kids);
    }

    function fly(i) {
      cancelAnimationFrame(raf);
      const old = body.querySelector('.pkt');
      if (old) old.remove();
      if (reduced || !geom) return;
      const st = flow().steps[i];
      if (st.from === st.to) return;
      const y = geom.head + i * geom.rowH + 31, x1 = geom.xs[st.from], x2 = geom.xs[st.to];
      const dot = s('circle', { class: 'pkt', r: 6, cx: x1, cy: y });
      dot.style.setProperty('--c', getComputedStyle(rows[i].g).getPropertyValue('--c'));
      body.firstChild.append(dot);
      const t0 = performance.now(), dur = 620 / speed;
      const frame = (t) => {
        const k = Math.min(1, (t - t0) / dur), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        dot.setAttribute('cx', x1 + (x2 - x1) * e);
        if (k < 1) raf = requestAnimationFrame(frame); else dot.remove();
      };
      raf = requestAnimationFrame(frame);
    }

    function go(i, animate) {
      const nSteps = flow().steps.length;
      cur = Math.max(0, Math.min(nSteps - 1, i));
      paint();
      if (animate) fly(cur);
      const row = rows[cur] && rows[cur].g;
      if (row && playing && row.getBoundingClientRect) {
        const rb = row.getBoundingClientRect(), bb = body.getBoundingClientRect();
        if (rb.left < bb.left || rb.right > bb.right) body.scrollLeft += rb.left - bb.left - 20;
      }
    }
    function setPlayUI() {
      const atEnd = cur >= flow().steps.length - 1;
      $('#b-play span').textContent = playing ? 'Pause' : (atEnd && presenting === false && cur > 0 ? 'Replay' : 'Play');
      $('#b-play svg').innerHTML = playing ? '<path d="M3 2h4v12H3zM9 2h4v12H9z"/>' : '<path d="M4 2l10 6-10 6z"/>';
    }
    function pause() { playing = false; clearTimeout(timer); setPlayUI(); }
    function advance() {
      if (!playing) return;
      if (cur >= flow().steps.length - 1) { playing = false; presenting = false; paint(); setPlayUI(); return; }
      go(cur + 1, true);
      timer = setTimeout(advance, 1750 / speed);
    }
    function play() {
      playing = true; presenting = true;
      go(cur >= flow().steps.length - 1 ? 0 : cur, true);
      setPlayUI();
      timer = setTimeout(advance, 1750 / speed);
    }
    function load(fid) {
      pause(); id = fid; cur = 0; presenting = false;
      const f = flow();
      $('#flow-title').textContent = f.title;
      $('#flow-sum').textContent = f.summary;
      drawScenarios(); draw(); setPlayUI();
    }
    playFlow = (fid) => { load(fid); $('#flows').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }); };

    $('#b-play').addEventListener('click', () => (playing ? pause() : play()));
    $('#b-prev').addEventListener('click', () => { pause(); go(cur - 1, true); });
    $('#b-next').addEventListener('click', () => { pause(); go(cur + 1, true); });
    $('#scrub').addEventListener('input', (e) => { pause(); go(+e.target.value, false); });
    $('#speed').addEventListener('change', (e) => { speed = +e.target.value; });
    $('#player').addEventListener('keydown', (e) => {
      const tag = e.target.tagName;
      if (tag === 'INPUT' || tag === 'SELECT') return;
      if (e.key === 'ArrowRight') { e.preventDefault(); pause(); go(cur + 1, true); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); pause(); go(cur - 1, true); }
      else if (e.key === ' ' && tag !== 'BUTTON') { e.preventDefault(); playing ? pause() : play(); }
    });
    segmented($('#flow-view'), [['ladder', 'Ladder'], ['list', 'Packet list']], view, (v) => { view = v; draw(); });
    let resizeTimer = 0, lastW = 0;
    window.addEventListener('resize', () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => { if (view === 'ladder' && body.clientWidth !== lastW) { lastW = body.clientWidth; draw(); } }, 120);
    });
    load(id);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { if (view === 'ladder') draw(); });
  })();

  /* ---------------- wire anatomy ---------------- */
  D.anatomy && (function anatomy() {
    const A = D.anatomy;
    let msg = 0, sel = 'json', focus = null;
    const enc = new TextEncoder();
    const hex = (b) => b.toString(16).padStart(2, '0');

    function packet() {
      const m = A.messages[msg];
      const topic = `device/${A.deviceId}/${m.dir}`;
      const payload = JSON.stringify(m.payload);
      const t = enc.encode(topic), p = enc.encode(payload);
      const rem = 2 + t.length + p.length, len = [];
      let x = rem;
      do { let b = x % 128; x = Math.floor(x / 128); if (x > 0) b |= 128; len.push(b); } while (x > 0);
      return {
        topic, payload, total: 1 + len.length + rem,
        segs: [
          { cls: 'seg-fix', name: 'Fixed header', bytes: [0x30], note: '0x30 = PUBLISH, DUP 0, QoS 0, RETAIN 0' },
          { cls: 'seg-len', name: 'Remaining length', bytes: len, note: `${rem} bytes follow, encoded as a variable-length integer` },
          { cls: 'seg-tlen', name: 'Topic length', bytes: [t.length >> 8, t.length & 255], note: `${t.length} bytes, big-endian` },
          { cls: 'seg-topic', name: 'Topic', bytes: [...t], note: topic },
          { cls: 'seg-pay', name: 'Payload', bytes: [...p], note: `${p.length} bytes of compact UTF-8 JSON; QoS 0 carries no packet identifier` },
        ],
      };
    }

    function drawOnion(pk) {
      const m = A.messages[msg];
      const layers = A.layers;
      let inner = h('pre', { class: 'code', html: hlJSON(JSON.stringify(m.payload, null, 2)) });
      for (let i = layers.length - 1; i >= 0; i--) {
        const L = layers[i];
        const meta = L.meta.replace('{topic}', pk.topic).replace('{bytes}', pk.total);
        const box = h('div', { class: 'layer' + (L.id === sel ? ' sel' : ''), 'data-ch': L.ch, tabindex: 0, role: 'button', 'aria-pressed': String(L.id === sel) },
          h('div', { class: 'lh' }, h('b', { text: L.title }), h('span', { text: meta })), inner);
        if (L.ch === 'JSON') box.style.setProperty('--c', 'var(--ink-2)');
        const pick = (e) => { e.stopPropagation(); sel = L.id; render(); };
        box.addEventListener('click', pick);
        box.addEventListener('keydown', (e) => { if (e.target === box && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); pick(e); } });
        inner = box;
      }
      $('#onion').replaceChildren(inner);
      const L = layers.find((l) => l.id === sel) || layers[layers.length - 1];
      $('#ana-explain').replaceChildren(h('h3', { text: L.title }), h('p', { html: L.text }));
    }

    function drawHex(pk) {
      const flat = [];
      pk.segs.forEach((sg, si) => sg.bytes.forEach((b) => flat.push([b, si])));
      const dump = h('div', { class: 'hexdump' + (focus != null ? ' focus' : '') });
      // 16 bytes per row need about 700px with the ASCII gutter; fall back to 8 in a narrower column.
      const per = ($('#hex').clientWidth || 600) >= 700 ? 16 : 8;
      for (let off = 0; off < flat.length; off += per) {
        const line = flat.slice(off, off + per);
        dump.append(h('span', { class: 'off', text: off.toString(16).padStart(4, '0') }));
        for (const [b, si] of line) dump.append(h('span', { class: `b ${pk.segs[si].cls}${focus === si ? ' hot' : ''}`, text: hex(b) }), ' ');
        dump.append(h('span', { class: 'asc', text: '   '.repeat(per - line.length) + line.map(([b]) => (b >= 32 && b < 127 ? String.fromCharCode(b) : '.')).join('') }), h('br'));
      }
      const legend = h('div', { class: 'legend' }, pk.segs.map((sg, si) => h('button', {
        type: 'button', class: sg.cls, 'aria-pressed': String(focus === si), onclick: () => { focus = focus === si ? null : si; render(); },
      }, h('i'), `${sg.name} · ${sg.bytes.length}`)));
      const note = focus != null ? pk.segs[focus].note : `${pk.total} bytes in one MQTT packet. Select a part to isolate its bytes.`;
      $('#hex').replaceChildren(h('h3', { text: 'MQTT PUBLISH, byte by byte' }), legend, dump, h('p', { class: 'sum', text: note }));
    }

    function render() { const pk = packet(); drawOnion(pk); drawHex(pk); }
    const pickMsg = $('#ana-msg');
    pickMsg.replaceChildren(...A.messages.map((m, i) => h('option', { value: i, text: m.label })));
    pickMsg.addEventListener('change', () => { msg = +pickMsg.value; focus = null; render(); });
    render();
  })();

  /* ---------------- status sync lab ---------------- */
  D.sync && (function sync() {
    const S = D.sync;
    $('#sync-lede').textContent = S.lede;
    // printed holds the lines the Printer keeps, shown those the Slicer has. They are apart from the two copies of the
    // state, because console is not merged.
    let printer = {}, mirror = null, printed = [], shown = [], dropNext = false, seq = 0, log = [];
    const flashP = new Set(), flashM = new Set();
    const init = () => { printer = {}; for (const f of S.fields) printer[f.key] = f.init; mirror = null; printed = []; shown = []; dropNext = false; log = []; seq = S.seqStart || 0; flashP.clear(); flashM.clear(); };
    const fmt = (v) => (typeof v === 'string' ? `"${v}"` : String(v));

    function send(kind, body, lost) { log.push({ kind, body, lost }); }
    function report(keys, full) {
      const body = Object.assign({ command: 'push_status' }, full ? S.fullMark : S.diffMark);
      for (const k of keys) body[k] = printer[k];
      body.sequence_id = String(++seq);
      if (full && printed.length) body.console = latest();
      const lost = !full && dropNext;
      send('down', { print: body }, lost);
      if (lost) { dropNext = false; return; }
      if (mirror == null) { if (!full) return; mirror = {}; }
      for (const k of keys) { mirror[k] = printer[k]; flashM.add(k); }
      if (body.console) { shown = body.console.slice(); shown.forEach((l) => flashM.add(l)); }
    }
    const latest = () => printed.slice(-S.console.latest);
    function printLine(line) {
      const l = { t: S.console.start + S.console.step * printed.length, ...line };
      printed.push(l); flashP.add(l);
      if (mirror == null) { send('note', S.text.unheardLine); return; }
      const lost = dropNext;
      send('down', { print: { command: 'push_status', ...S.diffMark, sequence_id: String(++seq), console: [l] } }, lost);
      dropNext = false;
      if (!lost) { shown.push(l); flashM.add(l); }
    }
    function pushall() {
      send('up', S.pushall);
      report(S.fields.map((f) => f.key), true);
    }
    function act(a) {
      if (a.print) { printLine(a.print(printer)); return; }
      const changed = [];
      const next = typeof a.set === 'function' ? a.set(printer) : a.set;
      for (const [k, v] of Object.entries(next)) if (printer[k] !== v) { printer[k] = v; changed.push(k); flashP.add(k); }
      if (!changed.length) return;
      if (mirror == null) { send('note', S.text.unheard); return; }
      report(changed, false);
    }
    function stateBox(obj, flashes, cmp) {
      if (obj == null) return h('div', { class: 'state' }, h('div', {}, h('span', { text: 'not connected' }), h('span', { text: '—' })));
      return h('div', { class: 'state' }, S.fields.map((f) => {
        const stale = cmp && cmp[f.key] !== obj[f.key];
        const row = h('div', { class: (flashes.has(f.key) ? 'flash ' : '') + (stale ? 'stale' : '') },
          h('span', { text: f.key }), h('span', { text: fmt(obj[f.key]) }));
        return row;
      }));
    }
    const consoleBox = (lines, flashes) => h('div', { class: 'state con' },
      h('div', {}, h('span', { text: 'console' }), lines.length ? null : h('span', { text: S.text.noLines })),
      h('ol', { tabindex: 0, 'aria-label': 'console' }, lines.map((l) => h('li', { class: flashes.has(l) ? 'flash' : '' },
        h('time', { text: new Date(l.t).toISOString().slice(11, 19) }),
        h('span', {}, l.lvl ? h('b', { text: l.lvl }) : null, l.txt)))));
    function render() {
      const missed = mirror ? latest().filter((l) => !shown.includes(l)) : [];
      const stale = mirror ? S.fields.filter((f) => mirror[f.key] !== printer[f.key]).map((f) => f.key) : [];
      const logBox = h('div', { class: 'wirelog' }, log.length ? log.map((m) => {
        if (m.kind === 'note') return h('div', { class: 'wmsg', style: '--c: var(--ink-3)', text: m.body });
        const pv = JSON.stringify(m.body);
        return h('div', { class: 'wmsg ' + (m.kind === 'up' ? 'up' : '') + (m.lost ? ' lost' : '') },
          h('small', { text: (m.kind === 'up' ? 'Slicer → Printer · request' : 'Printer → Slicer · report') + (m.lost ? ' · LOST' : '') }), pv);
      }) : h('div', { class: 'wmsg', style: '--c: var(--ink-3)', text: 'Nothing sent yet. Press “Connect and pushall”.' }));
      const status = mirror == null
        ? h('div', { class: 'lab-status', text: S.text.idle })
        : stale.length
          ? h('div', { class: 'lab-status bad', text: S.text.stale.replace('{keys}', stale.join(', ')) })
          : missed.length
            ? h('div', { class: 'lab-status', text: S.text.missed })
            : h('div', { class: 'lab-status ok', text: S.text.ok });
      $('#lab').replaceChildren(
        h('div', { class: 'card lab-col' },
          h('h3', {}, 'Printer', h('small', { text: 'source of truth' })),
          stateBox(printer, flashP), consoleBox(printed, flashP),
          h('div', { class: 'lab-acts' }, S.actions.map((a) => h('button', { class: 'btn', type: 'button', text: a.label, onclick: () => { act(a); render(); } }))),
          h('p', { class: 'note', text: S.text.printerNote })),
        h('div', { class: 'card lab-col' },
          h('h3', {}, 'Wire', h('small', { text: S.text.wireSub })),
          h('div', { class: 'lab-acts' },
            h('button', { class: 'btn primary', type: 'button', text: mirror == null ? 'Connect and pushall' : 'Send pushall again', onclick: () => { pushall(); render(); } }),
            h('button', { class: 'btn', type: 'button', 'aria-pressed': String(dropNext), text: dropNext ? 'Next report will be lost' : 'Lose the next report', onclick: () => { dropNext = !dropNext; render(); } }),
            h('button', { class: 'btn', type: 'button', text: 'Reset', onclick: () => { init(); render(); } })),
          logBox),
        h('div', { class: 'card lab-col' },
          h('h3', {}, 'Slicer', h('small', { text: 'mirror' })),
          stateBox(mirror, flashM, printer), mirror && consoleBox(shown, flashM), status,
          h('p', { class: 'note', text: S.text.slicerNote })));
      for (const box of $('#lab').querySelectorAll('.wirelog, .con ol')) box.scrollTop = box.scrollHeight;
      flashP.clear(); flashM.clear();
    }
    init(); render();
  })();

  /* ---------------- state machine ---------------- */
  D.states && (function states() {
    const M = D.states, NW = 132, NH = 44;
    $('#sm-lede').textContent = M.lede;
    $('#sm-cap').textContent = M.caption;
    let cur = M.initial, lastEdge = null;
    const node = (nid) => M.nodes.find((n) => n.id === nid);
    function clip(cx, cy, tx, ty) {
      const dx = tx - cx, dy = ty - cy;
      if (!dx && !dy) return [cx, cy];
      const k = Math.min(dx ? (NW / 2 + 3) / Math.abs(dx) : Infinity, dy ? (NH / 2 + 3) / Math.abs(dy) : Infinity);
      return [cx + dx * k, cy + dy * k];
    }
    function draw() {
      const svg = s('svg', { viewBox: `0 0 ${M.width} ${M.height}`, role: 'img', 'aria-label': M.caption });
      M.edges.forEach((e, i) => {
        const a = node(e.from), b = node(e.to);
        const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
        const cx = mx - (dy / len) * (e.bend || 0), cy = my + (dx / len) * (e.bend || 0);
        const [sx, sy] = clip(a.x, a.y, cx, cy), [ex, ey] = clip(b.x, b.y, cx, cy);
        const deg = Math.atan2(ey - cy, ex - cx) * 180 / Math.PI;
        const t = e.at == null ? 0.5 : e.at, u = 1 - t;
        const lx = u * u * sx + 2 * t * u * cx + t * t * ex, ly = u * u * sy + 2 * t * u * cy + t * t * ey;
        // Label beside the line, not on it: on the bulge side of a curve, otherwise above.
        // Text grows away from the line, so it is anchored by the horizontal part of the normal.
        const tl = Math.hypot(ex - sx, ey - sy) || 1;
        let nx = -(ey - sy) / tl, ny = (ex - sx) / tl;
        const side = e.bend ? (Math.sign((cx - mx) * nx + (cy - my) * ny) || 1) : (ny > 0 ? -1 : 1);
        nx *= side; ny *= side;
        const anchor = nx > 0.2 ? 'start' : nx < -0.2 ? 'end' : 'middle';
        svg.append(s('g', { class: 'sm-edge' + (lastEdge === i ? ' live' : '') },
          s('path', { d: `M${sx} ${sy} Q${cx} ${cy} ${ex} ${ey}` }), arrowHead(ex, ey, deg, 8),
          s('text', { x: lx + nx * 7, y: ly + ny * 8 + 3.5, 'text-anchor': anchor, text: e.label })));
      });
      // A state can be selected directly as well as reached by a transition, so a state the flow gives no
      // transitions, such as SLICING, can still be read.
      for (const n of M.nodes) {
        const g = s('g', { class: 'sm-state' + (n.id === cur ? ' cur' : ''), tabindex: 0, role: 'button', 'aria-label': n.id, 'aria-pressed': String(n.id === cur), 'data-state': n.id },
          s('rect', { x: n.x - NW / 2, y: n.y - NH / 2, width: NW, height: NH, rx: 22 }),
          s('text', { x: n.x, y: n.y + 5, 'text-anchor': 'middle', text: n.id }));
        const pick = () => { cur = n.id; lastEdge = null; draw(); $(`#sm-svg [data-state="${n.id}"]`).focus(); };
        g.addEventListener('click', pick);
        g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
        svg.append(g);
      }
      $('#sm-svg').replaceChildren(svg);
      const out = M.edges.map((e, i) => [e, i]).filter(([e]) => e.from === cur);
      const kids = [h('h3', { text: cur }), h('p', { text: node(cur).note })];
      if (lastEdge != null) {
        const e = M.edges[lastEdge];
        kids.push(h('p', { class: 'note', text: 'How it got here: ' + e.how }));
        const pv = payloadView(e.payload);
        if (pv) kids.push(h('pre', { class: 'code', html: pv.html }));
      }
      kids.push(h('div', { class: 'sm-acts' }, out.map(([e, i]) => h('button', {
        class: 'btn', type: 'button', text: e.action, onclick: () => { cur = e.to; lastEdge = i; draw(); },
      }))));
      kids.push(h('div', {}, h('button', { class: 'btn', type: 'button', text: 'Reset', onclick: () => { cur = M.initial; lastEdge = null; draw(); } })));
      $('#sm-side').replaceChildren(...kids);
    }
    draw();
  })();

  /* Links into the spec open beside the explorer, which sits in the spec's folder. */
  function specLinks(root) {
    for (const a of root.querySelectorAll('a[href]')) { a.target = '_blank'; a.rel = 'noopener'; }
    return root;
  }
  const specLink = (href, text) => specLinks(h('a', { href, text }));
  const hex = (v, digits = 0) => '0x' + v.toString(16).toUpperCase().padStart(digits, '0');

  /* ---------------- bit decoders ----------------
     Each decoder in D.fields.bits lists the bit ranges the spec defines for one field. Bits outside every
     range are shown with the decoder's `rest` text, never given a meaning of their own. */
  const PART_HUES = ['--ch-http', '--ch-ssdp', '--ch-ws', '--ch-mqtt', '--ch-fix', '--ch-int'];
  function parseValue(text) {
    const s = String(text).trim().replace(/_/g, '');
    let v = null;
    if (/^-?0x[0-9a-f]+$/i.test(s)) v = (s[0] === '-' ? -1 : 1) * parseInt(s.replace('-', ''), 16);
    else if (/^-?\d+$/.test(s)) v = Number(s);
    return v != null && Number.isSafeInteger(v) ? v : null;
  }
  const field = (v, lo, hi) => Math.floor(v / 2 ** lo) % 2 ** (hi - lo + 1);
  const bitLength = (v) => (v > 0 ? Math.floor(Math.log2(v)) + 1 : 0);
  function ranges(bits) {
    const out = [];
    for (const b of bits) {
      const last = out[out.length - 1];
      if (last && last[1] === b - 1) last[1] = b; else out.push([b, b]);
    }
    return out.map(([a, b]) => (a === b ? `bit ${a}` : `bits ${a}–${b}`));
  }
  // What a packed slot names, by the slot identity rules of the filament chapter.
  function slotMeaning(v) {
    const ams = field(v, 8, 15), slot = field(v, 0, 7);
    // The low byte first: slot_id 0xFF is none on every tool, whatever the high byte.
    if (slot === 0xFF) return v === 0xFFFF ? 'None, or unknown: 65535, the same on every tool.'
      : `None, or unknown: slot_id 0xFF is none whatever the ams_id, though a Printer sends 65535.`;
    if (ams <= 239) {
      if (slot <= 63) return `Box slot (${ams}, ${slot}): unit ams_id ${ams}, slot_id ${slot}.`;
      return `ams_id ${ams} is a box, and slot_id ${slot} is beyond its slots (0 to 63): not defined by OPCP.`;
    }
    if (ams === 240) return 'ams_id 240, a sixteenth tool’s external slot, stays unused: not defined by OPCP.';
    const n = 255 - ams;
    if (slot === 0) return `Tool ${n}’s external slot (${ams}, 0), its spool holder.`;
    return `Tool ${n}’s external slot: a Printer sends slot_id 0, and a receiver ignores the slot_id ${slot} here.`;
  }
  // What an ams_id in a code's unit or number byte names (Error identifiers, Boxes and slots).
  function amsMeaning(a) {
    if (a <= 239) return `box ${a}, when the code concerns a box` + (a ? '' : '; 0x00 when it concerns none');
    if (a === 240) return 'ams_id 240 stays unused: not defined by OPCP';
    return `tool ${255 - a}’s spool holder`;
  }
  function decodeRows(def, v) {
    const kids = [];
    if (v == null) return [h('p', { class: 'note', text: 'Type a decimal number, or a hex number that starts with 0x.' })];
    if (def.specials && def.specials[String(v)]) kids.push(h('p', { class: 'dec-say', text: def.specials[String(v)] }));
    if (v === 0 && def.zero) return kids.concat(h('p', { class: 'dec-say', text: def.zero }));
    if (def.max != null && v > def.max) kids.push(h('p', { class: 'dec-say', text: def.overMax || `Above ${def.max}, the largest value the spec allows.` }));
    if (v < 0) return kids.concat(h('p', { class: 'dec-say', text: 'A negative value is not defined by OPCP for this field.' }));
    const width = Math.max(def.width, Math.ceil(bitLength(v) / 4) * 4);
    const owner = new Array(width).fill(-1);
    def.parts.forEach((p, i) => { for (let b = p.lo; b <= Math.min(p.hi, width - 1); b++) owner[b] = i; });
    const strip = h('div', { class: 'bitstrip', role: 'img', 'aria-label': `${v} in binary` });
    for (let b = width - 1; b >= 0; b--) {
      const on = field(v, b, b);
      const cell = h('span', { class: 'bit' + (owner[b] < 0 ? ' undef' + (def.restZero ? ' zero' : '') : '') + (on ? ' on' : ''), title: `bit ${b}`, text: String(on) });
      if (owner[b] >= 0) cell.style.setProperty('--c', `var(${PART_HUES[owner[b] % PART_HUES.length]})`);
      if (b % 4 === 0 && b) cell.classList.add('gap');
      strip.append(cell);
    }
    kids.push(h('p', { class: 'mono note', text: `${v} = ${hex(v)}` }));
    kids.push(h('div', { class: 'bitaxis' }, strip, h('div', { class: 'bitnums' }, h('span', { text: `bit ${width - 1}` }), h('span', { text: 'bit 0' }))));
    const tb = h('tbody');
    def.parts.forEach((p, i) => {
      const x = field(v, p.lo, p.hi);
      let say, means = null;
      if (p.only && field(v, p.only.lo, p.only.hi) !== p.only.value) say = p.only.text;
      else if (p.ams) say = amsMeaning(x);
      else if (p.values) say = p.values[String(x)] || p.other || 'not defined by OPCP';
      else if (p.min != null && (x < p.min || x > p.max)) say = `outside ${p.min} to ${p.max}, the range the spec gives`;
      else if (p.unit) say = `${x} ${p.unit}`;
      else if (p.tool) say = `tool ${x}` + (p.text ? ', ' + p.text : '');
      else if (p.lo === p.hi) { say = x ? 'set' : 'clear'; means = p.text ? 'set means: ' + p.text : null; }
      else say = p.text || '';
      if (p.validIf != null && !field(v, p.validIf, p.validIf)) say += ` (not valid now: bit ${p.validIf} is clear)`;
      const sw = h('i');
      sw.style.setProperty('--c', `var(${PART_HUES[i % PART_HUES.length]})`);
      tb.append(h('tr', {},
        h('td', { class: 'mono' }, sw, p.lo === p.hi ? `${p.lo}` : `${p.lo}–${p.hi}`),
        h('td', { class: 'mono', text: p.hex ? `${x} (${hex(x, 2)})` : String(x) }),
        h('td', {}, h('b', { text: p.name }), say ? ' · ' + say : '', means ? h('div', { class: 'note', text: means }) : null)));
    });
    const loose = [];
    for (let b = 0; b < width; b++) if (owner[b] < 0) loose.push(b);
    if (loose.length) {
      const setBits = loose.filter((b) => field(v, b, b));
      tb.append(h('tr', { class: setBits.length && def.restZero ? 'warn' : '' },
        h('td', { class: 'mono', text: ranges(loose).join(', ') }),
        h('td', { class: 'mono', text: setBits.length ? 'set: ' + ranges(setBits).join(', ') : '0' }),
        h('td', { text: def.rest })));
    }
    kids.push(h('table', { class: 'dec-tbl' }, h('thead', {}, h('tr', {}, ['Bits', 'Value', 'Meaning'].map((t) => h('th', { text: t })))), tb));
    if (def.kind === 'slot') kids.push(h('p', { class: 'dec-say', text: slotMeaning(v) + (v > 0xFFFF ? ' Bits 16 and up are not defined by OPCP.' : '') }));
    if (def.kind === 'ipv4') kids.push(h('p', { class: 'dec-say', text: 'Address ' + [0, 8, 16, 24].map((lo) => field(v, lo, lo + 7)).join('.') }));
    return kids;
  }
  const decoderInputs = {};
  function decoder(def) {
    const key = def.label;
    const first = def.examples.length ? def.examples[0].value : '';
    const input = h('input', { type: 'text', class: 'dec-in', spellcheck: 'false', autocomplete: 'off', value: decoderInputs[key] != null ? decoderInputs[key] : first,
      placeholder: 'decimal or 0x hex', 'aria-label': 'Value of ' + def.label + ' to decode' });
    const out = h('div', { class: 'dec-out', 'aria-live': 'polite' });
    const update = () => { decoderInputs[key] = input.value; out.replaceChildren(...decodeRows(def, input.value.trim() ? parseValue(input.value) : null)); };
    input.addEventListener('input', update);
    const exs = def.examples.map((ex) => h('button', { type: 'button', class: 'dec-ex', title: ex.from, text: ex.value,
      onclick: () => { input.value = ex.value; update(); input.focus(); } }));
    update();
    return h('div', { class: 'dec' },
      h('div', { class: 'dec-head' }, h('h4', { text: 'Decode ' + def.label }),
        h('span', { class: 'note' }, 'Bits as defined in ', specLink(def.anchor, def.section))),
      h('div', { class: 'dec-row' }, input,
        exs.length ? h('span', { class: 'note', text: 'Examples from the spec:' }) : h('span', { class: 'note', text: 'The spec gives no example value.' }), exs),
      out,
      def.note ? h('p', { class: 'note', text: def.note }) : null);
  }

  /* ---------------- error codes ----------------
     The layouts of Error identifiers, and a lookup in the OPCP catalogue as a client may make it: the bytes that name a
     box and a slot are set to 00 to find the entry, and the entry's {box} and {slot} are filled from those bytes. */
  const ERR = (() => {
    const E = D.errors || {}, cat = (D.catalogue && D.catalogue.data) || {};
    const list = (kind) => (cat[kind] && cat[kind].en) || [];
    const dev = new Map(list('device_error').map((e) => [e.ecode, e.intro]));
    const hms = new Map(list('device_hms').map((e) => [e.ecode, e.intro]));
    const h8 = (v) => v.toString(16).toUpperCase().padStart(8, '0');
    const amsName = (a) => (a <= 239 ? `box ${a}` : a >= 241 ? `tool ${255 - a}’s spool holder` : `ams_id ${a}`);
    const holes = (text) => new Set((String(text || '').match(/\{(\w+)\}/g) || []).map((x) => x.slice(1, -1)));
    const find = (arr, v) => (arr || []).find((x) => x.v === v);
    const inRange = (v) => Number.isSafeInteger(v) && v >= 0 && v <= 0x7FFFFFFF;
    function finish(e, text) {
      const names = holes(text);
      e.text = text;
      e.ams = names.has('box') ? e.box : null;
      e.slotId = names.has('slot') ? e.slot : null;
      e.shown = text == null ? null : (() => {
        const out = text.replace(/\{box\}/g, amsName(e.box)).replace(/\{slot\}/g, String(e.slot));
        return out.charAt(0).toUpperCase() + out.slice(1);
      })();
      return e;
    }
    // A device condition: module, unit (the ams_id), level and condition.
    function device(v) {
      const e = { kind: 'dev', v, ok: inRange(v), module: field(v, 24, 31), box: field(v, 16, 23), slot: 0, level: field(v, 12, 15),
        cond: field(v, 0, 11), special: (E.specials || {})[v] };
      e.key = h8(v - e.box * 0x10000);
      e.lv = find(E.levels, e.level);
      return finish(e, e.ok ? dev.get(e.key) : undefined);
    }
    // An HMS item: attr is module, number (the ams_id), part and slot (the slot_id); code is level and message.
    function item(attr, code) {
      const e = { kind: 'hms', attr, code, ok: inRange(attr) && inRange(code), module: field(attr, 24, 31), box: field(attr, 16, 23),
        part: field(attr, 8, 15), slot: field(attr, 0, 7), level: field(code, 16, 31), msg: field(code, 0, 15) };
      e.key = h8(attr - e.box * 0x10000 - e.slot) + h8(code);
      e.lv = find(E.hmsLevels, e.level);
      return finish(e, e.ok ? hms.get(e.key) : undefined);
    }
    const module = (m) => (E.modules || []).find((x) => x.id === m);

    // The lookup key, with the bytes that name a box or a slot shown as they were and as the key carries them.
    function keyView(e) {
      const digits = e.kind === 'dev' ? h8(e.v) : h8(e.attr) + h8(e.code);
      const blanks = e.kind === 'dev' ? [2] : [2, 6];
      const kids = [];
      for (let i = 0; i < digits.length; i += 2) {
        const pair = digits.slice(i, i + 2);
        if (blanks.includes(i) && pair !== '00') kids.push(h('span', { class: 'blank', text: pair }), h('span', { class: 'zero', text: '00' }));
        else kids.push(blanks.includes(i) ? h('span', { class: 'zero', text: pair }) : pair);
        if (e.kind === 'hms' && i === 6) kids.push(' ');
      }
      return h('div', { class: 'err-key' }, kids);
    }
    // Catalogue text, its placeholders marked, or filled with the names the bytes give.
    function textView(e, filled) {
      const parts = String(e.text).split(/(\{\w+\})/);
      const c = e.kind === 'dev' ? (e.level === 4 ? '--bad' : e.level === 8 ? '--warn' : '--ch-http') : (e.level <= 2 ? '--bad' : e.level === 3 ? '--warn' : '--ch-http');
      const kids = parts.map((t, i) => {
        if (!/^\{\w+\}$/.test(t)) return filled && i === 0 && t === '' ? '' : t;
        if (!filled) return h('span', { class: 'ph', text: t });
        let v = t === '{box}' ? amsName(e.box) : String(e.slot);
        if (i === 1 && parts[0] === '') v = v.charAt(0).toUpperCase() + v.slice(1);
        return h('span', { class: 'fill', text: v });
      });
      const el = h('div', { class: 'err-text' }, kids);
      el.style.setProperty('--c', `var(${c})`);
      return el;
    }
    const wire = (e) => (e.kind === 'dev' ? `"print_error":${e.v}` : `"hms":[{"attr":${e.attr},"code":${e.code}}]`);
    const bitsDef = (name, i) => D.fields && D.fields.bits && (D.fields.bits[name] || [])[i || 0];
    // The steps a client takes to read a code, as a numbered list. compact leaves out the bit strips.
    function read(e, compact) {
      const steps = [];
      const step = (title, ...body) => steps.push(h('li', {}, h('b', { text: title }), h('div', {}, body)));
      const mod = module(e.module);
      step('On the wire', h('pre', { class: 'code', text: e.kind === 'dev' && compact === 'reply' ? `"err_code":${e.v}` : wire(e) }));
      if (!e.ok) {
        step('Not a code OPCP defines', h('p', { text: 'An OPCP code is a JSON integer from 0 to 2147483647: the module byte is below 0x80, so bit 31 is clear.' }));
        return h('ol', { class: 'err-steps' }, steps);
      }
      const facts = e.kind === 'dev'
        ? [['Module', `${hex(e.module, 2)} · ${mod ? mod.name : 'not one of Bambu’s modules'}`], ['Unit', `${hex(e.box, 2)} · ams_id ${e.box}`],
          ['Level', `${hex(e.level)} · ${e.lv ? e.lv.name : 'not a level OPCP defines'}`], ['Condition', hex(e.cond, 3)]]
        : [['Module', `${hex(e.module, 2)} · ${mod ? mod.name : 'not one of Bambu’s modules'}`], ['Number', `${hex(e.box, 2)} · ams_id ${e.box}`],
          ['Part', hex(e.part, 2)], ['Slot', `${hex(e.slot, 2)} · slot_id ${e.slot}`],
          ['Level', `${e.level} · ${e.lv ? e.lv.name : 'not a level OPCP defines'}`], ['Message', hex(e.msg, 4)]];
      const kv = h('dl', { class: 'kv' }, facts.flatMap(([k, v]) => [h('dt', { text: k }), h('dd', { text: v })]));
      const strips = compact ? [] : (e.kind === 'dev' ? [bitsDef('print_error')] : [bitsDef('hms', 0), bitsDef('hms', 1)])
        .map((def, i) => def && h('div', { class: 'dec-out' }, decodeRows(def, e.kind === 'dev' ? e.v : i ? e.code : e.attr))).filter(Boolean);
      step('Split the bits', kv, ...strips);
      step('Set the box and slot bytes to 00: the lookup key', keyView(e),
        h('p', { class: 'note', text: e.kind === 'dev' ? 'One entry serves every box: the unit byte becomes 00.' : 'One entry serves every box and slot: the number and slot bytes become 00.' }));
      if (e.special) step('A code a client knows by itself', h('p', { text: e.special }));
      else if (e.text == null) step('Look it up in the OPCP catalogue', h('p', { text: 'Not in the OPCP catalogue. A client shows the Printer’s own text, if it sent one, and the code.' }));
      else {
        step('Look it up in the OPCP catalogue', textView(e, false));
        const names = [e.ams != null && `{box} is ${amsName(e.box)}, from the ${e.kind === 'dev' ? 'unit' : 'number'} byte`,
          e.slotId != null && `{slot} is ${e.slot}, from the slot byte`].filter(Boolean);
        step('Fill in the names: what the user reads', textView(e, true),
          h('p', { class: 'note', text: (names.length ? names.join('; ') + '. ' : 'The text names no box or slot, so those bytes carry nothing. ')
            + `Level ${e.kind === 'dev' ? hex(e.level) : e.level}, ${e.lv ? e.lv.name : 'unknown'}: the client chooses a dialog or a notification from it.` }));
      }
      return h('ol', { class: 'err-steps' }, steps);
    }
    return { device, item, read, amsName, module, h8, inRange };
  })();

  /* ---------------- field and command details ----------------
     What the field list and the command list show when a row is opened, and what an explanation shows. */
  function fieldDetail(it) {
    const bits = (D.fields && D.fields.bits) || {};
    const kv = h('dl', { class: 'kv' },
      h('dt', { text: 'Description' }), h('dd', { html: it.html || '—' }),
      h('dt', { text: 'Type' }), h('dd', { html: it.type || '—' }),
      h('dt', { text: 'Required' }), h('dd', { html: it.reqHtml || 'no Required column in its table' }),
      it.alias.length ? h('dt', { text: 'Also at' }) : null,
      it.alias.length ? h('dd', { class: 'mono', text: it.alias.join(', ') }) : null,
      h('dt', { text: 'Specified in' }), h('dd', {}, specLink(it.anchor, it.section)),
      ...it.also.flatMap((a) => [h('dt', { text: 'Also in' }), h('dd', {},
        specLink(a.anchor, a.section),
        h('div', { class: 'also', html: [a.type, a.reqHtml && 'Required ' + a.reqHtml, a.html].filter(Boolean).join(' · ') }))]));
    const kids = [kv];
    if (it.values) {
      kids.push(h('div', { class: 'vals' },
        h('h4', {}, 'Values, from ', specLink(it.values.anchor, it.values.section)),
        h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid mini' },
          h('thead', {}, h('tr', {}, it.values.head.map((c) => h('th', { html: c })))),
          h('tbody', {}, it.values.rows.map((r) => h('tr', {}, r.map((c) => h('td', { html: c })))))))));
    }
    for (const def of bits[it.name] || []) kids.push(decoder(def));
    return specLinks(h('div', { class: 'fld-detail' }, kids));
  }

  function commandDetail(c) {
    const req = payloadView(c.req), res = payloadView(c.res);
    return [h('dl', { class: 'kv' },
      h('dt', { text: 'Level' }), h('dd', { text: c.levelName || 'outside the levels' }),
      c.gate ? h('dt', { text: 'Enabled by' }) : null, c.gate ? h('dd', { html: c.gate }) : null,
      c.gateNote ? h('dt', { text: 'Not gated' }) : null, c.gateNote ? h('dd', { html: c.gateNote }) : null,
      c.notes ? h('dt', { text: 'Notes' }) : null, c.notes ? h('dd', { html: c.notes }) : null,
      h('dt', { text: 'Specified in' }), h('dd', {}, c.anchor ? specLink(c.anchor, c.section || 'Commands (05), ' + c.name) : h('span', { class: 'note', text: c.section || 'Commands (05), under ' + c.name }))),
    h('div', { class: 'ex-grid' },
      req ? h('div', {}, h('h4', { text: 'Request, ' + c.dir }), h('pre', { class: 'code', html: req.html })) : null,
      res ? h('div', {}, h('h4', { text: 'Reply' }), h('pre', { class: 'code', html: res.html })) : null)];
  }

  /* ---------------- field reference ---------------- */
  D.fields && (function fields() {
    const F = D.fields;
    const G = Object.fromEntries(F.groups.map((g) => [g.name, g]));
    $('#fld-lede').textContent = F.lede;
    $('#fld-legend').replaceChildren(specLinks(h('div', { class: 'note' },
      F.registry.intro.slice(0, 1).map((p) => h('span', { html: p + ' ' })),
      h('ul', {}, F.registry.required.map((r) => h('li', { html: r }))),
      F.registry.intro.slice(1).map((p) => h('p', { html: p })),
      h('p', {}, 'Fields of the other chapters keep the Required column of their own tables. ', specLink(F.registry.anchor, 'Field registry')))));
    const plain = (html) => html.replace(/<[^>]+>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
    const items = F.items.map((it) => ({ ...it,
      chapters: new Set(it.groups.map((g) => G[g].chapter)),
      text: [it.names.join(' '), it.alias.join(' '), plain(it.type), plain(it.html), it.also.map((a) => plain(a.html)).join(' ')].join(' ').toLowerCase() }));
    const REQ = { all: () => true, required: (it) => it.req === 'yes' || it.req === 'print' || it.req === 'cond', optional: (it) => !(it.req === 'yes' || it.req === 'print' || it.req === 'cond') };
    let q = '', chapter = 'all', group = 'all', req = 'all', open = null;

    function nameCell(it) {
      if (it.label) return h('td', { class: 'fname', html: it.label });
      return h('td', { class: 'fname' }, it.names.flatMap((n, i) => {
        const cut = n.lastIndexOf('.') + 1;
        return [i ? ', ' : null, h('span', { class: 'pfx', text: n.slice(0, cut) }), h('b', { text: n.slice(cut) })];
      }));
    }
    const detail = fieldDetail;
    function render() {
      const list = items.filter((it) => (chapter === 'all' || it.chapters.has(chapter)) && (group === 'all' || it.groups.includes(group))
        && REQ[req](it) && (!q || it.text.includes(q)));
      $('#fld-count').textContent = `${list.length} of ${items.length}`;
      const g = G[group];
      $('#fld-intro').replaceChildren(...(g ? [specLinks(h('div', { class: 'note' },
        g.intro.map((p) => h('p', { html: p })), h('p', {}, 'From ', specLink(g.anchor, g.section))))] : []));
      const tb = h('tbody');
      for (const it of list) {
        const tr = h('tr', { class: 'clk', tabindex: 0, 'aria-expanded': String(open === it.name), 'data-name': it.name },
          nameCell(it), h('td', { class: 'ftype', html: it.type || '—' }),
          h('td', { class: 'c' + (it.req === 'yes' || it.req === 'print' ? ' must' : ''), html: it.reqHtml || '—' }),
          h('td', {}, h('span', { class: 'tag', text: it.group }), (F.bits[it.name] ? h('span', { class: 'tag bits', text: 'bits' }) : null)));
        const toggle = () => {
          open = open === it.name ? null : it.name;
          render();
          const back = [...$('#fld-table').querySelectorAll('tr.clk')].find((r) => r.dataset.name === it.name);
          if (back) back.focus();
        };
        tr.addEventListener('click', (e) => { if (!e.target.closest('a')) toggle(); });
        tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
        for (const a of tr.querySelectorAll('a')) a.tabIndex = -1;
        tb.append(specLinks(tr));
        if (open === it.name) tb.append(h('tr', { class: 'exp' }, h('td', { colspan: 4 }, detail(it))));
      }
      if (!list.length) tb.append(h('tr', {}, h('td', { colspan: 4, class: 'note', text: 'No field matches.' })));
      $('#fld-table').replaceChildren(
        h('thead', {}, h('tr', {}, ['Field', 'Type', 'Required', 'Group'].map((t) => h('th', { text: t })))), tb);
    }
    const drawGroups = () => segmented($('#fld-group'), [['all', 'All groups'],
      ...F.groups.filter((gr) => chapter === 'all' || gr.chapter === chapter).map((gr) => [gr.name, gr.name])], group, (v) => { group = v; render(); });
    segmented($('#fld-chapter'), [['all', 'All chapters'], ...F.chapters.map((c) => [c.num, `${c.num} ${c.title.split(' ')[0]}`])], chapter, (v) => {
      chapter = v;
      if (group !== 'all' && G[group].chapter !== v && v !== 'all') group = 'all';
      drawGroups(); render();
    });
    segmented($('#fld-req'), [['all', 'Any'], ['required', 'Required'], ['optional', 'Not required']], req, (v) => { req = v; render(); });
    for (const b of $('#fld-chapter').children) { const c = F.chapters.find((x) => x.num === b.dataset.v); if (c) b.title = c.title; }
    drawGroups();
    $('#fld-q').addEventListener('input', (e) => { q = e.target.value.trim().toLowerCase(); render(); });
    render();
  })();

  /* ---------------- capability manifest ----------------
     When the Slicer asks for the manifest, the example reply opened part by part, and a lab that shows which
     controls the Slicer offers for given manifest entries. The lab follows the status chapter's Command gating
     table and print.set_fan's fan rules; gates that status alone decides are left out. */
  D.manifest && (function manifest() {
    const M = D.manifest;
    $('#mf-lede').textContent = M.lede;
    const chip = (text, c) => {
      const el = h('span', { class: 'chip', text });
      if (c) el.style.setProperty('--c', `var(${c})`);
      return el;
    };
    const payloadBlock = (p, head) => {
      const v = payloadView(p);
      return v && h('div', { class: 'mf-pay' }, h('div', { class: 'pay-head' }, h('span', { text: head }), copyButton(() => v.text)),
        h('pre', { class: 'code', html: v.html }));
    };
    const onKey = (el, fn) => el.addEventListener('keydown', (e) => {
      if (e.target === el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); fn(); }
    });

    /* When the Slicer asks for it: one connection as a ladder, one row per step. */
    const GATE_C = { closed: '--ink-3', open: '--ok' };
    const steps = M.life.steps;
    let cur = 0;
    const W = 620, rowH = 40, top = 52, H = top + steps.length * rowH + 8, xs = 130, xp = W - 130;
    const ladder = s('svg', { class: 'ladder', width: W, height: H, viewBox: `0 0 ${W} ${H}`, style: 'max-width:100%;height:auto',
      role: 'group', 'aria-label': 'Manifest requests over one connection' });
    for (const [x, name] of [[xs, 'Slicer'], [xp, 'Printer']]) {
      ladder.append(s('g', { class: 'actor' }, s('rect', { x: x - 52, y: 12, width: 104, height: 28, rx: 5 }),
        s('text', { x, y: 31, 'text-anchor': 'middle', text: name })), s('line', { class: 'life', x1: x, y1: 40, x2: x, y2: H }));
    }
    const lifeRows = steps.map((st, i) => {
      const y0 = top + i * rowH, mid = y0 + rowH / 2;
      const g = s('g', { class: 'row', 'data-ch': st.dir === 'note' ? 'internal' : 'MQTT', tabindex: 0, role: 'button',
        'aria-label': `Step ${i + 1}: ${st.label}` });
      g.append(s('rect', { class: 'band', x: 0, y: y0, width: W, height: rowH, rx: 4 }),
        s('text', { class: 'num', x: 12, y: mid + 4, text: String(i + 1) }));
      if (st.dir === 'note') {
        g.append(s('rect', { class: 'selfbox', x: xs - 40, y: y0 + 8, width: xp - xs + 80, height: rowH - 16, rx: 4 }),
          s('text', { class: 'lbl', x: (xs + xp) / 2, y: mid + 4, 'text-anchor': 'middle', text: st.label }));
      } else {
        const [x1, x2] = st.dir === 's2p' ? [xs, xp] : [xp, xs], dir = Math.sign(x2 - x1), y = mid + 7;
        g.append(s('text', { class: 'lbl', x: (xs + xp) / 2, y: y - 7, 'text-anchor': 'middle', text: st.label }),
          s('line', { class: 'wire', x1, y1: y, x2: x2 - dir * 8, y2: y }),
          s('polygon', { class: 'head', points: `${x2},${y} ${x2 - dir * 9},${y - 4.5} ${x2 - dir * 9},${y + 4.5}` }));
      }
      g.addEventListener('click', () => setStep(i));
      onKey(g, () => setStep(i));
      g.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); setStep(i + (e.key === 'ArrowDown' ? 1 : -1), true); }
      });
      ladder.append(g);
      return g;
    });
    function setStep(i, focus) {
      cur = Math.max(0, Math.min(steps.length - 1, i));
      lifeRows.forEach((g, j) => { g.classList.toggle('cur', j === cur); g.setAttribute('aria-pressed', String(j === cur)); });
      if (focus) lifeRows[cur].focus();
      const st = steps[cur];
      $('#mf-life-side').replaceChildren(specLinks(h('div', { class: 'mf-side-in' },
        h('div', { class: 'meta' }, h('span', { text: `Step ${cur + 1} of ${steps.length}` }), chip(M.gateText[st.gates], GATE_C[st.gates])),
        h('h3', { text: st.title }), h('p', { html: st.html }), payloadBlock(st.payload, 'Message'))));
    }
    $('#mf-life-svg').replaceChildren(ladder);
    $('#mf-life-cap').textContent = M.life.caption;
    setStep(0);

    /* What is in it: the example reply, each part a selectable block. */
    const IND = '  ';
    const flat = (x) => x === null || typeof x !== 'object';
    const depth = (x) => (flat(x) ? 0 : 1 + Math.max(0, ...Object.values(x).map(depth)));
    const inline = (x) => (flat(x) ? JSON.stringify(x)
      : Array.isArray(x) ? '[' + x.map(inline).join(', ') + ']'
        : '{ ' + Object.entries(x).map(([k, v]) => JSON.stringify(k) + ': ' + inline(v)).join(', ') + ' }');
    // Short values stay on one line; a long list of plain values wraps at about 66 columns.
    function fmt(v, ind) {
      if (flat(v)) return JSON.stringify(v);
      const one = inline(v);
      if (depth(v) <= 2 && ind.length + one.length <= 64) return one;
      if (Array.isArray(v) && v.every(flat)) {
        const lines = [''];
        for (const x of v.map((y) => JSON.stringify(y) + ',')) {
          const last = lines[lines.length - 1];
          if (last && ind.length + IND.length + last.length + x.length + 1 > 66) lines.push(x);
          else lines[lines.length - 1] = last ? last + ' ' + x : x;
        }
        lines[lines.length - 1] = lines[lines.length - 1].slice(0, -1);
        return '[\n' + lines.map((l) => ind + IND + l).join('\n') + '\n' + ind + ']';
      }
      if (Array.isArray(v)) return '[\n' + v.map((x) => ind + IND + fmt(x, ind + IND)).join(',\n') + '\n' + ind + ']';
      return '{\n' + Object.entries(v).map(([k, x]) => ind + IND + JSON.stringify(k) + ': ' + fmt(x, ind + IND)).join(',\n') + '\n' + ind + '}';
    }
    const partOf = new Map();
    for (const p of M.parts) for (const k of p.keys) partOf.set(k, p);
    const all = [...M.parts, ...M.extras];
    let sel = 'flags';
    const pickers = [];
    function groups(obj, prefix, ind) {
      if (obj === null || typeof obj !== 'object' || Array.isArray(obj)) return [];
      const keys = Object.keys(obj), out = [];
      keys.forEach((k, i) => {
        const comma = i < keys.length - 1 ? ',' : '';
        const part = partOf.get(prefix + k);
        const value = obj[k];
        if (!part) {
          if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
            out.push({ open: `${ind}${JSON.stringify(k)}: {`, inner: groups(value, prefix + k + '.', ind + IND), close: ind + '}' + comma });
          } else {
            out.push({ plain: `${ind}${JSON.stringify(k)}: ${fmt(value, ind)}${comma}` });
          }
          return;
        }
        const text = `${ind}${JSON.stringify(k)}: ${fmt(value, ind)}${comma}`;
        const last = out[out.length - 1];
        if (last && last.part === part) last.text += '\n' + text;
        else out.push({ part, text });
      });
      return out;
    }
    const line = (text) => h('div', { class: 'mf-line', html: hlJSON(text) });
    function render(list, box) {
      for (const g of list) {
        if (g.inner) { box.append(line(g.open)); render(g.inner, box); box.append(line(g.close)); continue; }
        if (g.plain !== undefined) { box.append(line(g.plain)); continue; }
        const el = h('div', { class: 'mf-part', 'data-part': g.part.id, tabindex: 0, role: 'button', 'aria-label': g.part.title, html: hlJSON(g.text) });
        el.addEventListener('click', () => pick(g.part.id));
        onKey(el, () => pick(g.part.id));
        pickers.push(el);
        box.append(el);
      }
    }
    const json = h('div', { class: 'mf-json' }, line('{'), line(IND + '"info": {'));
    render(groups(M.example.info, '', IND + IND), json);
    json.append(line(IND + '}'), line('}'));
    const extras = h('div', { class: 'mf-extras' }, h('span', { text: 'Not in this example:' }), M.extras.map((x) => {
      const b = h('button', { type: 'button', 'data-part': x.id, text: x.path, onclick: () => pick(x.id) });
      pickers.push(b);
      return b;
    }));
    $('#mf-code').replaceChildren(json, ...(M.extras.length ? [extras] : []));
    function pick(id) {
      sel = id;
      for (const el of pickers) el.setAttribute('aria-pressed', String(el.dataset.part === sel));
      const p = all.find((x) => x.id === sel);
      $('#mf-part').replaceChildren(specLinks(h('div', { class: 'mf-side-in' },
        h('div', { class: 'meta' }, chip(p.need, p.need === 'Required' ? '--accent' : null), (p.keys || [p.path]).map((k) => h('code', { text: k }))),
        h('h3', { text: p.title }),
        h('p', { class: 'mf-reads' }, h('b', { text: 'Read by: ' }), p.reads),
        h('p', { html: p.html }),
        p.snippet ? payloadBlock(p.snippet, 'In a manifest') : null,
        h('p', { class: 'note' }, 'Specification: ', h('a', { href: p.link[0], text: p.link[1] })))));
    }
    pick(sel);

    /* What the Slicer offers: switches for manifest entries and status, and the controls they open. */
    $('#mf-lab-lede').textContent = M.lab.lede;
    // Text in the lab marks identifiers with backticks.
    const codeIds = (text) => esc(text).replace(/`([^`]+)`/g, '<code>$1</code>');
    const L = {
      manifest: true, f_slots: true, f_fms: true, f_map: true, f_dry: true, f_purge: true, f_tl: true,
      f_bed: '2', f_pa: '1', f_noz: '0',
      ctt: true, aux: true, chamber: true,
      dryer: true, part_fan: 'true', stg66: false, tl: true,
    };
    const KNOBS = [
      ['The manifest', [
        ['manifest', 'A usable reply has arrived', null],
        ['f_slots', '`support_filament_slots`', 'flags'],
        ['f_fms', '`support_fms`', 'flags'],
        ['f_map', '`support_filament_mapping`', 'flags'],
        ['f_dry', '`support_remote_dry`', 'flags'],
        ['f_purge', '`support_air_purification`', 'flags'],
        ['f_tl', '`support_timelapse`', 'flags, or status'],
        ['f_bed', '`support_bed_leveling`', [['0', '0'], ['1', '1'], ['2', '2']]],
        ['f_pa', '`support_pa_calibration`', [['0', '0'], ['1', '1'], ['2', '2']]],
        ['f_noz', '`support_nozzle_offset_calibration`', [['0', '0'], ['1', '1'], ['2', '2']]],
        ['ctt', '`support_chamber_temp_edit`', 'flags, or status'],
        ['aux', '`support_aux_fan`', 'flags'],
        ['chamber', '`support_chamber_fan`', 'flags'],
        ['dryer', '`material_units[0].dryer`', 'topology'],
        ['part_fan', '`topology.tools[0].part_fan`', [['true', 'true'], ['false', 'false'], ['absent', 'absent']]],
      ]],
      ['Status right now', [
        ['stg66', '`stg_cur` is `66`: purifying the air', null],
        ['tl', '`ipcam.timelapse` is `"enable"`: the standing setting', null],
      ]],
    ];
    $('#mf-knobs').replaceChildren(...KNOBS.map(([title, list]) => h('div', { class: 'grp' }, h('h4', { text: title }), list.map(([key, label, kind]) => {
      if (Array.isArray(kind)) {
        const seg = h('div', { class: 'seg', role: 'group', 'aria-label': label });
        segmented(seg, kind, L[key], (v) => { L[key] = v; update(); });
        return h('div', { class: 'mf-segrow' }, h('span', { html: codeIds(label) }), seg);
      }
      const box = h('input', { type: 'checkbox', checked: L[key], onchange: (e) => { L[key] = e.target.checked; update(); } });
      return h('label', { class: 'mf-knob' }, box, h('span', { html: codeIds(label) }), kind ? h('span', { class: 'note', text: kind }) : null);
    }))));

    const STATE = { on: ['Offered', '--ok'], off: ['Not offered', '--ink-3'] };
    const NO = 'No usable manifest yet: the Slicer sends no gated command.';
    function rows() {
      const m = L.manifest, out = [];
      const add = (name, cmd, state, why) => out.push({ name, cmd, state, why });
      const slotGate = (open, whyOpen, whyShut) => (open ? ['on', whyOpen] : ['off', m ? whyShut : NO]);
      add('Edit a slot’s filament', 'print.ams_filament_setting', ...(!m ? ['off', NO] : L.f_slots
        ? ['on', '`support_filament_slots` is true.'] : ['off', '`support_filament_slots` is not true.']));
      add('Load and unload filament', 'print.ams_change_filament', ...slotGate(m && L.f_fms,
        '`support_fms` is true.', '`support_fms` is not true.'));
      add('Map filaments to slots for a print', 'filament_mapping on print.gcode_file', ...slotGate(m && L.f_map,
        '`support_filament_mapping` is true.', '`support_filament_mapping` is not true.'));
      add('Dry the box', 'print.ams_filament_drying', ...slotGate(m && L.f_dry && L.dryer,
        '`support_remote_dry` is true and the unit’s `dryer` is true; `support_fms` plays no part.', !L.f_dry ? '`support_remote_dry` is not true.' : 'The unit’s `dryer` is not true.'));
      add('Emergency stop', 'print.emergency_stop', 'on', 'Every Printer implements it: no flag gates it.');
      add('Chamber temperature', 'print.set_ctt', L.ctt ? 'on' : 'off',
        L.ctt ? '`support_chamber_temp_edit` is true or a `{min, max}` range.' : '`support_chamber_temp_edit` is not true in the manifest or status.');
      const FAN = { 1: 'Part-cooling fan', 2: 'Auxiliary fan', 3: 'Chamber fan' };
      for (const f of [1, 2, 3]) {
        const name = `${FAN[f]} (fan ${f})`, cmd = `print.set_fan fan_index ${f}`;
        if (f === 1) {
          const pf = m ? L.part_fan : 'absent';
          add(name, cmd, pf === 'false' ? 'off' : 'on', pf === 'false' ? 'The tool’s `part_fan` is false.' : pf === 'true' ? 'The tool’s `part_fan` is true.' : !m ? 'No manifest yet, so `part_fan` is not known and the fan is offered.' : '`part_fan` is not known, so it is offered.');
        } else {
          const flag = f === 2 ? 'support_aux_fan' : 'support_chamber_fan', on = m && L[f === 2 ? 'aux' : 'chamber'];
          add(name, cmd, on ? 'on' : 'off', !m ? 'No manifest yet, so nothing names this fan.' : `The manifest’s \`${flag}\` is ${on ? 'true' : 'not true'}.`);
        }
      }
      add('Skip the air purification', 'print.close_air_filt', m && L.f_purge && L.stg66 ? 'on' : 'off',
        !m ? NO : !L.f_purge ? '`support_air_purification` is 0 or absent.' : L.stg66 ? '`support_air_purification` is 1 or more, and `stg_cur` is `66`.' : 'Only while `stg_cur` is `66`.');
      add('Timelapse of this print', 'timelapse on print.project_file', L.f_tl ? 'on' : 'off',
        L.f_tl ? '`support_timelapse` is true: on or off for this print, whatever `ipcam.timelapse` says.' : '`support_timelapse` is not true in the manifest or status.');
      const level = (name, field, flag, v, needsManifest) => {
        if (needsManifest && !m) return add(name, field + ' on print.project_file', 'off', NO);
        if (v === '0') return add(name, field + ' on print.project_file', 'off', `\`${flag}\` is 0 or absent.`);
        add(name, field + ' on print.project_file', 'on', v === '1' ? `\`${flag}\` is 1: on or off.` : `\`${flag}\` is 2: on, off or Auto.`);
      };
      level('Bed leveling before this print', 'auto_bed_leveling', 'support_bed_leveling', L.f_bed, false);
      level('Flow dynamics calibration before this print', 'extrude_cali_flag', 'support_pa_calibration', L.f_pa, true);
      level('Nozzle offset calibration before this print', 'nozzle_offset_cali', 'support_nozzle_offset_calibration', L.f_noz, false);
      add('Check timelapse room before a print', 'camera.ipcam_get_media_info', L.f_tl ? 'on' : 'off',
        !L.f_tl ? '`support_timelapse` is not true in the manifest or status.' : L.tl ? '`support_timelapse` is true; checked before a print that records, which is every print that does not say otherwise while `ipcam.timelapse` is `"enable"`.' : '`support_timelapse` is true; checked before a print whose `timelapse` is true.');
      return out;
    }
    function update() {
      const list = rows();
      const count = (st) => list.filter((r) => r.state === st).length;
      $('#mf-out-head').replaceChildren(
        chip(L.manifest ? 'Manifest: usable reply' : 'Manifest: none yet', L.manifest ? '--ok' : '--ink-3'),
        h('span', { class: 'note', text: `${count('on')} offered, ${count('off')} not offered` }));
      $('#mf-out').replaceChildren(
        h('thead', {}, h('tr', {}, ['Control and its command', 'The Slicer', 'Why'].map((t) => h('th', { text: t })))),
        h('tbody', {}, list.map((r) => h('tr', { class: 'mf-' + r.state },
          h('td', { class: 'mf-ctl' }, h('div', { text: r.name }), h('code', { text: r.cmd })),
          h('td', {}, chip(STATE[r.state][0], STATE[r.state][1])), h('td', { html: codeIds(r.why) })))));
    }
    update();

    /* Manifest or status, and the rules. */
    $('#mf-vs').replaceChildren(
      h('thead', {}, h('tr', {}, M.vs.cols.map((t) => h('th', { text: t })))),
      h('tbody', {}, M.vs.rows.map((r) => h('tr', {}, r.map((c) => h('td', { html: c }))))));
    $('#mf-rules').replaceChildren(...M.rules.map((r) => specLinks(h('li', { html: r }))));
  })();

  /* ---------------- printer drawing ----------------
     Draws a printer from its manifest's topology and its status: units on top, tools in the middle, each tool's
     external slot below it, an arrow for every way filament can reach a tool, and spare nozzles when there are any.
     Every part is selectable, and side() explains the selected part. Any section can use it:

       const kit = topoKit(D.topology, () => sel, (key) => { sel = key; repaint(); });
       const m = kit.build({ topology: { value: capabilitiesTopology }, status: { print: pushStatusPrint } });
       svgBox.replaceChildren(kit.draw(m));      // parts carry data-key, for marks such as .chg
       sideBox.replaceChildren(...kit.side(m));  // the selected part: fields, decoded values, its JSON
       legendBox.replaceChildren(...kit.legend());

     Part keys: tool:n, ext:n (tool n's spool holder), unit:ams_id, lane:ams_id:slot_id, noz:id (a spare nozzle). */
  function topoKit(T, getSel, onPick) {
    const toolNum = (id) => Number(String(id).slice(1));
    const rgba = (c) => {
      if (!/^[0-9a-f]{8}$/i.test(c || '')) return null;
      const [r, g, b, a] = [0, 2, 4, 6].map((i) => parseInt(c.slice(i, i + 2), 16));
      return a ? `rgba(${r}, ${g}, ${b}, ${(a / 255).toFixed(2)})` : null;
    };
    // The forms of the filament chapter's "Empty, unknown and unconfigured slots".
    function trayState(tray, unit) {
      if (unit && unit.present === false) return { cls: 'absent', text: 'Not in status: the unit is not listed in ams.ams[]' };
      if (tray === undefined) return { cls: 'nostat', text: 'No status in this example' };
      if (!tray) return { cls: 'unconf', text: 'Not configured: no tray entry; not selectable or mappable' };
      if ('id' in tray && Object.keys(tray).every((k) => k === 'id' || k === 'rfid_state')) return { cls: 'unknown', text: 'State not known: a tray object with only id, and perhaps rfid_state' };
      if (tray.tray_type && tray.tray_info_idx && tray.tray_color) return { cls: 'rec', text: 'Configured, filament recorded: known material, usable for sync and mapping' };
      if (tray.tray_type === '' && tray.tray_info_idx === '' && tray.tray_color === '00000000' && /^0+$/.test(tray.tag_uid || '')) return { cls: 'empty', text: 'Configured, nothing loaded: empty' };
      return { cls: 'other', text: 'None of the forms in Empty, unknown and unconfigured slots' };
    }
    // dry_status, from the filament chapter's Units table; DRY is the word the drawing shows while a unit is busy.
    const DRY_TEXT = { 0: 'off', 1: 'checking', 2: 'drying', 3: 'cooling down after drying', 4: 'stopping', 5: 'failed', 6: 'the heater runs out of control' };
    const DRY = { 1: 'checking', 2: 'drying', 3: 'cooling', 4: 'stopping', 5: 'dry failed', 6: 'heater fault' };
    const slotKey = (v) => {
      const ams = field(v, 8, 15), slot = field(v, 0, 7);
      if (slot === 0xFF) return null;
      if (ams <= 239 && slot <= 63) return `lane:${ams}:${slot}`;
      if (ams >= 241) return `ext:${255 - ams}`;
      return null;
    };
    const slotText = (v) => {
      const ams = field(v, 8, 15), slot = field(v, 0, 7);
      return slotKey(v) ? `(${ams}, ${slot})` : 'none';
    };

    function build(st) {
      const M = st.topology ? st.topology.value : null;
      const topo = M || (st.stated && st.stated.topology) || {};
      const P = st.status ? st.status.print : null;
      const dev = (P && P.device) || {};
      const ext = dev.extruder || null;
      const infos = new Map((ext ? ext.info : []).map((e) => [e.id, e]));
      const nozzles = new Map(((dev.nozzle && dev.nozzle.info) || []).map((e) => [e.id, e]));
      const vir = (P && P.vir_slot) || null;
      const ids = topo.tools ? topo.tools.map((t) => toolNum(t.id))
        : ext ? ext.info.map((e) => e.id)
          : vir ? vir.map((v) => 255 - Number(v.id)).sort((a, b) => a - b) : [];
      const toolsFrom = topo.tools ? (M ? 'the topology’s tools[]' : 'the example’s text')
        : ext ? 'device.extruder' : vir ? 'vir_slot, one entry per tool' : 'nothing';
      const current = ext ? field(ext.state, 4, 7) : null;
      // The tool a load or an unload runs on: bits 15-18 of state, while bit 19 is set.
      const changing = ext && field(ext.state, 19, 19) ? field(ext.state, 15, 18) : null;
      const tools = ids.map((n, i) => {
        const info = infos.get(n) || null;
        const mounted = info ? !!field(info.info, 3, 3) : null;
        return { n, id: 'T' + n, entry: topo.tools ? topo.tools[i] : null, info, mounted,
          // hnow names a nozzle only while info bit 3 says one is mounted.
          nozzle: mounted ? nozzles.get(info.hnow) || null : null, current: ext ? n === current : null,
          change: changing === n ? (slotKey(info ? info.star : 0) ? 'load' : 'unload') : null,
          inStatus: ext ? !!info : null };
      });
      const named = new Set(tools.filter((t) => t.nozzle).map((t) => t.nozzle.id));
      const spares = [...nozzles.values()].filter((e) => !named.has(e.id)).sort((a, b) => a.id - b.id);
      const listed = (P && P.ams && P.ams.ams) || null;
      const unitIds = (topo.material_units || []).map((u) => u.ams_id);
      for (const u of listed || []) if (!unitIds.includes(Number(u.id))) unitIds.push(Number(u.id));
      const units = unitIds.map((a) => {
        const m = (topo.material_units || []).find((u) => u.ams_id === a) || null;
        const s = listed ? listed.find((u) => Number(u.id) === a) || null : null;
        return { ams: a, m, s, index: listed ? listed.indexOf(s) : -1, present: listed ? !!s : null,
          lanes: m ? m.lane_count : s.tray.reduce((n, t) => Math.max(n, Number(t.id) + 1), 0),
          reach: (lane) => (m ? (m.lane_feeds ? [m.lane_feeds[lane]] : m.feeds) : null),
          tray: (lane) => (listed ? (s ? s.tray.find((t) => Number(t.id) === lane) || null : null) : undefined) };
      });
      // With a vir_slot, the holders it lists; with no status at all, one holder per tool, contents unknown.
      const exts = tools.filter((t) => t.n <= 14).map((t) => ({ n: t.n, ams: 255 - t.n,
        entry: vir ? vir.find((v) => Number(v.id) === 255 - t.n) || null : P ? null : undefined }))
        .filter((e) => (vir ? e.entry : !P));
      const loaded = new Map(), loading = new Map();
      for (const t of tools) if (t.info) {
        const k = slotKey(t.info.snow); if (k) loaded.set(k, t.n);
        const l = slotKey(t.info.star); if (l && t.info.star !== t.info.snow) loading.set(l, t.n);
      }
      const keys = new Set([...tools.map((t) => `tool:${t.n}`), ...exts.map((e) => `ext:${e.n}`),
        ...units.flatMap((u) => [`unit:${u.ams}`, ...Array.from({ length: u.lanes }, (_, i) => `lane:${u.ams}:${i}`)]),
        ...spares.map((e) => `noz:${e.id}`)]);
      return { M, topo, P, ext, tools, units, exts, loaded, loading, spares, toolsFrom, keys };
    }

    function draw(m) {
      const nT = m.tools.length;
      const toolW = nT <= 4 ? 116 : nT <= 8 ? 92 : 60, toolGap = nT <= 8 ? 28 : 10, toolH = 66;
      const cell = 22, cgap = 5, upad = 12, ugap = 24;
      const unitW = (u) => Math.max(u.lanes * (cell + cgap) - cgap + 2 * upad, 132);
      const PAD = 20, yU = 26, unitH = 90, yT = yU + unitH + 86, yE = yT + toolH + 46, extW = 60, extH = 32;
      const nozW = 104, nozH = 26, nozGap = 10, yN = (m.exts.length ? yE + extH : yT + toolH) + 40;
      const toolsW = nT * toolW + Math.max(0, nT - 1) * toolGap;
      const unitsW = m.units.reduce((a, u) => a + unitW(u), 0) + Math.max(0, m.units.length - 1) * ugap;
      const sparesW = m.spares.length * nozW + Math.max(0, m.spares.length - 1) * nozGap;
      const W = Math.max(toolsW, unitsW, sparesW, 560) + 2 * PAD, H = m.spares.length ? yN + nozH + 16 : yE + extH + 26;
      const tx = new Map(m.tools.map((t, i) => [t.n, (W - toolsW) / 2 + i * (toolW + toolGap)]));
      const tc = (n) => tx.get(n) + toolW / 2;
      // Each unit sits over the tools it feeds, in that order, without overlapping its neighbours.
      const want = (u) => {
        const xs = (u.m ? u.m.lane_feeds || u.m.feeds : []).map((id) => tx.get(toolNum(id))).filter((x) => x != null);
        return (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length + toolW / 2 : W / 2) - unitW(u) / 2;
      };
      const order = [...m.units].sort((a, b) => want(a) - want(b));
      const left = order.map(want);
      for (let pass = 0; pass < 2; pass++) {
        for (let i = 0; i < order.length; i++) left[i] = Math.max(left[i], PAD, i ? left[i - 1] + unitW(order[i - 1]) + ugap : PAD);
        for (let i = order.length - 1; i >= 0; i--) left[i] = Math.min(left[i], W - PAD - unitW(order[i]), i < order.length - 1 ? left[i + 1] - ugap - unitW(order[i]) : Infinity);
      }
      const ux = new Map(order.map((u, i) => [u.ams, Math.max(PAD, left[i])]));
      const laneX = (u, i) => ux.get(u.ams) + upad + i * (cell + cgap) + cell / 2;
      const extX = (n) => tc(n) - extW / 2;

      const arrows = [];
      for (const u of m.units) {
        if (!u.m) continue;
        const ghost = u.present === false;
        if (u.m.lane_feeds) u.m.lane_feeds.forEach((id, i) => arrows.push({ x: laneX(u, i), y: yU + unitH, to: toolNum(id), cls: 'feed', ghost }));
        else {
          const switched = u.m.feeds.length > 1, now = u.s ? u.s.tool_now : undefined;
          u.m.feeds.forEach((id, k) => arrows.push({ x: ux.get(u.ams) + unitW(u) / 2 + (k - (u.m.feeds.length - 1) / 2) * 16, y: yU + unitH,
            to: toolNum(id), cls: !switched || now === toolNum(id) ? 'feed' : 'alt', ghost }));
        }
      }
      for (const [map, cls] of [[m.loaded, 'load'], [m.loading, 'star']]) for (const [key, n] of map) {
        const [kind, a, i] = key.split(':').map((x, j) => (j ? Number(x) : x));
        const u = kind === 'lane' && m.units.find((x) => x.ams === a);
        if (u && ux.has(u.ams)) arrows.push({ x: laneX(u, i), y: yU + unitH, to: n, cls });
      }
      // Spread the heads that meet one tool across its top edge.
      const into = {};
      for (const a of arrows.filter((a) => tx.has(a.to))) (into[a.to] = into[a.to] || []).push(a);
      for (const list of Object.values(into)) {
        list.sort((p, q) => p.x - q.x);
        const step = Math.min(12, (toolW - 24) / Math.max(1, list.length - 1));
        list.forEach((a, k) => { a.ex = tc(a.to) + (k - (list.length - 1) / 2) * step; });
      }

      const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, width: W, role: 'group', 'aria-label': 'Tools, units and spool holders of the example printer' });
      svg.style.minWidth = Math.round(W * 0.85) + 'px';
      const wires = s('g', { class: 'topo-wires' });
      const curve = (x1, y1, x2, y2) => { const k = (y2 - y1) / 2; return `M${x1} ${y1} C${x1} ${y1 + k} ${x2} ${y2 - k} ${x2} ${y2}`; };
      const over = (a) => (a.cls === 'load' || a.cls === 'star' ? 1 : 0);
      for (const a of arrows.sort((p, q) => over(p) - over(q))) {
        if (!tx.has(a.to)) continue;
        let x1 = a.x, y1 = a.y, x2 = a.ex, y2 = yT - 1, deg = 90;
        wires.append(s('g', { class: `topo-wire ${a.cls}${a.ghost ? ' ghost' : ''}` },
          s('path', { d: curve(x1, y1, x2, y2 + (deg > 0 ? -7 : 7)) }), arrowHead(x2, y2, deg, 8)));
      }
      for (const e of m.exts) {
        const cls = m.loading.get(`ext:${e.n}`) === e.n ? 'star' : m.loaded.get(`ext:${e.n}`) === e.n ? 'load' : 'feed';
        wires.append(s('g', { class: 'topo-wire ' + cls }, s('path', { d: `M${tc(e.n)} ${yE} V${yT + toolH + 8}` }), arrowHead(tc(e.n), yT + toolH + 1, -90, 8)));
      }
      svg.append(wires);

      const focusable = (key, label, cls, kids) => {
        const g = s('g', { class: cls + (getSel() === key ? ' sel' : ''), tabindex: 0, role: 'button', 'aria-label': label, 'aria-pressed': String(getSel() === key), 'data-key': key }, kids);
        const pick = (ev) => { ev.stopPropagation(); onPick(key); };
        g.addEventListener('click', pick);
        g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(ev); } });
        return g;
      };
      if (!m.units.length) {
        svg.append(s('text', { class: 'topo-empty', x: W / 2, y: yU + unitH / 2, 'text-anchor': 'middle',
          text: m.topo.material_units ? 'material_units is []: no box' : m.P && m.P.ams ? 'ams.ams is []: no box in status' : 'no unit in this example' }));
      }
      for (const u of m.units) {
        const x = ux.get(u.ams), w = unitW(u);
        const sub = u.present === false ? 'not in status' : u.m ? (u.m.model || (u.m.lane_feeds ? 'lanes to several tools' : '')) : 'no topology entry';
        const lanes = [];
        for (let i = 0; i < u.lanes; i++) {
          const tray = u.tray(i), stt = trayState(tray, u), cx = laneX(u, i), key = `lane:${u.ams}:${i}`;
          const fill = stt.cls === 'rec' ? rgba(tray.tray_color) : null;
          const r = s('rect', { x: cx - cell / 2, y: yU + 44, width: cell, height: 28, rx: 3 });
          if (fill) r.style.fill = fill;
          lanes.push(focusable(key, `Slot (${u.ams}, ${i}): ${stt.text}`, `topo-lane ${stt.cls}${m.loaded.has(key) ? ' loaded' : ''}`, [
            r, stt.cls === 'unknown' ? s('text', { class: 'q', x: cx, y: yU + 62, 'text-anchor': 'middle', text: '?' }) : null,
            stt.cls === 'empty' ? s('path', { class: 'slash', d: `M${cx - 7} ${yU + 66} L${cx + 7} ${yU + 50}` }) : null,
            s('text', { class: 'num', x: cx, y: yU + 84, 'text-anchor': 'middle', text: String(i) })]));
        }
        const dry = u.s && DRY[u.s.dry_status];
        svg.append(focusable(`unit:${u.ams}`, `Unit ams_id ${u.ams}`, 'topo-unit' + (u.present === false ? ' ghost' : '') + (dry ? ' drying' : ''), [
          s('rect', { class: 'box', x, y: yU, width: w, height: unitH, rx: 8 }),
          s('text', { class: 't', x: x + 12, y: yU + 18, text: `ams_id ${u.ams}` }),
          s('text', { class: 's', x: x + 12, y: yU + 33, text: sub }),
          u.s && u.s.humidity ? s('text', { class: 'st', x: x + w - 10, y: yU + 18, 'text-anchor': 'end', text: 'H' + u.s.humidity }) : null,
          dry ? s('text', { class: 'st dry', x: x + w - 10, y: yU + 33, 'text-anchor': 'end', text: dry }) : null, ...lanes]));
      }
      for (const t of m.tools) {
        const x = tx.get(t.n), narrow = toolW < 80;
        let loadedText = t.info ? slotText(t.info.snow) : t.inStatus === false ? 'not in status' : '';
        if (t.change === 'load') loadedText = (narrow ? '→ ' : 'loading ') + slotText(t.info.star);
        else if (t.change === 'unload') loadedText = 'unloading';
        const noz = t.nozzle ? (narrow ? `${t.nozzle.diameter}` : `${t.nozzle.diameter} ${t.nozzle.type}`)
          : t.mounted === false ? (narrow ? '∅' : 'no nozzle') : t.inStatus === false ? '' : '—';
        svg.append(focusable(`tool:${t.n}`, `Tool ${t.id}`, 'topo-tool' + (t.inStatus === false ? ' ghost' : '') + (t.current ? ' current' : '') + (t.change ? ' busy' : ''), [
          s('rect', { class: 'box', x, y: yT, width: toolW, height: toolH, rx: 8 }),
          s('text', { class: 't', x: x + 10, y: yT + 21, text: t.id }),
          t.current ? s('text', { class: 'cur', x: x + toolW - 8, y: yT + 20, 'text-anchor': 'end', text: narrow ? '●' : 'current' }) : null,
          s('text', { class: 's', x: x + 10, y: yT + 39, text: noz }),
          s('text', { class: 's ld', x: x + 10, y: yT + 56, text: narrow && loadedText === 'not in status' ? '' : (t.info && !narrow && !t.change ? 'snow ' : '') + loadedText })]));
      }
      for (const e of m.exts) {
        const x = extX(e.n), stt = trayState(e.entry), key = `ext:${e.n}`;
        const c = s('circle', { cx: x + 16, cy: yE + extH / 2, r: 9 });
        if (stt.cls === 'rec') c.style.fill = rgba(e.entry.tray_color);
        svg.append(focusable(key, `External slot of T${e.n}, ams_id ${e.ams}: ${stt.text}`, `topo-ext ${stt.cls}${m.loaded.has(key) ? ' loaded' : ''}`, [
          s('rect', { class: 'box', x, y: yE, width: extW, height: extH, rx: extH / 2 }), c,
          stt.cls === 'empty' ? s('path', { class: 'slash', d: `M${x + 10} ${yE + 22} L${x + 22} ${yE + 10}` }) : null,
          s('text', { class: 't', x: x + 31, y: yE + extH / 2 + 4, text: String(e.ams) })]));
      }
      m.spares.forEach((e, i) => {
        const x = (W - sparesW) / 2 + i * (nozW + nozGap);
        svg.append(focusable(`noz:${e.id}`, `Spare nozzle ${e.id}`, 'topo-noz', [
          s('rect', { class: 'box', x, y: yN, width: nozW, height: nozH, rx: nozH / 2 }),
          s('text', { class: 't', x: x + nozW / 2, y: yN + 17, 'text-anchor': 'middle', text: `#${e.id} ${e.diameter} ${e.type}` })]));
      });
      if (m.spares.length) svg.append(s('text', { class: 'topo-row', x: 6, y: yN - 10, text: 'Spare nozzles, from device.nozzle' }));
      svg.append(s('text', { class: 'topo-row', x: 6, y: yU - 10, text: 'Units, from ams.ams[] and material_units[]' }),
        s('text', { class: 'topo-row', x: 6, y: yT - 10, text: 'Tools, from device.extruder' }),
        m.exts.length ? s('text', { class: 'topo-row', x: 6, y: yE - 10, text: 'Spool holders, from vir_slot' }) : null);
      return svg;
    }

    const JSON_MAX = 60;
    function json(title, obj) {
      if (obj == null) return null;
      let text = JSON.stringify(obj, null, 2);
      const lines = text.split('\n');
      if (lines.length > JSON_MAX) text = lines.slice(0, JSON_MAX).join('\n') + '\n…';
      return h('div', { class: 'topo-json' }, h('h4', { text: title }), h('pre', { class: 'code', html: hlJSON(text) }));
    }
    const term = (name) => h('div', { class: 'term' }, h('b', { text: name + '. ' }), h('span', { html: T.terms[name] }));
    const termsFrom = () => h('p', { class: 'note' }, 'Terms from ', specLink(T.termsAnchor, T.termsSection));
    const kv = (rows) => h('dl', { class: 'kv' }, rows.filter(Boolean).flatMap(([k, v]) => [h('dt', { text: k }), h('dd', {}, v)]));
    const code = (t) => h('code', { text: String(t) });
    const packedRow = (ams, slot) => ['Packed', h('span', {}, code(`(${ams} << 8) | ${slot}`), ' = ', code(ams * 256 + slot), ` (${hex(ams * 256 + slot, 4)})`)];
    const reachers = (m, n) => {
      const out = [];
      for (const u of m.units) for (let i = 0; i < u.lanes; i++) { const r = u.reach(i); if (r && r.includes('T' + n)) out.push(`(${u.ams}, ${i})`); }
      if (m.exts.some((e) => e.n === n)) out.push(`(${255 - n}, 0)`);
      return out.length ? out.join(', ') : 'none in this example';
    };

    function side(m) {
      const sel = getSel();
      const [kind, a, b] = sel.split(':');
      const kids = [];
      if (kind === 'tool') {
        const n = Number(a), t = m.tools.find((x) => x.n === n);
        if (!t) return [h('p', { class: 'note', text: 'Select an element of the drawing.' })];
        const info = t.info;
        kids.push(h('h3', { text: `Tool ${t.id}` }),
          kv([['Tool number', code(n)],
            t.current != null ? ['Current tool', t.current ? 'yes (state bits 4–7)' : 'no'] : null,
            t.entry && 'part_fan' in t.entry ? ['part_fan', code(t.entry.part_fan)] : null,
            t.entry && 'filament_sensor' in t.entry ? ['filament_sensor', code(t.entry.filament_sensor)] : null,
            info ? ['Temperature', `${field(info.temp, 0, 15)} °C, target ${field(info.temp, 16, 31)} °C (temp ${info.temp})`] : null,
            info ? ['Nozzle mounted', field(info.info, 3, 3) ? 'yes (info bit 3)' : 'no (info bit 3 clear)'] : null,
            info ? ['Filament in tool', field(info.info, 16, 16) ? (field(info.info, 1, 1) ? 'present (bits 1 and 16)' : 'not present (bit 16 set, bit 1 clear)') : 'unknown: no current reading (bit 16 clear)'] : null,
            info ? ['Loaded now', h('span', {}, code(`snow ${info.snow}`), ' ', slotMeaning(info.snow))] : null,
            info ? ['Being loaded', h('span', {}, code(`star ${info.star}`), ' ', info.star === info.snow ? 'equals snow: no change runs on this tool' : slotMeaning(info.star))] : null,
            info ? ['Loaded before', h('span', {}, code(`spre ${info.spre}`), ' ', slotMeaning(info.spre))] : null,
            t.nozzle ? ['Nozzle', h('span', {}, `${t.nozzle.diameter} mm, `, code(t.nozzle.type), ` (device.nozzle id ${t.nozzle.id}, named by hnow)`)] : null,
            t.inStatus === false ? ['In status', 'not reported: a Printer with more than 15 tools reports tool 0 alone'] : null,
            n <= 14 ? ['External slot', h('span', {}, code(`(${255 - n}, 0)`), ', packed ', code((255 - n) * 256), '; none is ', code(65535), ', as on every tool')] : ['External slot', 'none: ams_id 240 stays unused, and a sixteenth tool has no external slot id'],
            ['Can be fed from', reachers(m, n)]]),
          term('Tool'), termsFrom(),
          json(`Status · device.extruder.info[${m.ext ? m.ext.info.indexOf(info) : 0}]`, info),
          json('Status · device.nozzle.info entry', t.nozzle));
        if (m.ext && t.current) kids.push(json('Status · device.extruder.state', m.ext.state));
      } else if (kind === 'unit') {
        const u = m.units.find((x) => x.ams === Number(a));
        const mu = u.m || {};
        kids.push(h('h3', { text: `Unit ams_id ${u.ams}` }),
          kv([['Address', h('span', {}, 'slots ', code(`(${u.ams}, 0)`), ' to ', code(`(${u.ams}, ${u.lanes - 1})`))],
            mu.model ? ['model', mu.model] : null,
            'unit_name' in mu ? ['unit_name', code(JSON.stringify(mu.unit_name))] : null,
            mu.sn ? ['sn', code(mu.sn)] : null,
            mu.lane_count != null ? ['lane_count', code(mu.lane_count)] : ['Lanes', `${u.lanes}, counted from the trays in status`],
            mu.feeds ? ['feeds', code(JSON.stringify(mu.feeds))] : ['feeds', 'not given in this example'],
            mu.lane_feeds ? ['lane_feeds', h('span', {}, code(JSON.stringify(mu.lane_feeds)), ': each lane reaches the tool its entry names, in place of feeds')] : null,
            mu.feeds && mu.feeds.length > 1 && !mu.lane_feeds ? ['Switch', u.s && u.s.tool_now != null ? h('span', {}, 'routed to ', code('T' + u.s.tool_now), ' now (tool_now)') : 'route not reported: no tool_now in status'] : null,
            'dryer' in mu ? ['dryer', code(mu.dryer)] : null,
            'rfid' in mu ? ['rfid', code(mu.rfid)] : null,
            ['In status', u.present == null ? 'no status in this example' : u.present ? 'listed in ams.ams[]: present now' : 'not listed: absent now, or on a Printer with more than 15 tools, a unit none of whose lanes reaches tool 0'],
            u.s && u.s.temp != null ? ['temp', `${u.s.temp} °C`] : null,
            u.s && u.s.humidity != null ? ['humidity', `level ${u.s.humidity}, from 1 (wettest) to 5 (driest)`] : null,
            u.s && u.s.dry_status != null ? ['dry_status', `${u.s.dry_status}: ${DRY_TEXT[u.s.dry_status] || 'not defined by OPCP'}`] : null,
            u.s && u.s.dry_sub_status != null ? ['dry_sub_status', `${u.s.dry_sub_status}: ${{ 0: 'neither', 1: 'heating', 2: 'dehumidifying' }[u.s.dry_sub_status] || 'not defined by OPCP'}`] : null,
            u.s && u.s.dry_time != null ? ['dry_time', `${u.s.dry_time} min left`] : null,
            u.s && u.s.dry_setting ? ['dry_setting', `${u.s.dry_setting.dry_filament} at ${u.s.dry_setting.dry_temperature} °C for ${u.s.dry_setting.dry_duration} h`] : null,
            u.s && u.s.dry_sf_reason ? ['dry_sf_reason', code(JSON.stringify(u.s.dry_sf_reason))] : null,
            u.s && u.s.tool_now != null ? ['tool_now', code('T' + u.s.tool_now)] : null]),
          term('Box'), termsFrom(),
          json(`Status · ams.ams[${u.index}]`, u.s));
      } else if (kind === 'lane') {
        const u = m.units.find((x) => x.ams === Number(a)), i = Number(b), tray = u.tray(i), stt = trayState(tray, u);
        const reach = u.reach(i);
        const by = m.loaded.get(sel);
        kids.push(h('h3', { text: `Slot (${u.ams}, ${i})` }),
          kv([['Address', h('span', {}, code(`ams_id ${u.ams}`), ', ', code(`slot_id ${i}`))], packedRow(u.ams, i),
            ['Reaches', reach ? reach.join(', ') + (u.m.lane_feeds ? ' (its lane_feeds entry)' : ' (the unit’s feeds)') : 'not given in this example'],
            ['Slot state', stt.text],
            tray && tray.tray_type ? ['Material', h('span', {}, code(tray.tray_type), ' ', code(tray.tray_info_idx), ' ', code(tray.tray_color))] : null,
            ['Loaded now', by != null ? `in T${by} (its snow)` : 'in no tool']]),
          term('Box slot'), termsFrom(),
          json(`Status · ams.ams[${u.index}].tray[${tray && u.s ? u.s.tray.indexOf(tray) : ''}]`, tray));
      } else if (kind === 'noz') {
        const e = m.spares.find((x) => x.id === Number(a));
        kids.push(h('h3', { text: `Nozzle ${e.id}` }),
          kv([['id', code(e.id)], ['diameter', `${e.diameter} mm`], ['type', code(e.type)],
            ['On a tool', 'no: no tool’s hnow names it, so it is a spare']]),
          json('Status · device.nozzle.info entry', e));
      } else if (kind === 'ext') {
        const n = Number(a), e = m.exts.find((x) => x.n === n), stt = trayState(e.entry), by = m.loaded.get(sel);
        kids.push(h('h3', { text: `External slot of T${n}` }),
          kv([['Address', h('span', {}, code(`ams_id ${255 - n}`), ', ', code('slot_id 0'))], packedRow(255 - n, 0),
            ['Virtual tray id', code(`"${255 - n}"`)], ['Reaches', `T${n} only`], ['Slot state', stt.text],
            e.entry && e.entry.tray_type ? ['Material', h('span', {}, code(e.entry.tray_type), ' ', code(e.entry.tray_info_idx), ' ', code(e.entry.tray_color))] : null,
            ['Loaded now', by != null ? `in T${by} (its snow)` : 'in no tool']]),
          term('External slot'), term('Virtual tray id'), termsFrom(),
          json(`Status · vir_slot[${m.P && m.P.vir_slot ? m.P.vir_slot.indexOf(e.entry) : ''}]`, e.entry));
      }
      return kids.map((k) => (k && k.nodeType ? specLinks(k) : k));
    }

    function legend(player) {
      const sw = (cls, kids) => s('svg', { class: 'sw ' + cls, viewBox: '0 0 22 16', width: 22, height: 16, 'aria-hidden': 'true' }, kids);
      const lane = (cls, extra) => sw('topo-lane ' + cls, [s('rect', { x: 4, y: 1, width: 14, height: 14, rx: 2 }), extra]);
      const wire = (cls) => sw('topo-wire ' + cls, [s('path', { d: 'M1 8 H15' }), arrowHead(21, 8, 0, 6)]);
      return [
        [lane('rec swatch'), 'filament recorded, in its colour'], [lane('empty', s('path', { class: 'slash', d: 'M7 12 L15 4' })), 'empty'],
        [lane('unknown', s('text', { class: 'q', x: 11, y: 12, 'text-anchor': 'middle', text: '?' })), 'state not known'],
        [lane('unconf'), 'not configured'], [lane('nostat'), 'no status'], [lane('rec swatch loaded'), 'loaded now (snow)'],
        [wire('feed'), 'feeds'], [wire('alt'), 'can reach, through a switch routed elsewhere or not reported'], [wire('load'), 'feeding the loaded slot'],
        ...(player ? [[wire('star'), 'being loaded (star)'], [lane('rec swatch chg-sw'), 'changed by this message']] : []),
      ].map(([icon, text]) => h('span', {}, icon, text));
    }
    return { toolNum, field, slotText, build, draw, side, legend, code, DRY_TEXT };
  }

  /* ---------------- printer lab ----------------
     One printer at a time, drawn as the Slicer sees it. A printer from the specification's examples is a still: its
     topology and status as the spec prints them. A printer to play runs a change message by message: each message is
     merged into a copy of the printer's state as a receiver merges it, so every frame shows the printer after that
     message, the parts it changed, and why each key is in it or left out. */
  D.topology && (function lab() {
    const T = D.topology, C = D.changes || { printers: {}, scenarios: [], groups: [], keys: [], rules: [], legend: {} };
    $('#topo-lede').textContent = T.lede;
    const byId = Object.fromEntries(C.scenarios.map((sc) => [sc.id, sc]));
    const ENVELOPE = new Set(['command', 'msg', 'sequence_id']);
    const clone = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
    const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x)
      ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
    const same = (a, b) => canon(a) === canon(b);
    const pick = (obj, key) => key.split('.').reduce((o, k) => (o == null ? undefined : o[k]), obj);
    const scalar = (v) => v === null || typeof v !== 'object';
    const flat = (v) => v && typeof v === 'object' && !Array.isArray(v)
      && Object.values(v).every((x) => scalar(x) || (Array.isArray(x) && x.every(scalar)));
    const ident = (it) => (it && typeof it === 'object'
      ? ('id' in it ? 'id:' + it.id : 'ams_id' in it ? `slot:${it.ams_id}:${it.slot_id}` : null) : null);
    const byIdent = (list) => new Map((list || []).map((it, i) => [ident(it) || 'i:' + i, it]));

    // src: { ex, st } for a spec example, { pid, sc } for a printer to play (sc null at rest).
    let src = { ex: 0, st: 0 }, at = 0, run = null, tab = 'part', sel = '', picked = false, playing = false, timer = null, speed = 1;
    const kit = topoKit(T, () => sel, (key) => { sel = key; picked = true; if (tab !== 'mf') tab = 'part'; paint(key); });
    const playing_ = () => src.pid != null;

    // A receiver's copy (Full snapshots and diffs): a full snapshot is the new base, and a diff is merged into it, objects
    // key by key at every depth, arrays and plain values whole, and the slot group's keys, ams and vir_slot, whole.
    const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
    function merge(dst, src) {
      for (const [k, v] of Object.entries(src)) {
        if (isObj(v) && isObj(dst[k]) && k !== 'ams' && k !== 'vir_slot') merge(dst[k], v);
        else dst[k] = clone(v);
      }
    }
    function apply(state, p) {
      const body = Object.fromEntries(Object.entries(p).filter(([k]) => !ENVELOPE.has(k)));
      if (p.msg === 0) {
        for (const k of Object.keys(state)) delete state[k];
        Object.assign(state, clone(body));
      } else merge(state, body);
    }
    // How each tracked key fared in one message, against the state before it.
    function fate(before, step) {
      const res = Object.fromEntries(C.keys.map((k) => [k.key, 'none']));
      if (step.kind === 'manifest') res.manifest = 'changed';
      if (step.kind !== 'report') return res;
      for (const k of C.keys) {
        const nv = pick(step.payload.print, k.key);
        if (nv !== undefined) res[k.key] = same(nv, pick(before, k.key)) ? 'whole' : 'changed';
      }
      return res;
    }
    // The parts of the drawing a message changed, as the drawing's keys.
    function touched(a, b, ta, tb) {
      const out = new Set();
      const ua = byIdent(a.ams && a.ams.ams), ub = byIdent(b.ams && b.ams.ams);
      for (const id of new Set([...ua.keys(), ...ub.keys()])) {
        const x = ua.get(id), y = ub.get(id), n = (x || y).id;
        if (!x || !y) { out.add('unit:' + n); continue; }
        const { tray: tx, ...rx } = x, { tray: ty, ...ry } = y;
        if (!same(rx, ry)) out.add('unit:' + n);
        const ta2 = byIdent(tx), tb2 = byIdent(ty);
        for (const tid of new Set([...ta2.keys(), ...tb2.keys()])) if (!same(ta2.get(tid), tb2.get(tid))) out.add(`lane:${n}:${(ta2.get(tid) || tb2.get(tid)).id}`);
      }
      if (a.ams && b.ams) {
        const { ams: _a, ...fa } = a.ams, { ams: _b, ...fb } = b.ams;
        if (!same(fa, fb)) for (const id of ub.keys()) out.add('unit:' + ub.get(id).id);
      }
      const va = byIdent(a.vir_slot), vb = byIdent(b.vir_slot);
      for (const id of new Set([...va.keys(), ...vb.keys()])) if (!same(va.get(id), vb.get(id))) out.add('ext:' + (255 - Number((va.get(id) || vb.get(id)).id)));
      const ea = (a.device || {}).extruder, eb = (b.device || {}).extruder;
      if (ea && eb) {
        const ia = byIdent(ea.info), ib = byIdent(eb.info);
        for (const id of new Set([...ia.keys(), ...ib.keys()])) if (!same(ia.get(id), ib.get(id))) out.add('tool:' + (ia.get(id) || ib.get(id)).id);
        if (ea.state !== eb.state) for (const v of [ea.state, eb.state]) {
          out.add('tool:' + kit.field(v, 4, 7));
          if (kit.field(v, 19, 19)) out.add('tool:' + kit.field(v, 15, 18));
        }
      }
      if (a.ams_status !== b.ams_status && eb) for (const v of [ea && ea.state, eb.state]) if (v != null && kit.field(v, 19, 19)) out.add('tool:' + kit.field(v, 15, 18));
      const na = byIdent((a.device || {}).nozzle && a.device.nozzle.info), nb = byIdent((b.device || {}).nozzle && b.device.nozzle.info);
      for (const id of new Set([...na.keys(), ...nb.keys()])) if (!same(na.get(id), nb.get(id))) {
        const nid = (na.get(id) || nb.get(id)).id;
        const holder = eb && eb.info.find((t) => kit.field(t.info, 3, 3) && t.hnow === nid);
        out.add(holder ? 'tool:' + holder.id : 'noz:' + nid);
      }
      const ma = new Set(((ta || {}).material_units || []).map((u) => u.ams_id));
      for (const u of (tb || {}).material_units || []) if (!ma.has(u.ams_id)) out.add('unit:' + u.ams_id);
      return out;
    }
    // The box, spool holder or slot an error code names, as the drawing's keys: from a reply's err_code, a new
    // print_error, and the health items of a changed hms. A code names what its catalogue text names.
    function errorParts(before, after, step) {
      const out = new Set();
      const mark = (e) => {
        if (e.ams == null) return;
        if (e.ams <= 239) out.add(e.slotId != null ? `lane:${e.ams}:${e.slotId}` : `unit:${e.ams}`);
        else if (e.ams >= 241) out.add(`ext:${255 - e.ams}`);
      };
      const p = step.payload && step.payload.print;
      if (step.kind === 'reply' && p && p.err_code) mark(ERR.device(p.err_code));
      if (after.print_error && after.print_error !== before.print_error) mark(ERR.device(after.print_error));
      if (!same(after.hms, before.hms)) for (const it of after.hms || []) mark(ERR.item(it.attr, it.code));
      return out;
    }
    // The frames of a printer to play: frame 0 is its state before the change, frame i the state after message i.
    function frames(pid, sc) {
      const pr = C.printers[pid];
      let state = clone(pr.state), topo = clone(pr.topology);
      const list = [{ state: clone(state), topo: clone(topo), res: null, parts: new Set() }];
      for (const st of sc ? sc.steps : []) {
        const before = clone(state), tBefore = clone(topo);
        const res = fate(before, st);
        if (st.kind === 'report') apply(state, st.payload.print);
        if (st.kind === 'manifest') topo = clone(st.payload.info.capabilities.topology);
        const parts = touched(before, state, tBefore, topo);
        for (const k of errorParts(before, state, st)) parts.add(k);
        list.push({ step: st, before, tBefore, res, state: clone(state), topo: clone(topo), parts });
      }
      return list;
    }
    const total = (list) => {
      const out = Object.fromEntries(C.keys.map((k) => [k.key, 'none']));
      for (const f of list) if (f.res) for (const [k, r] of Object.entries(f.res)) if (r === 'changed' || (r === 'whole' && out[k] === 'none')) out[k] = r;
      return out;
    };
    // What the drawing is built from in this frame.
    const stOf = (f) => (playing_() ? { topology: { value: f.topo }, status: { print: f.state } } : T.examples[src.ex].states[src.st]);

    // JSON in the spec's layout, every value that differs from prev marked: the envelope and the top-level
    // objects one key per line, a nested object of plain values (a tray, a tool, a nozzle) on one line.
    const keyHtml = (k) => `<span class="t-key">${esc(JSON.stringify(k))}</span>: `;
    const val = (v) => hlJSON(JSON.stringify(v));
    const mark = (html, on) => (on ? `<mark>${html}</mark>` : html);
    function inline(v, prev) {
      const fresh = prev === undefined;
      const parts = Object.entries(v).map(([k, x]) => mark(keyHtml(k) + val(x), !fresh && !same(x, prev[k])));
      return mark('{ ' + parts.join(', ') + ' }', fresh);
    }
    const partner = (prev, it, i) => {
      if (!Array.isArray(prev)) return undefined;
      const k = ident(it);
      return k == null ? prev[i] : prev.find((p) => ident(p) === k);
    };
    function lines(v, prev, ind, lead, tail) {
      const pad = ' '.repeat(ind);
      if (scalar(v) || (Array.isArray(v) && v.every(scalar))) return [pad + lead + mark(val(v), prev === undefined || !same(v, prev)) + tail];
      if (flat(v) && ind >= 4) return [pad + lead + inline(v, prev && typeof prev === 'object' ? prev : undefined) + tail];
      if (Array.isArray(v)) {
        if (!v.length) return [pad + lead + mark('[]', prev === undefined || !same(v, prev)) + tail];
        return [pad + lead + '[', ...v.flatMap((it, i) => lines(it, partner(prev, it, i), ind + 2, '', i < v.length - 1 ? ',' : '')), pad + ']' + tail];
      }
      const ks = Object.keys(v);
      return [pad + lead + '{',
        ...ks.flatMap((k, i) => lines(v[k], prev && typeof prev === 'object' ? prev[k] : undefined, ind + 2, keyHtml(k), i < ks.length - 1 ? ',' : '')),
        pad + '}' + tail];
    }
    // Long lines wrap under a hanging indent, so a marked value at the end of a tray stays in view.
    const codeBlock = (v, prev) => h('pre', { class: 'code chg-code', html: lines(v, prev, 0, '', '').map((l) => {
      const ind = l.match(/^ */)[0].length;
      return `<span class="cl${l.includes('<mark>') ? ' on' : ''}" style="padding-left: calc(14px + ${ind + 4}ch); text-indent: -4ch">${l.slice(ind) || ' '}</span>`;
    }).join('') });

    const WHO = { command: 'Slicer → Printer · request', reply: 'Printer → Slicer · reply', report: 'Printer → Slicer · status', manifest: 'Printer → Slicer · manifest' };
    const SYM = { changed: ['●', 'chg-on'], whole: ['○', 'chg-whole'], none: ['—', 'chg-none'] };
    const short = Object.fromEntries(C.keys.map((k) => [k.key, k.short]));
    const keyChips = (f) => {
      if (!f.res) return [];
      if (f.step.kind === 'command' || f.step.kind === 'reply') return [h('span', { class: 'chg-k', text: f.step.payload.print.command })];
      return C.keys.filter((k) => f.res[k.key] !== 'none').map((k) => h('span', { class: 'chg-k ' + f.res[k.key], text: short[k.key] }));
    };
    const amsStatusText = (v) => {
      if (v === 0) return 'no filament change runs';
      const def = D.fields && D.fields.bits && (D.fields.bits.ams_status || [])[0];
      const step = def ? def.parts.find((p) => p.name === 'sub').values[String(kit.field(v, 0, 7))] : null;
      return kit.field(v, 8, 31) === 1 ? `a change runs: ${step || 'step not defined by OPCP'}` : 'main not defined by OPCP';
    };
    const chip = (c, text) => h('span', { class: 'chip', style: `--c: var(${c})`, text });

    // The line above the drawing: what runs on the printer in this frame.
    function now(m) {
      const P = m.P || {}, chips = [];
      if (P.ams_status != null) chips.push(chip(P.ams_status ? '--warn' : '--ink-3', `ams_status ${P.ams_status}: ${amsStatusText(P.ams_status)}`));
      for (const t of m.tools) if (t.change) chips.push(chip('--warn', t.change === 'load' ? `T${t.n} loading ${kit.slotText(t.info.star)}` : `T${t.n} unloading`));
      for (const u of m.units) if (u.s && u.s.dry_status) chips.push(chip('--warn',
        `box ${u.ams}: ${kit.DRY_TEXT[u.s.dry_status] || 'dry_status ' + u.s.dry_status}${u.s.dry_sub_status ? (u.s.dry_sub_status === 1 ? ', heating' : ', dehumidifying') : ''}${u.s.dry_time != null ? `, ${u.s.dry_time} min left` : ''}`));
      for (const u of m.units) if (u.present === false) chips.push(chip('--ink-3', `box ${u.ams} absent`));
      if (P.print_error) {
        const e = ERR.device(P.print_error);
        chips.push(chip(e.special ? '--ink-3' : '--bad', `print_error ${hex(P.print_error, 8)}: ${e.special ? 'the cancel code' : e.shown || 'not in the OPCP catalogue'}`));
      }
      for (const it of P.hms || []) {
        const e = ERR.item(it.attr, it.code);
        chips.push(chip('--warn', `hms ${ERR.h8(it.attr)} ${ERR.h8(it.code)}: ${e.shown || 'not in the OPCP catalogue'}`));
      }
      if (!chips.length) chips.push(chip('--ink-3', 'Nothing runs'));
      return chips;
    }

    // What the receiver held for each key a report carries.
    function heldFor(state, print) {
      const out = {};
      for (const k of Object.keys(print)) {
        if (ENVELOPE.has(k)) out[k] = print[k];
        else if (k === 'device') { out.device = {}; for (const dk of Object.keys(print.device)) out.device[dk] = clone((state.device || {})[dk]); }
        else out[k] = clone(state[k]);
      }
      return out;
    }
    const sayP = (text) => h('p', { class: 'say', text });
    function paneMessage(f) {
      if (!f.res) return [sayP(src.sc ? 'The state the Slicer holds before the change. Play, or step through, to see each message.' : 'Pick a change above to play it on this printer.'),
        h('h4', { text: 'The Slicer’s copy now' }), codeBlock(f.state, f.state)];
      const p = f.step.payload;
      let prev = p;
      if (f.step.kind === 'report') prev = { print: heldFor(f.before, p.print) };
      if (f.step.kind === 'manifest') { prev = clone(p); prev.info.capabilities.topology = f.tBefore; }
      return [h('div', { class: 'chg-msg-head' }, chip('--ch-mqtt', WHO[f.step.kind]), copyButton(() => JSON.stringify(p))),
        h('div', { class: 'chg-msg-head' }, h('b', { text: f.step.label })), sayP(f.step.detail), codeBlock(p, prev)];
    }
    function paneKeys(f) {
      const sc = byId[src.sc], kids = [];
      if (!f.res) kids.push(sayP('No message yet. Step forward to see which keys each message carries, and why.'));
      else if (f.step.kind === 'command') kids.push(sayP('A request changes nothing the Slicer holds. The Printer answers it, and the status reports after it carry the change.'));
      else if (f.step.kind === 'reply') kids.push(sayP('A reply changes nothing the Slicer holds: the Slicer updates from the status reports that follow.'
        + (f.step.payload.print.err_code != null ? ' Its err_code is a notice about this request, which the Slicer shows; it does not set print_error.' : '')));
      else kids.push(h('dl', { class: 'chg-keys' }, C.keys.map((k) => {
        const r = f.res[k.key];
        return h('div', {}, h('dt', {}, h('span', { class: SYM[r][1], text: SYM[r][0] }), h('code', { text: k.key })), h('dd', { text: k[r] || k.none }));
      })));
      kids.push(h('h4', { text: 'What the client does' }), sayP(sc.client),
        specLinks(h('p', { class: 'links' }, 'In the spec: ', sc.links.flatMap((l, i) => [i ? ' · ' : '', h('a', { href: l.href, text: l.text })]))));
      return kids;
    }
    function paneState(f, prevFrame) {
      if (!playing_()) {
        const st = stOf(f);
        return st.status ? [sayP('The example’s status, trimmed to device and the slot group.'), specLinks(h('p', { class: 'links' }, 'From ', specLink(st.status.from.href, st.status.from.text))), codeBlock(st.status.print, st.status.print)]
          : [sayP('This example carries no status.')];
      }
      const kind = f.step && f.step.kind;
      const how = kind !== 'report' ? (kind === 'manifest' ? 'a manifest push, which replaces the Slicer’s manifest and leaves this copy as it was'
          : 'a command or its reply, which leaves this copy as it was')
        : f.step.payload.print.msg === 0 ? 'a full snapshot, the new base' : 'a report merged in key by key, the slot group replaced whole';
      return [sayP(f.res ? `The Slicer’s copy after this message: ${how}. Marked values differ from its copy before the message.`
        : 'The Slicer’s copy before the change.'), codeBlock(f.state, prevFrame ? prevFrame.state : f.state)];
    }
    function paneDecode(m) {
      const bits = (D.fields && D.fields.bits) || {}, P = m.P || {}, kids = [];
      const one = (name, v) => { const def = (bits[name] || [])[0]; if (def && v != null) kids.push(h('div', { class: 'dec' }, h('div', { class: 'dec-head' }, h('h4', { text: `${name} = ${v}` })), h('div', { class: 'dec-out' }, decodeRows(def, v)))); };
      // Error codes first: a reply's err_code, then the condition and the health items the Slicer holds.
      const step = run[at].step, rp = step && step.kind === 'reply' ? step.payload.print : null;
      const errs = [];
      if (rp && rp.err_code != null) errs.push(['err_code in this reply', ERR.device(rp.err_code), 'reply']);
      if (P.print_error) errs.push(['print_error', ERR.device(P.print_error), true]);
      (P.hms || []).forEach((it, i) => errs.push([`hms[${i}]`, ERR.item(it.attr, it.code), true]));
      for (const [label, e, mode] of errs) kids.push(h('div', { class: 'dec' }, h('div', { class: 'dec-head' }, h('h4', { text: label }),
        h('a', { href: '#errors', class: 'note', text: 'How a code is read' })), ERR.read(e, mode)));
      one('device.extruder.state', m.ext && m.ext.state);
      one('ams_status', P.ams_status);
      const [kind, a] = sel.split(':');
      const t = kind === 'tool' && m.ext ? m.ext.info.find((x) => x.id === Number(a)) : null;
      if (t) { one('device.extruder.info[].info', t.info); one('device.extruder.info[].snow', t.star); }
      if (!kids.length) return [sayP('No packed field to decode in this frame.')];
      kids.unshift(sayP((errs.length ? 'The error codes of this frame, read as a client reads them, then its other packed fields. ' : 'The packed fields of this frame. ')
        + (t ? `Below them, tool ${t.id}’s info and star, the slot it is loading, which equals snow when no change runs.` : 'Select a tool in the drawing to decode its info and star too.')));
      return kids;
    }
    // The printer's whole capabilities.topology, as its manifest carries it: one row per tool and per unit. The row of
    // the selected part (a tool or its spool holder, a unit or one of its lanes) is marked, and a row selects its part.
    const mfInline = (v) => (Array.isArray(v) ? `[${v.map(mfInline).join(', ')}]`
      : v && typeof v === 'object' ? (Object.keys(v).length ? `{ ${Object.entries(v).map(([k, x]) => `${JSON.stringify(k)}: ${mfInline(x)}`).join(', ')} }` : '{}')
        : JSON.stringify(v));
    function paneManifest(st, m) {
      if (!m.M) return [sayP(st.stated && st.stated.topology ? 'This example gives its topology only in words, quoted above.' : 'This example carries no topology.')];
      const [kind, a] = sel.split(':');
      const selTool = kind === 'tool' || kind === 'ext' ? 'T' + a : null;
      const selUnit = kind === 'unit' || kind === 'lane' ? Number(a) : null;
      const line = (text) => h('div', { class: 'mf-line', html: hlJSON(text) });
      const row = (text, key, on, label) => {
        const go = () => { if (m.keys.has(key)) { sel = key; picked = true; paint(); } };
        const el = h('div', { class: 'mf-part', role: 'button', tabindex: 0, 'aria-pressed': String(on), 'aria-label': label, html: hlJSON(text), onclick: go });
        el.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
        return el;
      };
      const box = h('div', { class: 'mf-json' }, line('{'));
      const keys = Object.keys(m.M);
      keys.forEach((k, i) => {
        const comma = i < keys.length - 1 ? ',' : '', v = m.M[k];
        if ((k === 'tools' || k === 'material_units') && Array.isArray(v) && v.length) {
          box.append(line(`  ${JSON.stringify(k)}: [`));
          v.forEach((e, j) => {
            const text = '    ' + mfInline(e) + (j < v.length - 1 ? ',' : '');
            box.append(k === 'tools' ? row(text, `tool:${kit.toolNum(e.id)}`, e.id === selTool, `Tool ${e.id}`)
              : row(text, `unit:${e.ams_id}`, e.ams_id === selUnit, `Unit ams_id ${e.ams_id}`));
          });
          box.append(line('  ]' + comma));
        } else box.append(line(`  ${JSON.stringify(k)}: ${mfInline(v)}${comma}`));
      });
      box.append(line('}'));
      return [h('h4', {}, 'Manifest · ', h('code', { text: 'capabilities.topology' })),
        specLinks(h('p', { class: 'note' }, st.topology.from ? ['From ', specLink(st.topology.from.href, st.topology.from.text), '. '] : 'The topology of the manifest the printer last sent. ', 'Select a row to select its part in the drawing.')),
        h('div', { class: 'topo-mf-code' }, box)];
    }

    // The title: a spec example's text and source, or a printer to play and its change.
    function title(m) {
      if (!playing_()) {
        const ex = T.examples[src.ex], st = ex.states[src.st];
        const kids = [h('h3', { text: ex.title }), ...ex.summary.concat(st.summary).map((p) => h('p', { html: p }))];
        if (ex.states.length > 1) {
          const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'State' });
          segmented(seg, ex.states.map((x, i) => [String(i), x.label]), String(src.st), (v) => load({ ex: src.ex, st: Number(v) }));
          kids.push(seg);
        }
        const rows = [];
        if (st.topology) rows.push(['Topology', specLink(st.topology.from.href, st.topology.from.text)]);
        else if (st.stated && st.stated.topology) rows.push(['Topology', 'not printed in the example; its text says: ', h('q', { html: st.stated.html })]);
        else rows.push(['Topology', 'not in this example']);
        if (st.status) rows.push(['Status', specLink(st.status.from.href, st.status.from.text), ', trimmed to device and the slot group']);
        else rows.push(['Status', 'none in this example', st.stated ? h('span', {}, '; its text says: ', h('q', { html: st.stated.html })) : null]);
        rows.push(['Tools', 'from ' + m.toolsFrom]);
        const flags = st.flags && st.flags.value;
        if (flags && 'support_tool_select' in flags) rows.push(['support_tool_select', kit.code(flags.support_tool_select), ' in the manifest’s capabilities.flags']);
        kids.push(h('dl', { class: 'kv' }, rows.flatMap(([k, ...v]) => [h('dt', { text: k }), h('dd', {}, v)])));
        return [specLinks(h('div', { class: 'chg-title' }, kids))];
      }
      const pr = C.printers[src.pid], sc = byId[src.sc];
      return [h('div', { class: 'chg-title' },
        sc ? h('h3', { text: sc.title }) : h('h3', { text: pr.name }),
        sc ? h('p', { text: sc.summary }) : h('p', { text: 'Pick a change above to play it on this printer.' }),
        h('p', { class: 'printer' }, h('b', { text: 'Printer: ' + pr.name + '. ' }), pr.text))];
    }
    const TABS = { play: [['msg', 'Message'], ['keys', 'Keys'], ['part', 'Selected part'], ['state', 'Slicer’s copy'], ['dec', 'Decode'], ['mf', 'Manifest']],
      rest: [['part', 'Selected part'], ['state', 'Status'], ['dec', 'Decode'], ['mf', 'Manifest']] };

    function paint(focusKey) {
      const f = run[at], prevFrame = at ? run[at - 1] : null, st = stOf(f), m = kit.build(st);
      if (!m.keys.has(sel)) sel = m.tools.length ? `tool:${m.tools[0].n}` : '';
      $('#lab-now').replaceChildren(...now(m));
      const svg = kit.draw(m);
      for (const key of f.parts) { const g = svg.querySelector(`[data-key="${key}"]`); if (g) g.classList.add('chg'); }
      $('#lab-svg').replaceChildren(svg);
      [...$('#lab-steps').children].forEach((li, i) => { li.setAttribute('aria-current', String(i === at)); li.classList.toggle('past', i < at); });
      const curLi = $('#lab-steps').children[at], box = $('#lab-steps');
      if (curLi && (curLi.offsetTop < box.scrollTop || curLi.offsetTop + curLi.offsetHeight > box.scrollTop + box.clientHeight)) box.scrollTop = curLi.offsetTop - 40;
      $('#lab-scrub').value = String(at);
      $('#lab-count').textContent = `${at} / ${run.length - 1}`;
      $('#lab-prev').disabled = at === 0; $('#lab-next').disabled = at === run.length - 1;
      const tabs = src.sc ? TABS.play : TABS.rest;
      if (!tabs.some(([v]) => v === tab)) tab = tabs[0][0];
      segmented($('#lab-tab'), tabs, tab, (v) => { tab = v; paint(); });
      const pane = tab === 'msg' ? paneMessage(f) : tab === 'keys' ? paneKeys(f) : tab === 'state' ? paneState(f, prevFrame)
        : tab === 'dec' ? paneDecode(m) : tab === 'mf' ? paneManifest(st, m) : kit.side(m).filter(Boolean);
      $('#lab-pane').replaceChildren(...pane);
      if (focusKey) { const g = $(`#lab-svg [data-key="${focusKey}"]`); if (g) g.focus(); }
    }
    function go(i) {
      at = Math.max(0, Math.min(run.length - 1, i));
      // Follow the change: select the first part this message changed, unless the user picked one.
      if (!picked && run[at].parts.size) sel = [...run[at].parts][0];
      paint();
      $('#lab-pane').scrollTop = 0;
    }
    function setPlay(on) {
      playing = on; clearTimeout(timer);
      $('#lab-play span').textContent = on ? 'Pause' : 'Play';
      $('#lab-play path').setAttribute('d', on ? 'M3 2h4v12H3zM9 2h4v12H9z' : 'M4 2l10 6-10 6z');
      if (on) tick();
    }
    function tick() { timer = setTimeout(() => { if (at >= run.length - 1) { setPlay(false); return; } go(at + 1); tick(); }, 2600 / speed); }

    function load(next) {
      setPlay(false);
      const keepSel = src.ex === next.ex && next.ex != null;
      src = next; picked = keepSel && picked;
      if (!keepSel) sel = '';
      run = playing_() ? frames(src.pid, byId[src.sc]) : [{ state: (T.examples[src.ex].states[src.st].status || {}).print || {}, res: null, parts: new Set() }];
      at = 0;
      if (src.sc) tab = byId[src.sc].group === 'errors' ? 'dec' : 'msg';
      for (const b of $('#lab-pick').querySelectorAll('button[data-ex]')) b.setAttribute('aria-pressed', String(Number(b.dataset.ex) === src.ex));
      for (const b of $('#lab-pick').querySelectorAll('button[data-pid]')) b.setAttribute('aria-pressed', String(b.dataset.pid === src.pid));
      for (const b of $('#lab-pick').querySelectorAll('button[data-sc]')) b.setAttribute('aria-pressed', String(b.dataset.sc === src.sc));
      for (const tr of $('#lab-matrix').querySelectorAll('tbody tr')) tr.setAttribute('aria-current', String(tr.dataset.id === src.sc));
      $('#lab-title').replaceChildren(...title(kit.build(stOf(run[0]))));
      $('#lab-ctl').hidden = !src.sc;
      $('#lab-steps').hidden = !src.sc;
      $('#lab-scrub').max = String(run.length - 1);
      $('#lab-steps').replaceChildren(...(src.sc ? run.map((f, i) => {
        const li = h('li', { tabindex: 0, 'aria-label': i ? `Message ${i}: ${f.step.label}` : 'Before the change' },
          h('span', { class: 'n', text: String(i) }),
          h('span', { class: 'who', text: i ? WHO[f.step.kind] : 'The Slicer’s copy' }),
          h('span', {}, h('span', { class: 'lb', text: i ? f.step.label : 'Before the change' }), h('span', { class: 'ks' }, keyChips(f))));
        li.addEventListener('click', () => { setPlay(false); go(i); });
        li.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setPlay(false); go(i); } });
        return li;
      }) : []));
      go(0);
    }

    const row = (label, buttons) => h('div', { class: 'scn-row' }, h('span', { text: label }), h('div', { class: 'opts' }, buttons));
    $('#lab-pick').replaceChildren(
      row('Spec', T.examples.map((ex, i) => h('button', { type: 'button', 'data-ex': i, text: ex.title, onclick: () => load({ ex: i, st: 0 }) }))),
      ...(C.scenarios.length ? [row('Play', Object.entries(C.printers).map(([pid, pr]) => h('button', { type: 'button', 'data-pid': pid, text: pr.name, onclick: () => load({ pid, sc: null }) })))] : []),
      ...C.groups.map((g) => row(g.name, C.scenarios.filter((sc) => sc.group === g.id).map((sc) => h('button', {
        type: 'button', class: 'chg-btn', 'data-sc': sc.id, text: sc.title, onclick: () => load({ pid: sc.printer, sc: sc.id }) })))));
    $('#lab-legend').replaceChildren(...kit.legend(true));
    $('#lab-prev').addEventListener('click', () => { setPlay(false); go(at - 1); });
    $('#lab-next').addEventListener('click', () => { setPlay(false); go(at + 1); });
    $('#lab-play').addEventListener('click', () => { if (playing) setPlay(false); else { if (at >= run.length - 1) go(0); setPlay(true); } });
    $('#lab-scrub').addEventListener('input', (e) => { setPlay(false); go(Number(e.target.value)); });
    $('#lab-speed').addEventListener('change', (e) => { speed = Number(e.target.value); if (playing) setPlay(true); });
    $('#lab-card').addEventListener('keydown', (e) => {
      if (!src.sc || e.target.closest('input, select, textarea')) return;
      if (e.key === 'ArrowRight') { e.preventDefault(); setPlay(false); go(at + 1); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); setPlay(false); go(at - 1); }
    });

    const rules = (root, list) => root.replaceChildren(...list.map((r) => specLinks(h('li', {}, h('span', { html: r.html + ' ' }),
      h('span', { class: 'note' }, r.links.flatMap((l, i) => [i ? ' · ' : '', h('a', { href: l.href, text: l.text })]))))));
    rules($('#topo-rules'), T.rules);
    if (C.scenarios.length) {
      $('#lab-matrix').replaceChildren(
        h('thead', {}, h('tr', {}, h('th', { text: 'Change' }), C.keys.map((k) => h('th', { class: 'c' }, h('code', { text: k.key }))))),
        h('tbody', {}, C.scenarios.map((sc) => {
          const res = total(frames(sc.printer, sc));
          const tr = h('tr', { class: 'clk', tabindex: 0, 'data-id': sc.id },
            h('td', { text: sc.title }),
            C.keys.map((k) => h('td', { class: 'c ' + SYM[res[k.key]][1], title: C.legend[res[k.key]], text: SYM[res[k.key]][0] })));
          const open = () => { load({ pid: sc.printer, sc: sc.id }); $('#lab-pick').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' }); };
          tr.addEventListener('click', open);
          tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); open(); } });
          return tr;
        })));
      $('#lab-matrix-legend').replaceChildren(...Object.entries(C.legend).flatMap(([k, t], i) =>
        [i ? ' · ' : '', h('span', { class: SYM[k][1], text: SYM[k][0] }), ' ' + t]), '. Select a row to play its change.');
      rules($('#chg-rules'), C.rules);
    } else for (const el of document.querySelectorAll('.lab-changes')) el.remove();
    load({ ex: 0, st: 0 });
  })();

  /* ---------------- error codes section ----------------
     Where codes travel, how one is built, and a tool that builds a code from its parts (or takes one typed in) and reads
     it as a client does. */
  D.errors && (function errorsSection() {
    const E = D.errors;
    $('#err-lede').textContent = E.lede;
    $('#err-travel').replaceChildren(
      h('thead', {}, h('tr', {}, ['', 'Field', 'What it says', 'On the wire', 'In the spec'].map((t) => h('th', { text: t })))),
      h('tbody', {}, E.travel.map((r) => h('tr', {}, h('td', { text: r.where }), h('td', {}, h('code', { text: r.field })), h('td', { text: r.says }),
        h('td', { class: 'ex', text: r.example }), h('td', {}, specLink(r.href, r.link))))));

    // The three layouts, filled with box 1's run-out: print_error 0x07018011, and the health item for its slot 5.
    (function drawing() {
      const X0 = 196, BW = 22, BH = 48;
      const rows = [
        { y: 26, label: 'Device condition', sub: 'print_error, err_code, error.code', parts: [
          { bits: 8, name: 'Module', val: '07', hint: 'filament boxes' }, { bits: 8, name: 'Unit', val: '01', hint: 'ams_id: box 1', names: true },
          { bits: 4, name: 'Level', val: '8', hint: 'warning' }, { bits: 12, name: 'Condition', val: '011', hint: 'ran out' }] },
        { y: 136, label: 'HMS item: attr', sub: 'hms[].attr', parts: [
          { bits: 8, name: 'Module', val: '07', hint: 'filament boxes' }, { bits: 8, name: 'Number', val: '01', hint: 'ams_id: box 1', names: true },
          { bits: 8, name: 'Part', val: '20', hint: 'the slot itself' }, { bits: 8, name: 'Slot', val: '05', hint: 'slot_id 5', names: true }] },
        { y: 246, label: 'HMS item: code', sub: 'hms[].code', parts: [
          { bits: 16, name: 'Level', val: '0002', hint: 'serious' }, { bits: 16, name: 'Message', val: '0001', hint: 'ran out' }] },
      ];
      const svg = s('svg', { viewBox: '0 0 960 352', role: 'img', 'aria-label': 'The bytes of a device condition and of an HMS item' });
      for (const r of rows) {
        svg.append(s('text', { class: 'rowl', x: 8, y: r.y + 22, text: r.label }), s('text', { class: 'rows', x: 8, y: r.y + 40, text: r.sub }));
        let x = X0, hi = 31;
        r.parts.forEach((pt, i) => {
          const w = pt.bits * BW, g = s('g', { class: 'eb' + (pt.names ? ' names' : '') });
          g.style.setProperty('--c', `var(${PART_HUES[i % PART_HUES.length]})`);
          g.append(s('rect', { x: x + 2, y: r.y, width: w - 4, height: BH, rx: 7 }),
            s('text', { class: 'nm', x: x + 12, y: r.y + 17, text: pt.name }),
            s('text', { class: 'vl', x: x + w / 2, y: r.y + 38, 'text-anchor': 'middle', text: pt.val }),
            s('text', { class: 'bt', x: x + 6, y: r.y + BH + 14, text: `${hi}–${hi - pt.bits + 1}` }),
            // A narrow field puts its meaning under its bit numbers.
            w < 120 ? s('text', { class: 'hint', x: x + 6, y: r.y + BH + 29, text: pt.hint })
              : s('text', { class: 'hint', x: x + w - 6, y: r.y + BH + 14, 'text-anchor': 'end', text: pt.hint }));
          svg.append(g);
          x += w; hi -= pt.bits;
        });
      }
      const lg = s('g', { class: 'eb names' });
      lg.style.setProperty('--c', 'var(--ink-3)');
      lg.append(s('rect', { x: X0 + 2, y: 322, width: 40, height: 18, rx: 4 }),
        s('text', { class: 'hint', x: X0 + 52, y: 335, text: 'names a box or a slot: set to 00 to find the catalogue entry, then filled into {box} and {slot}' }));
      svg.append(lg);
      $('#err-svg').replaceChildren(svg);
      $('#err-cap').textContent = 'Box 1 runs out during a print. print_error 0x07018011 (117538833) says so and names the box; the health item attr 0x07012005, code 0x00020001 names its slot 5 too. Every module is below 0x80, so bit 31 is always clear.';
    })();

    // The tool. st is the code being read: { kind: 'dev', v } or { kind: 'hms', attr, code }.
    let st = { kind: 'dev', v: 0x07018011 };
    const P2 = 2 ** 8, P3 = 2 ** 16, P4 = 2 ** 24;
    const boxOptions = (cur) => {
      const opts = [[0, '00 · box 0, or none'], ...[1, 2, 3, 4, 5, 6, 7].map((n) => [n, `${hex(n, 2).slice(2)} · box ${n}`]),
        [254, 'FE · tool 1’s spool holder'], [255, 'FF · tool 0’s spool holder']];
      if (!opts.some(([v]) => v === cur)) opts.push([cur, `${hex(cur, 2).slice(2)} · ${ERR.amsName(cur)}`]);
      return opts;
    };
    const select = (opts, cur, onChange, label) => {
      const el = h('select', { class: 'sel', 'aria-label': label }, opts.map(([v, t]) => h('option', { value: String(v), text: t })));
      el.value = String(cur);
      el.addEventListener('change', () => onChange(Number(el.value)));
      return el;
    };
    const hexInput = (cur, digits, onChange, label) => {
      const el = h('input', { type: 'text', class: 'dec-in', spellcheck: 'false', autocomplete: 'off', value: cur.toString(16).toUpperCase().padStart(digits, '0'), 'aria-label': label, maxlength: digits });
      el.addEventListener('change', () => { const v = parseInt(el.value, 16); if (Number.isFinite(v) && v < 16 ** digits) onChange(v); else el.value = cur.toString(16).toUpperCase().padStart(digits, '0'); });
      return el;
    };
    function build() {
      const kinds = h('div', { class: 'seg', role: 'group', 'aria-label': 'Kind of code' });
      segmented(kinds, [['dev', 'Device condition'], ['hms', 'HMS item']], st.kind, (k) => {
        if (k === st.kind) return;
        st = k === 'dev' ? { kind: 'dev', v: 0x07018011 } : { kind: 'hms', attr: 0x07012005, code: 0x00020001 };
        render();
      });
      const mods = (cur) => { const o = (E.modules || []).map((m) => [m.id, `${hex(m.id, 2).slice(2)} · ${m.name}`]); if (!o.some(([v]) => v === cur)) o.push([cur, `${hex(cur, 2).slice(2)} · not one of Bambu’s`]); return o; };
      const rows = [];
      const raw = [];
      if (st.kind === 'dev') {
        const f = { m: field(st.v, 24, 31), u: field(st.v, 16, 23), l: field(st.v, 12, 15), c: field(st.v, 0, 11) };
        const set = (k) => (v) => { f[k] = v; st.v = f.m * P4 + f.u * P3 + f.l * 2 ** 12 + f.c; render(); };
        const lv = (E.levels || []).map((l) => [l.v, `${hex(l.v).slice(2)} · ${l.name}`]);
        if (!lv.some(([v]) => v === f.l)) lv.push([f.l, `${hex(f.l).slice(2)} · not a level OPCP defines`]);
        rows.push(['Module', select(mods(f.m), f.m, set('m'), 'Module')], ['Unit', select(boxOptions(f.u), f.u, set('u'), 'Unit: the ams_id')],
          ['Level', select(lv, f.l, set('l'), 'Level')], ['Condition', hexInput(f.c, 3, set('c'), 'Condition, three hex digits')]);
        raw.push(['print_error', st.v, (v) => { st.v = v; }]);
      } else {
        const f = { m: field(st.attr, 24, 31), n: field(st.attr, 16, 23), p: field(st.attr, 8, 15), sl: field(st.attr, 0, 7), l: field(st.code, 16, 31), g: field(st.code, 0, 15) };
        const set = (k) => (v) => { f[k] = v; st.attr = f.m * P4 + f.n * P3 + f.p * P2 + f.sl; st.code = f.l * P3 + f.g; render(); };
        const lv = (E.hmsLevels || []).map((l) => [l.v, `${l.v} · ${l.name}`]);
        if (!lv.some(([v]) => v === f.l)) lv.push([f.l, `${f.l} · not a level OPCP defines`]);
        const slots = Array.from({ length: 64 }, (_, i) => [i, `${hex(i, 2).slice(2)} · slot_id ${i}${i ? '' : ', or none'}`]);
        if (f.sl > 63) slots.push([f.sl, `${hex(f.sl, 2).slice(2)} · beyond slot_id 63`]);
        rows.push(['Module', select(mods(f.m), f.m, set('m'), 'Module')], ['Number', select(boxOptions(f.n), f.n, set('n'), 'Number: the ams_id')],
          ['Part', hexInput(f.p, 2, set('p'), 'Part, two hex digits')], ['Slot', select(slots, f.sl, set('sl'), 'Slot: the slot_id')],
          ['Level', select(lv, f.l, set('l'), 'Level')], ['Message', hexInput(f.g, 4, set('g'), 'Message, four hex digits')]);
        raw.push(['attr', st.attr, (v) => { st.attr = v; }], ['code', st.code, (v) => { st.code = v; }]);
      }
      // A value typed in decodes at once; the parts above follow when the field is left.
      const rawEls = raw.map(([name, v, put]) => {
        const el = h('input', { type: 'text', class: 'dec-in', spellcheck: 'false', autocomplete: 'off', value: String(v), placeholder: 'decimal or 0x hex', 'aria-label': `${name}, decimal or hex` });
        el.addEventListener('input', () => { const x = parseValue(el.value); if (x != null) { put(x); paintRead(); } });
        el.addEventListener('change', () => render());
        return h('label', { class: 'err-raw' }, h('code', { text: name }), el, h('span', { class: 'note', text: hex(v < 0 ? 0 : v, 8) }));
      });
      $('#err-build').replaceChildren(h('h4', { text: 'Build it from its parts' }), kinds,
        h('div', { class: 'err-ctl' }, rows.flatMap(([k, el]) => [h('span', { text: k }), el])),
        h('h4', { text: 'Or type the number' }), ...rawEls,
        h('p', { class: 'note', text: st.kind === 'dev' ? 'The unit byte holds the ams_id of the box or spool holder the condition concerns, and 00 when it concerns none.' : 'The number byte holds the ams_id, and the slot byte the slot_id, of what the item concerns; 00 when it concerns none.' }));
    }
    function paintRead() {
      const e = st.kind === 'dev' ? ERR.device(st.v) : ERR.item(st.attr, st.code);
      $('#err-read').replaceChildren(h('h4', { text: 'Read it as a client does' }), ERR.read(e, false));
      for (const b of $('#err-pick').querySelectorAll('button[data-preset]')) {
        const pr = E.presets[Number(b.dataset.preset)];
        b.setAttribute('aria-pressed', String(pr.kind === st.kind && (pr.kind === 'dev' ? pr.v === st.v : pr.attr === st.attr && pr.code === st.code)));
      }
    }
    function render() { build(); paintRead(); }
    const load = (pr) => { st = pr.kind === 'dev' ? { kind: 'dev', v: pr.v } : { kind: 'hms', attr: pr.attr, code: pr.code }; render(); };
    const row = (label, kids) => h('div', { class: 'scn-row' }, h('span', { text: label }), h('div', { class: 'opts' }, kids));
    const labBtn = (id, text) => h('button', { type: 'button', text, onclick: () => {
      const b = document.querySelector(`#lab-pick [data-sc="${id}"]`);
      if (b) { b.click(); $('#lab-pick').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' }); }
    } });
    $('#err-pick').replaceChildren(
      row('Try', E.presets.map((pr, i) => h('button', { type: 'button', 'data-preset': i, text: pr.label, onclick: () => load(pr) }))),
      ...((D.changes && D.changes.scenarios || []).some((sc) => sc.group === 'errors')
        ? [row('In the Lab', D.changes.scenarios.filter((sc) => sc.group === 'errors').map((sc) => labBtn(sc.id, sc.title)))] : []));
    render();

    // Levels, modules, the catalogue and the rules.
    $('#err-levels').replaceChildren(
      h('thead', {}, h('tr', {}, ['Where', 'Value', 'Level', 'From'].map((t) => h('th', { text: t })))),
      h('tbody', {}, [
        ...E.levels.map((l, i) => h('tr', {}, h('td', { text: i ? '' : 'Device condition, bits 15–12' }), h('td', {}, h('code', { text: hex(l.v).slice(2) })),
          h('td', {}, l.name, l.note ? h('div', { class: 'note', text: l.note }) : null), h('td', { text: l.from }))),
        ...E.hmsLevels.map((l, i) => h('tr', {}, h('td', { text: i ? '' : 'HMS code, bits 31–16' }), h('td', {}, h('code', { text: String(l.v) })),
          h('td', {}, l.name, l.note ? h('div', { class: 'note', text: l.note }) : null), h('td', { text: 'Bambu' }))),
      ]));
    $('#err-modules').replaceChildren(
      h('thead', {}, h('tr', {}, ['Module', 'Part of the printer', 'What Bambu files there'].map((t) => h('th', { text: t })))),
      h('tbody', {}, E.modules.map((m) => h('tr', {}, h('td', {}, h('code', { text: hex(m.id, 2).slice(2) })), h('td', { text: m.name }), h('td', { text: m.covers })))));
    const C = D.catalogue, devs = C.data.device_error.en, items = C.data.device_hms.en;
    $('#err-cat-note').replaceChildren(h('code', { text: 'catalogs/hms_en_opcp.json' }),
      `, version ${C.ver}, in Bambu’s file format: ${devs.length} device conditions under data.device_error and ${items.length} health items under data.device_hms. Select an entry to read it in the tool above, with box 1 and slot 5 filled in.`);
    const ph = (text) => String(text).split(/(\{\w+\})/).map((t) => (/^\{\w+\}$/.test(t) ? h('span', { class: 'ph', text: t }) : t));
    const catRow = (kind, en) => {
      const k = parseInt(en.ecode.slice(0, 8), 16), names = en.intro.match(/\{\w+\}/g) || [];
      const pr = kind === 'dev'
        ? { kind, v: k + (names.includes('{box}') ? 0x10000 : 0) }
        : { kind, attr: k + (names.includes('{box}') ? 0x10000 : 0) + (names.includes('{slot}') ? 5 : 0), code: parseInt(en.ecode.slice(8), 16) };
      const lvl = kind === 'dev' ? (E.levels.find((l) => l.v === field(k, 12, 15)) || {}).name : (E.hmsLevels.find((l) => l.v === field(pr.code, 16, 31)) || {}).name;
      const go = () => { load(pr); $('#err-pick').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' }); };
      const tr = h('tr', { tabindex: 0, onclick: go }, h('td', { text: kind === 'dev' ? 'print_error' : 'hms' }), h('td', { class: 'mono', text: en.ecode }),
        h('td', { text: lvl || '' }), h('td', {}, h('div', { class: 'err-text' }, ph(en.intro))));
      tr.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); go(); } });
      return tr;
    };
    $('#err-cat').replaceChildren(
      h('thead', {}, h('tr', {}, ['Kind', 'ecode', 'Level', 'intro'].map((t) => h('th', { text: t })))),
      h('tbody', {}, [...devs.map((en) => catRow('dev', en)), ...items.map((en) => catRow('hms', en))]));
    $('#err-rules').replaceChildren(...E.rules.map((r) => h('li', {}, h('span', { html: r.html }), ' ', specLink(r.href, r.link))));
  })();

  /* ---------------- command and route catalog ---------------- */
  D.commands && (function commands() {
    const C = D.commands;
    $('#cmd-lede').textContent = C.lede;
    // MQTT commands come from the specification's command summary; routes and frames carry their own channel.
    const items = [...C.items.map((c) => ({ ...c, channel: 'MQTT' })), ...((D.routes && D.routes.items) || [])];
    const key = (c) => c.channel + ' ' + c.name;
    const CHANNELS = ['MQTT', 'HTTP', 'RTSP'].filter((ch) => items.some((c) => c.channel === ch));
    let q = '', channel = 'all', group = 'all', level = 'all', open = null;
    const groupsFor = (ch) => [...new Set(items.filter((c) => ch === 'all' || c.channel === ch).map((c) => c.group))];
    function render() {
      const list = items.filter((c) => (channel === 'all' || c.channel === channel) && (group === 'all' || c.group === group)
        && (level === 'all' || (c.level || 'out') === level)
        && (!q || (c.name + ' ' + c.purpose + ' ' + (c.gate || '')).toLowerCase().includes(q)));
      $('#cmd-count').textContent = `${list.length} of ${items.length}`;
      const tb = h('tbody');
      for (const c of list) {
        const k = key(c);
        const tr = h('tr', { class: 'clk', tabindex: 0, 'aria-expanded': String(open === k) },
          h('td', { class: 'name', text: c.name }), h('td', { text: c.purpose }),
          h('td', {}, h('span', { class: 'chip', 'data-ch': c.channel, text: c.channel }), c.where ? h('span', { class: 'note', text: ' ' + c.where }) : null),
          h('td', { class: 'c', title: c.levelName, text: c.level || '—' }),
          h('td', {}, h('span', { class: 'tag', text: c.group })));
        const toggle = () => { open = open === k ? null : k; render(); };
        tr.addEventListener('click', toggle);
        tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') toggle(); });
        tb.append(tr);
        if (open === k) {
          tb.append(h('tr', { class: 'exp' }, h('td', { colspan: 5 }, ...commandDetail(c))));
        }
      }
      $('#cmd-table').replaceChildren(
        h('thead', {}, h('tr', {}, ['Command or route', 'Purpose', 'Channel', 'Level', 'Group'].map((t) => h('th', { text: t })))), tb);
    }
    const drawGroups = () => segmented($('#cmd-filter'), [['all', 'All groups'], ...groupsFor(channel).map((g) => [g, g])], group, (v) => { group = v; render(); });
    segmented($('#cmd-channel'), [['all', 'All channels'], ...CHANNELS.map((ch) => [ch, ch])], channel, (v) => {
      channel = v;
      if (!groupsFor(v).includes(group)) group = 'all';
      drawGroups(); render();
    });
    segmented($('#cmd-level'), [['all', 'All levels'], ...['1', '2', '3', '4', '5', '6'].map((n) => [n, n]), ['out', 'Outside']], level, (v) => { level = v; render(); });
    drawGroups();
    $('#cmd-q').addEventListener('input', (e) => { q = e.target.value.trim().toLowerCase(); render(); });
    render();
  })();

  /* ---------------- checklist ---------------- */
  D.checklist && (function checklist() {
    const KEY = 'opcp-explorer-checklist';
    let done = {};
    try { done = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { done = {}; }
    const save = () => { try { localStorage.setItem(KEY, JSON.stringify(done)); } catch (e) { /* storage unavailable */ } };
    function render() {
      $('#levels').replaceChildren(...D.checklist.map((lv) => {
        const n = lv.items.filter((it) => done[it.id]).length;
        return h('div', { class: 'card level' },
          h('h3', {}, lv.title, h('small', { text: `${n} / ${lv.items.length}` })),
          h('div', { class: 'meter' }, h('i', { style: `width:${(100 * n) / lv.items.length}%` })),
          h('p', { text: lv.blurb }),
          h('ul', {}, lv.items.map((it) => h('li', {}, h('label', {},
            h('input', { type: 'checkbox', id: 'chk-' + it.id, checked: !!done[it.id], onchange: (e) => { done[it.id] = e.target.checked; save(); render(); } }),
            h('span', { html: it.text }))))));
      }));
    }
    render();
  })();

  /* ---------------- extensions ----------------
     One printer with two extensions. The reader chooses which of them the client knows, and each message shows whose
     every line is and whether that client reads it. */
  D.extensions && (function extensions() {
    const X = D.extensions;
    const known = new Set(X.list.filter((x) => x.known).map((x) => x.name));
    const HUES = ['--ch-ssdp', '--ch-ws'];
    const hue = Object.fromEntries(X.list.map((x, i) => [x.name, `var(${HUES[i % HUES.length]})`]));
    const tinted = (el, name) => { el.style.setProperty('--c', hue[name]); return el; };
    $('#ext-lede').textContent = X.lede;
    $('#ext-note').textContent = X.note;

    // The message as lines of JSON, each with the extension it belongs to, if any. An object that holds no extension
    // and fits stays on one line.
    const spaced = (v) => JSON.stringify(v, null, 1).replace(/\n\s*/g, ' ');
    function lines(value, key, indent, owner, end, out) {
      const lead = '  '.repeat(indent) + (key === null ? '' : JSON.stringify(key) + ': ');
      const own = key === 'extension' ? value.name : owner;
      const text = spaced(value);
      if (typeof value !== 'object' || value === null || (!/"extensions?":/.test(text) && key !== 'extension' && lead.length + text.length <= 52)) {
        out.push([lead + (text === '{ }' ? '{}' : text) + end, own]);
        return out;
      }
      out.push([lead + '{', own]);
      const entries = Object.entries(value);
      entries.forEach(([k, v], i) => lines(v, k, indent + 1, key === 'extensions' ? k : own, i < entries.length - 1 ? ',' : '', out));
      out.push(['  '.repeat(indent) + '}' + end, own]);
      return out;
    }

    const cards = X.messages.map((m) => {
      const rows = lines(m.payload, null, 0, null, '', []).map(([text, owner], i, all) => {
        const el = h('span', { class: 'ext-line' + (owner ? ' own' : ''), html: hlJSON(text) });
        if (owner) {
          tinted(el, owner);
          if (!i || all[i - 1][1] !== owner) el.append(h('span', { class: 'ext-skip', text: 'ignored' }));
        }
        return { el, owner };
      });
      const off = m.off && h('p', { class: 'ext-off', text: m.off });
      const card = h('div', { class: 'card ext-msg' }, h('h4', { text: m.title }), h('p', { class: 'note', text: m.sub }),
        off, h('pre', { class: 'code', tabindex: 0, 'aria-label': m.title }, rows.map((r) => r.el)));
      return { m, card, off, rows };
    });
    $('#ext-msgs').replaceChildren(...cards.map((c) => c.card));

    const shows = h('ul', { class: 'ext-shows', 'aria-live': 'polite' });
    $('#ext-side').replaceChildren(
      h('div', { class: 'grp' }, h('h4', { text: 'The client knows' }), X.list.map((x) => {
        const box = h('input', { type: 'checkbox', onchange: () => { known[box.checked ? 'add' : 'delete'](x.name); paint(); } });
        box.checked = known.has(x.name);
        return tinted(h('label', { class: 'ext-pick' }, box, h('span', {}, h('code', { class: 'nolink', text: x.name }), ' ', x.from)), x.name);
      })),
      h('div', { class: 'grp' }, h('h4', { text: 'So it can show' }), shows),
      D.flows['use-an-extension'] ? h('button', { class: 'btn primary', type: 'button', text: `Play “${D.flows['use-an-extension'].title}”`, onclick: () => playFlow('use-an-extension') }) : null);

    function paint() {
      for (const { m, card, off, rows } of cards) {
        for (const r of rows) if (r.owner) r.el.classList.toggle('skip', !known.has(r.owner));
        if (off) off.hidden = known.has(m.needs);
        card.classList.toggle('off', !!m.needs && !known.has(m.needs));
      }
      shows.replaceChildren(...X.always.map((t) => h('li', { text: t })),
        ...X.list.filter((x) => known.has(x.name)).flatMap((x) => x.shows.map((t) => tinted(h('li', { class: 'own', text: t }), x.name))));
    }
    paint();

    $('#ext-where').replaceChildren(
      h('thead', {}, h('tr', {}, X.where.cols.map((c) => h('th', { text: c })))),
      h('tbody', {}, X.where.rows.map((r) => h('tr', {}, r.map((c) => h('td', { html: c }))))));
    $('#ext-rules').replaceChildren(...X.rules.map((r) => h('li', {}, h('span', { html: r.html }), ' ', specLink(r.href, r.link))));
  })();

  /* ---------------- explanations ----------------
     Every field, command, route and glossary term the page names can be clicked for its full explanation. Code spans
     are matched whole; prose is matched for identifiers (a dot or an underscore in them) and for the glossary's
     terms of two words or more, once per paragraph. Content drawn later, such as a step of a flow, is linked as it
     appears. An explanation can lead to another, with a way back. */
  (function docs() {
    const fields = (D.fields && D.fields.items) || [], commands = (D.commands && D.commands.items) || [];
    const routes = (D.routes && D.routes.items) || [], terms = (D.glossary && D.glossary.items) || [];
    const exact = new Map(), loose = new Map();      // exact: full names; loose: short names, used only when unique
    const SHORT_NAMES = new Set(['hnow', 'snow', 'star', 'spre']);
    const put = (map, key, entry) => { if (!key) return; map.set(key, map.has(key) && map.get(key) !== entry ? null : entry); };
    for (const it of commands) {
      const e = { kind: 'command', title: it.name, item: it };
      put(exact, it.name, e); put(loose, it.name.split('.').slice(1).join('.'), e);
    }
    for (const it of routes) put(exact, it.name, { kind: 'route', title: it.name, item: it });
    for (const it of fields) {
      const e = { kind: 'field', title: it.names.length > 1 ? it.names.join(', ') : it.name, item: it };
      for (const n of [...it.names, ...it.alias]) {
        if (!exact.has(n)) put(exact, n, e);
        // A tail is a short name only when it holds a dot or an underscore, or is one of the protocol's own short
        // slot and nozzle names: a bare word such as message or timelapse is too common to link.
        const parts = n.split('.');
        for (let i = 1; i < parts.length; i++) {
          const tail = parts.slice(i).join('.');
          if (/[._]/.test(tail) || SHORT_NAMES.has(tail)) put(loose, tail, e);
        }
      }
      // A field's named values, such as gcode_state's IDLE, lead to the field.
      if (it.values) for (const row of it.values.rows) {
        const v = row[0].replace(/<[^>]+>/g, '');
        if (/^[A-Z][A-Z_]{2,}$/.test(v)) put(loose, v, { ...e, value: v });
      }
    }
    const termOf = new Map();
    for (const it of terms) {
      const e = { kind: 'term', title: it.term, item: it };
      for (const k of it.keys) { termOf.set(k.toLowerCase(), e); if (!exact.has(k)) put(loose, k, e); }
    }
    const resolve = (raw) => {
      let k = String(raw).trim().replace(/^["'`]|["'`]$/g, '').replace(/[.,;:]+$/, '').replace(/\(\)$/, '');
      if (!k) return null;
      const tries = [k, k.replace(/\[\d+\]/g, '[]'), k.split(/\s+/)[0], k.replace(/^print\./, '')];
      for (const x of tries) {
        if (exact.get(x)) return exact.get(x);
        if (loose.get(x)) return loose.get(x);
      }
      return null;
    };
    // Glossary terms of two words or more, longest first, matched in prose.
    const phrases = terms.flatMap((it) => it.keys.filter((k) => /\s/.test(k) && /^[a-z][a-z ]+$/.test(k)));
    phrases.sort((a, b) => b.length - a.length);
    const phraseRe = phrases.length ? new RegExp(`\\b(${phrases.map((p) => p.replace(/\s+/g, '\\s+')).join('|')})\\b`, 'gi') : null;
    const identRe = /[A-Za-z_][A-Za-z0-9_]*(?:\[\])?(?:\.[A-Za-z_][A-Za-z0-9_*]*(?:\[\])?)+|\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b|\b(?:hnow|snow|star|spre|gcode_state)\b/g;
    const SKIP = 'a, button, pre, svg, select, option, input, textarea, script, style, h1, h2, h3, [role="button"], tr.clk, .doc-link, .doc-pop-head, .bar, .route, .scn, .seg, .chg-steps, .nolink';

    function link(el, entry) {
      el.classList.add('doc-link');
      el.setAttribute('role', 'button');
      el.tabIndex = 0;
      el.dataset.doc = entry.kind + ':' + entry.title + (entry.value ? ':' + entry.value : '');
      el.title = 'Explain ' + entry.title.split(', ')[0];
      docOf.set(el, entry);
    }
    const docOf = new WeakMap(), seenText = new WeakSet();
    function linkCode(root) {
      for (const c of root.querySelectorAll('code')) {
        if (docOf.has(c) || c.closest(SKIP)) continue;
        const e = resolve(c.textContent);
        if (e) link(c, e);
      }
    }
    function linkText(root) {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
        acceptNode: (n) => (!n.nodeValue.trim() || seenText.has(n) || !n.parentElement || n.parentElement.closest(SKIP + ', code')
          ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
      const nodes = [];
      while (walker.nextNode()) nodes.push(walker.currentNode);
      for (const n of nodes) {
        seenText.add(n);
        const text = n.nodeValue, hits = [];
        for (const m of text.matchAll(identRe)) { const e = resolve(m[0]); if (e) hits.push([m.index, m[0], e]); }
        if (phraseRe) {
          const block = n.parentElement.closest('p, li, dd, td, .say, div') || n.parentElement;
          const used = usedIn.get(block) || new Set();
          for (const m of text.matchAll(phraseRe)) {
            const e = termOf.get(m[0].toLowerCase().replace(/\s+/g, ' '));
            if (!e || used.has(e.title) || hits.some(([i, s]) => m.index < i + s.length && i < m.index + m[0].length)) continue;
            used.add(e.title); hits.push([m.index, m[0], e]);
          }
          usedIn.set(block, used);
        }
        if (!hits.length) continue;
        hits.sort((a, b) => a[0] - b[0]);
        const frag = document.createDocumentFragment();
        let at = 0;
        for (const [i, s, e] of hits) {
          if (i < at) continue;
          if (i > at) frag.append(text.slice(at, i));
          const span = h('span', { text: s });
          link(span, e); frag.append(span); at = i + s.length;
        }
        if (at < text.length) frag.append(text.slice(at));
        for (const c of frag.childNodes) if (c.nodeType === 3) seenText.add(c);
        n.replaceWith(frag);
      }
    }
    const usedIn = new WeakMap();
    const linkAll = (root) => { linkCode(root); linkText(root); };

    // ---- the popup ----
    const pop = h('div', { class: 'doc-pop', role: 'dialog', 'aria-modal': 'false', 'aria-labelledby': 'doc-title', tabindex: -1, hidden: true });
    document.body.append(pop);
    let trail = [], anchor = null;
    const KIND = { field: 'Status field', command: 'Command', route: 'HTTP route', term: 'Term' };
    const plainName = (e) => e.title.split(', ')[0];
    function related(e) {
      const out = [];
      if (e.kind !== 'term') {
        const names = e.kind === 'field' ? [...e.item.names, ...e.item.alias] : [e.item.name];
        for (const n of names) { const t = termOf.get(n.toLowerCase()); if (t && !out.includes(t)) out.push(t); }
      } else for (const k of e.item.keys) { const x = exact.get(k); if (x && x !== e && !out.includes(x)) out.push(x); }
      return out;
    }
    function body(e) {
      const it = e.item, kids = [];
      if (e.kind === 'field') {
        if (e.value) kids.push(h('p', { class: 'doc-say' }, h('code', { text: e.value }), ' is one of the values of ', h('code', { text: it.name }), '.'));
        kids.push(fieldDetail(it));
      } else if (e.kind === 'command' || e.kind === 'route') {
        kids.push(h('p', { class: 'doc-say', text: it.purpose + '.' }), ...commandDetail(it));
      } else {
        kids.push(h('p', { class: 'doc-say', html: it.html }),
          specLinks(h('p', { class: 'note' }, 'From the ', h('a', { href: D.glossary.anchor, text: 'glossary' }), ' of the specification.')));
      }
      const rel = related(e);
      if (rel.length) kids.push(h('div', { class: 'doc-rel' }, h('h4', { text: 'See also' }),
        h('p', {}, rel.flatMap((r, i) => [i ? ', ' : '', (() => { const c = h('code', { text: plainName(r) }); link(c, r); return c; })()]))));
      const where = e.kind === 'field' ? ['#fields', '#fld-q', it.name, 'Show it in the field list'] : e.kind !== 'term' ? ['#commands', '#cmd-q', it.name, 'Show it in the command list'] : null;
      if (where && document.querySelector(where[0])) kids.push(h('div', { class: 'doc-actions' }, h('button', { class: 'btn', type: 'button', text: where[3], onclick: () => {
        const q = document.querySelector(where[1]); q.value = where[2]; q.dispatchEvent(new Event('input', { bubbles: true }));
        close(false); document.querySelector(where[0]).scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
      } })));
      return kids.map((k) => (k && k.nodeType ? specLinks(k) : k));
    }
    function show() {
      const e = trail[trail.length - 1];
      pop.replaceChildren(
        h('div', { class: 'doc-pop-head' },
          trail.length > 1 ? h('button', { class: 'btn icon doc-back', type: 'button', 'aria-label': 'Back to ' + plainName(trail[trail.length - 2]), title: 'Back', text: '‹', onclick: () => { trail.pop(); show(); } }) : null,
          h('div', { class: 'doc-name' }, h('span', { class: 'doc-kind', text: KIND[e.kind] }),
            h('h3', { id: 'doc-title', class: e.kind === 'term' ? '' : 'mono', text: e.title })),
          h('button', { class: 'btn icon doc-close', type: 'button', 'aria-label': 'Close', text: '×', onclick: () => close(true) })),
        h('div', { class: 'doc-body' }, body(e)));
      linkAll(pop.querySelector('.doc-body'));
      // A name that leads back to the explanation open now is left as plain code.
      for (const el of pop.querySelectorAll('.doc-body .doc-link')) if (docOf.get(el).item === e.item) {
        el.classList.remove('doc-link'); el.removeAttribute('role'); el.removeAttribute('tabindex'); el.removeAttribute('title'); docOf.delete(el);
      }
      pop.querySelector('.doc-body').scrollTop = 0;
      place();
      pop.focus({ preventScroll: true });
    }
    function place() {
      const narrow = window.innerWidth < 640;
      pop.classList.toggle('sheet', narrow);
      if (narrow || !anchor) { pop.style.left = pop.style.top = ''; return; }
      const r = anchor.getBoundingClientRect(), w = pop.offsetWidth, hgt = pop.offsetHeight, vw = window.innerWidth, vh = window.innerHeight;
      const left = Math.max(12, Math.min(r.left, vw - w - 12));
      const below = r.bottom + 8, above = r.top - hgt - 8;
      const top = below + hgt <= vh - 12 || above < 64 ? Math.min(below, Math.max(64, vh - hgt - 12)) : above;
      pop.style.left = left + window.scrollX + 'px';
      pop.style.top = top + window.scrollY + 'px';
    }
    function open(el) {
      anchor = el; trail = [docOf.get(el)];
      pop.hidden = false; show();
    }
    function close(refocus) {
      if (pop.hidden) return;
      pop.hidden = true; trail = [];
      if (refocus && anchor && document.contains(anchor)) anchor.focus({ preventScroll: true });
    }
    // Capture, so a link inside a clickable row opens the explanation instead of the row.
    document.addEventListener('click', (ev) => {
      const el = ev.target.closest('.doc-link');
      if (el && docOf.has(el)) {
        ev.preventDefault(); ev.stopPropagation();
        if (pop.contains(el)) { trail.push(docOf.get(el)); show(); } else open(el);
        return;
      }
      if (!pop.hidden && !pop.contains(ev.target)) close(false);
    }, true);
    document.addEventListener('keydown', (ev) => {
      const el = ev.target.closest && ev.target.closest('.doc-link');
      if (el && docOf.has(el) && (ev.key === 'Enter' || ev.key === ' ')) {
        ev.preventDefault(); ev.stopPropagation();
        if (pop.contains(el)) { trail.push(docOf.get(el)); show(); } else open(el);
      } else if (ev.key === 'Escape' && !pop.hidden) { ev.preventDefault(); close(true); }
    }, true);
    window.addEventListener('resize', () => { if (!pop.hidden) place(); });

    linkAll($('main'));
    // Link what the page draws later, as it appears.
    let pending = new Set(), tick = 0;
    new MutationObserver((list) => {
      for (const m of list) for (const n of m.addedNodes) if (n.nodeType === 1 && !n.classList.contains('doc-link')) pending.add(n);
      if (!tick && pending.size) tick = requestAnimationFrame(() => {
        tick = 0;
        const roots = [...pending].filter((n) => document.contains(n)); pending = new Set();
        for (const r of roots) linkAll(r);
      });
    }).observe($('main'), { childList: true, subtree: true });
  })();
})();
