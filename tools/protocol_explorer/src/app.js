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

  /* ---------------- header ---------------- */
  $('#ver').textContent = D.version;
  $('#lede').textContent = D.lede;
  $('#facts').replaceChildren(...D.facts.map(([k, v]) => h('div', {}, h('dt', { text: k }), h('dd', { text: v }))));
  $('#foot').innerHTML = D.footer;

  for (const sec of document.querySelectorAll('section.panel')) {
    if (!D[sec.id] && !(sec.id === 'flows' || sec.id === 'map')) sec.remove();
  }
  const sections = [...document.querySelectorAll('section.panel')];
  const nav = $('#nav');
  nav.replaceChildren(...sections.map((sec) => h('a', { href: '#' + sec.id, text: sec.dataset.nav })));
  // Highlight the section whose top has most recently passed under the bar.
  let navTick = 0;
  const markNav = () => {
    navTick = 0;
    let current = null;
    for (const sec of sections) if (sec.getBoundingClientRect().top <= 140) current = sec.id;
    for (const a of nav.children) {
      const on = a.getAttribute('href') === '#' + current;
      if ((a.getAttribute('aria-current') === 'true') !== on) {
        a.setAttribute('aria-current', String(on));
        if (on && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = a.offsetLeft - nav.offsetLeft - 40;
      }
    }
  };
  window.addEventListener('scroll', () => { if (!navTick) navTick = requestAnimationFrame(markNav); }, { passive: true });
  markNav();

  /* ---------------- map ---------------- */
  let playFlow = () => {};
  (function map() {
    const NODES = {
      slicer: { x: 40, y: 232, w: 190, h: 96 },
      printer: { x: 730, y: 232, w: 190, h: 96 },
      cloud: { x: 385, y: 30, w: 190, h: 84 },
      firmware: { x: 790, y: 380, w: 130, h: 44, sub: true },
    };
    const GEO = {
      ssdp: { d: 'M230 252 H730', lx: 480, ly: 246, heads: [[730, 252, 0], [230, 252, 180]], dash: '6 5' },
      http: { d: 'M230 282 H730', lx: 480, ly: 276, heads: [[730, 282, 0]] },
      mqtt: { d: 'M230 312 H730', lx: 480, ly: 306, heads: [[730, 312, 0], [230, 312, 180]] },
      rest: { d: 'M100 232 V52 H385', lx: 243, ly: 46, heads: [[385, 52, 0]] },
      relay: { d: 'M160 232 V92 H385', lx: 273, ly: 86, heads: [[385, 92, 0], [160, 232, 90]] },
      connector: { d: 'M825 232 V72 H575', lx: 702, ly: 66, heads: [[575, 72, 180], [825, 232, 90]] },
      webrtc: { d: 'M135 328 C135 448 745 448 745 328', lx: 440, ly: 438, heads: [[135, 328, -90], [745, 328, -90]], dash: '2 5' },
      klipper: { d: 'M855 328 V380', lx: 846, ly: 359, anchor: 'end', heads: [[855, 380, 90], [855, 328, -90]], dash: '3 3' },
    };
    const svg = s('svg', { viewBox: '0 0 960 452', role: 'img', 'aria-label': D.mapCaption });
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

    let mode = 'all', current = 'mqtt';
    function paint() {
      for (const link of D.links) {
        const node = linkEls[link.id];
        if (!node) continue;
        node.classList.toggle('dim', mode !== 'all' && link.mode !== mode && link.mode !== 'both');
        node.classList.toggle('on', link.id === current);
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
    segmented($('#map-mode'), [['all', 'All links'], ['lan', 'LAN'], ['cloud', 'Cloud']], mode, (v) => {
      mode = v;
      const cur = D.links.find((l) => l.id === current);
      if (v !== 'all' && cur.mode !== v && cur.mode !== 'both') select(D.links.find((l) => l.mode === v).id); else paint();
    });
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
    const ORDER = ['user', 'slicer', 'cloud', 'printer', 'firmware'];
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
    let mode = 'lan', msg = 0, sel = 'json', focus = null;
    const enc = new TextEncoder();
    const hex = (b) => b.toString(16).padStart(2, '0');

    function packet() {
      const m = A.messages[msg];
      const topic = `device/${A.paths[mode].deviceId || A.deviceId}/${m.dir}`;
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
      const layers = A.paths[mode].layers;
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
    segmented($('#ana-mode'), Object.entries(A.paths).map(([k, v]) => [k, v.name]), mode, (v) => { mode = v; if (!A.paths[mode].layers.some((l) => l.id === sel)) sel = 'json'; render(); });
    const pickMsg = $('#ana-msg');
    pickMsg.replaceChildren(...A.messages.map((m, i) => h('option', { value: i, text: m.label })));
    pickMsg.addEventListener('change', () => { msg = +pickMsg.value; focus = null; render(); });
    render();
  })();

  /* ---------------- status sync lab ---------------- */
  D.sync && (function sync() {
    const S = D.sync;
    $('#sync-lede').textContent = S.lede;
    let printer = {}, mirror = null, dropNext = false, seq = 0, log = [];
    const flashP = new Set(), flashM = new Set();
    const init = () => { printer = {}; for (const f of S.fields) printer[f.key] = f.init; mirror = null; dropNext = false; log = []; seq = S.seqStart || 0; flashP.clear(); flashM.clear(); };
    const fmt = (v) => (typeof v === 'string' ? `"${v}"` : String(v));

    function send(kind, body, lost) { log.push({ kind, body, lost }); }
    function report(keys, full) {
      const body = Object.assign({ command: 'push_status' }, full ? S.fullMark : S.diffMark);
      for (const k of keys) body[k] = printer[k];
      body.sequence_id = String(++seq);
      const lost = !full && dropNext;
      send('down', { print: body }, lost);
      if (lost) { dropNext = false; return; }
      if (mirror == null) { if (!full) return; mirror = {}; }
      for (const k of keys) { mirror[k] = printer[k]; flashM.add(k); }
    }
    function pushall() {
      send('up', S.pushall);
      report(S.fields.map((f) => f.key), true);
    }
    function act(a) {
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
    function render() {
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
          : h('div', { class: 'lab-status ok', text: S.text.ok });
      $('#lab').replaceChildren(
        h('div', { class: 'card lab-col' },
          h('h3', {}, 'Printer', h('small', { text: 'source of truth' })),
          stateBox(printer, flashP),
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
          stateBox(mirror, flashM, printer), status,
          h('p', { class: 'note', text: S.text.slicerNote })));
      const box = $('#lab .wirelog');
      box.scrollTop = box.scrollHeight;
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
      for (const n of M.nodes) {
        svg.append(s('g', { class: 'sm-state' + (n.id === cur ? ' cur' : '') },
          s('rect', { x: n.x - NW / 2, y: n.y - NH / 2, width: NW, height: NH, rx: 22 }),
          s('text', { x: n.x, y: n.y + 5, 'text-anchor': 'middle', text: n.id })));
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

  /* ---------------- command catalog ---------------- */
  D.commands && (function commands() {
    const C = D.commands;
    $('#cmd-lede').textContent = C.lede;
    let q = '', group = 'all', level = 'all', open = null;
    const mark = (v) => v === true || v === 'yes' ? h('span', { class: 'yes', title: 'yes', text: '●' })
      : v === 'partial' ? h('span', { class: 'part', title: 'partly', text: '◐' }) : h('span', { class: 'no', title: 'no', text: '○' });
    const SENDS = {
      yes: ['Yes', 'kept', 'Sent to an Orca printer in normal use'],
      gated: ['Gated', 'changed', 'Sent only when the printer\'s status or capabilities enable the control'],
      other: ['Other agents', '', 'Sent only by OrcaSlicer\'s other printer agents, or behind status fields an Orca printer does not report'],
      no: ['No', '', 'Never sent by OrcaSlicer; the Cloud or another client may send it'],
      receives: ['Receives', 'added', 'The Printer sends it and OrcaSlicer consumes it'],
    };
    const sends = (c) => { const [text, cls, title] = SENDS[c.sends] || SENDS.no; return h('span', { class: 'tag ' + cls, title, text }); };
    function render() {
      const list = C.items.filter((c) => (group === 'all' || c.group === group) && (level === 'all' || (c.level || 'out') === level)
        && (!q || (c.name + ' ' + c.purpose + ' ' + (c.gate || '')).toLowerCase().includes(q)));
      $('#cmd-count').textContent = `${list.length} of ${C.items.length}`;
      const tb = h('tbody');
      for (const c of list) {
        const tr = h('tr', { class: 'clk', tabindex: 0, 'aria-expanded': String(open === c.name) },
          h('td', { class: 'name', text: c.name }), h('td', { text: c.purpose }),
          h('td', { class: 'c', title: c.levelName, text: c.level || '—' }),
          h('td', {}, h('span', { class: 'tag', text: c.group })),
          h('td', {}, sends(c)), h('td', { class: 'c' }, mark(c.ref)));
        const toggle = () => { open = open === c.name ? null : c.name; render(); };
        tr.addEventListener('click', toggle);
        tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') toggle(); });
        tb.append(tr);
        if (open === c.name) {
          const req = payloadView(c.req), res = payloadView(c.res);
          tb.append(h('tr', { class: 'exp' }, h('td', { colspan: 6 },
            h('dl', { class: 'kv' },
              h('dt', { text: 'Level' }), h('dd', { text: c.levelName }),
              c.gate ? h('dt', { text: 'Enabled by' }) : null, c.gate ? h('dd', { html: c.gate }) : null,
              c.gateNote ? h('dt', { text: 'Not gated' }) : null, c.gateNote ? h('dd', { html: c.gateNote }) : null,
              c.notes ? h('dt', { text: 'Notes' }) : null, c.notes ? h('dd', { html: c.notes }) : null,
              h('dt', { text: 'Specified in' }), h('dd', { class: 'note', text: 'Command reference (05-commands), under ' + c.name })),
            h('div', { class: 'ex-grid' },
              req ? h('div', {}, h('h4', { text: 'Request · ' + c.dir }), h('pre', { class: 'code', html: req.html })) : null,
              res ? h('div', {}, h('h4', { text: 'Reply' }), h('pre', { class: 'code', html: res.html })) : null))));
        }
      }
      $('#cmd-table').replaceChildren(
        h('thead', {}, h('tr', {}, ['Command', 'Purpose', 'Level', 'Group', 'OrcaSlicer sends', 'Reference implements'].map((t) => h('th', { text: t })))), tb);
    }
    const groups = [...new Set(C.items.map((c) => c.group))];
    segmented($('#cmd-level'), [['all', 'All levels'], ...['2', '3', '4', '5', '6', '7'].map((n) => [n, n]), ['out', 'Outside']], level, (v) => { level = v; render(); });
    segmented($('#cmd-filter'), [['all', 'All groups'], ...groups.map((g) => [g, g])], group, (v) => { group = v; render(); });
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

  /* ---------------- what the Slicer sends ---------------- */
  D.slicer && (function slicerSends() {
    const B = D.slicer;
    $('#sends-lede').textContent = B.lede;
    let kind = 'all';
    // kind -> [label, tag colour class]
    const KIND = { rewritten: ['Rewritten', 'changed'], passed: ['As built', 'kept'], outside: ['Outside', 'dropped'], refused: ['Not sent', 'added'] };
    function render() {
      const list = B.items.filter((r) => kind === 'all' || r.kind === kind);
      $('#sends-table').replaceChildren(
        h('thead', {}, h('tr', {}, ['Action', 'OrcaSlicer sends', 'The printer answers', ''].map((t) => h('th', { text: t })))),
        h('tbody', {}, list.map((r) => h('tr', {},
          h('td', { class: 'name', text: r.area }), h('td', { html: r.sends }), h('td', { html: r.answer }),
          h('td', {}, h('span', { class: 'tag ' + KIND[r.kind][1], text: KIND[r.kind][0] }))))));
    }
    segmented($('#sends-filter'), [['all', 'All'], ...Object.entries(KIND).map(([k, [label]]) => [k, label])], kind, (v) => { kind = v; render(); });
    render();
  })();
})();
