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
    if (ams <= 239) {
      if (slot <= 63) return `Box slot (${ams}, ${slot}): unit ams_id ${ams}, slot_id ${slot}.`;
      return `ams_id ${ams} is a box, and slot_id ${slot} is beyond its slots (0 to 63): not defined by OPCP.`;
    }
    if (ams === 240) return 'ams_id 240, a sixteenth tool’s external slot, stays unused: not defined by OPCP.';
    const n = 255 - ams;
    if (slot === 0) return `Tool ${n}’s external slot (${ams}, 0), its spool holder.`;
    if (slot === 0xFF) return `None, or unknown, for tool ${n}: ((255 − ${n}) << 8) | 0xFF.`;
    return `ams_id ${ams} is tool ${n}’s external slot, whose slot_id is 0; slot_id ${slot} is not defined by OPCP.`;
  }
  function decodeRows(def, v) {
    const kids = [];
    if (v == null) return [h('p', { class: 'note', text: 'Type a decimal number, or a hex number that starts with 0x.' })];
    if (def.specials && def.specials[String(v)]) kids.push(h('p', { class: 'dec-say', text: def.specials[String(v)] }));
    if (v <= 0 && def.nonPositive) return kids.concat(h('p', { class: 'dec-say', text: def.nonPositive }));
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
    function detail(it) {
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
      for (const def of F.bits[it.name] || []) kids.push(decoder(def));
      return specLinks(h('div', { class: 'fld-detail' }, kids));
    }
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
      const keys = Object.keys(obj), out = [];
      keys.forEach((k, i) => {
        const comma = i < keys.length - 1 ? ',' : '';
        const part = partOf.get(prefix + k);
        if (!part) {
          out.push({ open: `${ind}${JSON.stringify(k)}: {`, inner: groups(obj[k], prefix + k + '.', ind + IND), close: ind + '}' + comma });
          return;
        }
        const text = `${ind}${JSON.stringify(k)}: ${fmt(obj[k], ind)}${comma}`;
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
        ['ctt', '`support_chamber_temp_edit`', 'flags, or status'],
        ['aux', '`support_aux_fan`', 'flags'],
        ['chamber', '`support_chamber_fan`', 'flags'],
        ['dryer', '`material_units[0].dryer`', 'topology'],
        ['part_fan', '`topology.tools[0].part_fan`', [['true', 'true'], ['false', 'false'], ['absent', 'absent']]],
      ]],
      ['Status right now', [
        ['stg66', '`stg_cur` is `66`: purifying the air', null],
        ['tl', '`ipcam.timelapse` is `"enable"`', null],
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
        !m ? NO : !L.f_purge ? '`support_air_purification` is not true.' : L.stg66 ? '`support_air_purification` is true, and `stg_cur` is `66`.' : 'Only while `stg_cur` is `66`.');
      add('Check timelapse room before a print', 'camera.ipcam_get_media_info', L.f_tl && L.tl ? 'on' : 'off',
        !L.f_tl ? '`support_timelapse` is not true in the manifest or status.' : L.tl ? '`support_timelapse` is true, and recording is on.' : 'Only while `ipcam.timelapse` is `"enable"`.');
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

  /* ---------------- topology ----------------
     Draws one example printer from its manifest's topology and its status: units on top, tools in the middle,
     each tool's external slot below it, and an arrow for every way filament can reach a tool. */
  D.topology && (function topology() {
    const T = D.topology;
    $('#topo-lede').textContent = T.lede;
    let exIdx = 0, stIdx = 0, sel = 'tool:0';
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
      if (Object.keys(tray).length === 1) return { cls: 'unknown', text: 'State not known: a tray object with only id' };
      if (tray.tray_type && tray.tray_info_idx && tray.tray_color) return { cls: 'rec', text: 'Configured, filament recorded: known material, usable for sync and mapping' };
      if (tray.tray_type === '' && tray.tray_info_idx === '' && tray.tray_color === '00000000' && /^0+$/.test(tray.tag_uid || '')) return { cls: 'empty', text: 'Configured, nothing loaded: empty' };
      return { cls: 'other', text: 'None of the forms in Empty, unknown and unconfigured slots' };
    }
    const slotKey = (v) => {
      const ams = field(v, 8, 15), slot = field(v, 0, 7);
      if (ams <= 239 && slot <= 63) return `lane:${ams}:${slot}`;
      if (ams >= 241 && slot === 0) return `ext:${255 - ams}`;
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
      const tools = ids.map((n, i) => {
        const info = infos.get(n) || null;
        return { n, id: 'T' + n, entry: topo.tools ? topo.tools[i] : null, info,
          nozzle: info ? nozzles.get(info.hnow) || null : null, current: ext ? n === current : null,
          inStatus: ext ? !!info : null };
      });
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
      const loaded = new Map();
      for (const t of tools) if (t.info) { const k = slotKey(t.info.snow); if (k) loaded.set(k, t.n); }
      const keys = new Set([...tools.map((t) => `tool:${t.n}`), ...exts.map((e) => `ext:${e.n}`),
        ...units.flatMap((u) => [`unit:${u.ams}`, ...Array.from({ length: u.lanes }, (_, i) => `lane:${u.ams}:${i}`)])]);
      return { M, topo, P, ext, tools, units, exts, loaded, toolsFrom, keys };
    }

    function head(ex, st, m) {
      const kids = [h('h3', { text: ex.title })];
      for (const p of ex.summary.concat(st.summary)) kids.push(h('p', { html: p }));
      if (ex.states.length > 1) {
        const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'State' });
        segmented(seg, ex.states.map((x, i) => [String(i), x.label]), String(stIdx), (v) => { stIdx = Number(v); render(); });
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
      if (flags && 'support_tool_select' in flags) rows.push(['support_tool_select', code(flags.support_tool_select), ' in the manifest’s capabilities.flags']);
      kids.push(h('dl', { class: 'kv' }, rows.flatMap(([k, ...v]) => [h('dt', { text: k }), h('dd', {}, v)])));
      return specLinks(h('div', {}, kids));
    }

    function draw(m) {
      const nT = m.tools.length;
      const toolW = nT <= 4 ? 116 : nT <= 8 ? 92 : 60, toolGap = nT <= 8 ? 28 : 10, toolH = 66;
      const cell = 22, cgap = 5, upad = 12, ugap = 24;
      const unitW = (u) => Math.max(u.lanes * (cell + cgap) - cgap + 2 * upad, 132);
      const PAD = 20, yU = 26, unitH = 90, yT = yU + unitH + 86, yE = yT + toolH + 46, extW = 60, extH = 32;
      const toolsW = nT * toolW + Math.max(0, nT - 1) * toolGap;
      const unitsW = m.units.reduce((a, u) => a + unitW(u), 0) + Math.max(0, m.units.length - 1) * ugap;
      const W = Math.max(toolsW, unitsW, 560) + 2 * PAD, H = yE + extH + 26;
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
      for (const [key, n] of m.loaded) {
        const [kind, a, i] = key.split(':').map((x, j) => (j ? Number(x) : x));
        const u = kind === 'lane' && m.units.find((x) => x.ams === a);
        if (u && ux.has(u.ams)) arrows.push({ x: laneX(u, i), y: yU + unitH, to: n, cls: 'load' });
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
      for (const a of arrows.sort((p, q) => (p.cls === 'load') - (q.cls === 'load'))) {
        if (!tx.has(a.to)) continue;
        let x1 = a.x, y1 = a.y, x2 = a.ex, y2 = yT - 1, deg = 90;
        wires.append(s('g', { class: `topo-wire ${a.cls}${a.ghost ? ' ghost' : ''}` },
          s('path', { d: curve(x1, y1, x2, y2 + (deg > 0 ? -7 : 7)) }), arrowHead(x2, y2, deg, 8)));
      }
      for (const e of m.exts) {
        const cls = m.loaded.get(`ext:${e.n}`) === e.n ? 'load' : 'feed';
        wires.append(s('g', { class: 'topo-wire ' + cls }, s('path', { d: `M${tc(e.n)} ${yE} V${yT + toolH + 8}` }), arrowHead(tc(e.n), yT + toolH + 1, -90, 8)));
      }
      svg.append(wires);

      const focusable = (key, label, cls, kids) => {
        const g = s('g', { class: cls + (sel === key ? ' sel' : ''), tabindex: 0, role: 'button', 'aria-label': label, 'aria-pressed': String(sel === key), 'data-key': key }, kids);
        const pick = (ev) => { ev.stopPropagation(); sel = key; render(key); };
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
        svg.append(focusable(`unit:${u.ams}`, `Unit ams_id ${u.ams}`, 'topo-unit' + (u.present === false ? ' ghost' : ''), [
          s('rect', { class: 'box', x, y: yU, width: w, height: unitH, rx: 8 }),
          s('text', { class: 't', x: x + 12, y: yU + 18, text: `ams_id ${u.ams}` }),
          s('text', { class: 's', x: x + 12, y: yU + 33, text: sub }), ...lanes]));
      }
      for (const t of m.tools) {
        const x = tx.get(t.n), narrow = toolW < 80;
        const loadedText = t.info ? slotText(t.info.snow) : t.inStatus === false ? 'not in status' : '';
        const noz = t.nozzle ? (narrow ? `${t.nozzle.diameter}` : `${t.nozzle.diameter} ${t.nozzle.type}`) : t.inStatus === false ? '' : '—';
        svg.append(focusable(`tool:${t.n}`, `Tool ${t.id}`, 'topo-tool' + (t.inStatus === false ? ' ghost' : '') + (t.current ? ' current' : ''), [
          s('rect', { class: 'box', x, y: yT, width: toolW, height: toolH, rx: 8 }),
          s('text', { class: 't', x: x + 10, y: yT + 21, text: t.id }),
          t.current ? s('text', { class: 'cur', x: x + toolW - 8, y: yT + 20, 'text-anchor': 'end', text: narrow ? '●' : 'current' }) : null,
          s('text', { class: 's', x: x + 10, y: yT + 39, text: noz }),
          s('text', { class: 's ld', x: x + 10, y: yT + 56, text: narrow && loadedText === 'not in status' ? '' : (t.info && !narrow ? 'snow ' : '') + loadedText })]));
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
      svg.append(s('text', { class: 'topo-row', x: 6, y: yU - 10, text: 'units · ams.ams[] and material_units[]' }),
        s('text', { class: 'topo-row', x: 6, y: yT - 10, text: 'tools · device.extruder' }),
        m.exts.length ? s('text', { class: 'topo-row', x: 6, y: yE - 10, text: 'spool holders · vir_slot' }) : null);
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
            n <= 14 ? ['External slot', h('span', {}, code(`(${255 - n}, 0)`), ', packed ', code((255 - n) * 256), '; none is ', code((255 - n) * 256 + 255))] : ['External slot', 'none: ams_id 240 stays unused, and a sixteenth tool has no external slot id'],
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
            u.s && u.s.humidity != null ? ['humidity', `level ${u.s.humidity}, from 1 (wettest) to 5 (driest)`] : null]),
          term('Box'), termsFrom(),
          json(`Status · ams.ams[${u.index}]`, u.s));
      } else if (kind === 'lane') {
        const u = m.units.find((x) => x.ams === Number(a)), i = Number(b), tray = u.tray(i), stt = trayState(tray, u);
        const reach = u.reach(i), inv = m.P && m.P.filament_state && m.P.filament_state.slots.find((x) => x.ams_id === u.ams && x.slot_id === i);
        const by = m.loaded.get(sel);
        kids.push(h('h3', { text: `Slot (${u.ams}, ${i})` }),
          kv([['Address', h('span', {}, code(`ams_id ${u.ams}`), ', ', code(`slot_id ${i}`))], packedRow(u.ams, i),
            ['Reaches', reach ? reach.join(', ') + (u.m.lane_feeds ? ' (its lane_feeds entry)' : ' (the unit’s feeds)') : 'not given in this example'],
            ['Slot state', stt.text],
            tray && tray.tray_type ? ['Material', h('span', {}, code(tray.tray_type), ' ', code(tray.tray_info_idx), ' ', code(tray.tray_color))] : null,
            ['Loaded now', by != null ? `in T${by} (its snow)` : 'in no tool'],
            inv ? ['Inventory', `${inv.remaining_weight_g != null ? inv.remaining_weight_g + ' g left' : ''}${inv.remaining_source ? ', from ' + inv.remaining_source : ''}`] : null]),
          term('Box slot'), termsFrom(),
          json(`Status · ams.ams[${u.index}].tray[${tray && u.s ? u.s.tray.indexOf(tray) : ''}]`, tray),
          json('Status · filament_state.slots[]', inv));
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

    function legend() {
      const sw = (cls, kids) => s('svg', { class: 'sw ' + cls, viewBox: '0 0 22 16', width: 22, height: 16, 'aria-hidden': 'true' }, kids);
      const lane = (cls, extra) => sw('topo-lane ' + cls, [s('rect', { x: 4, y: 1, width: 14, height: 14, rx: 2 }), extra]);
      const wire = (cls) => sw('topo-wire ' + cls, [s('path', { d: 'M1 8 H15' }), arrowHead(21, 8, 0, 6)]);
      return [
        [lane('rec swatch'), 'filament recorded, in its colour'], [lane('empty', s('path', { class: 'slash', d: 'M7 12 L15 4' })), 'empty'],
        [lane('unknown', s('text', { class: 'q', x: 11, y: 12, 'text-anchor': 'middle', text: '?' })), 'state not known'],
        [lane('unconf'), 'not configured'], [lane('nostat'), 'no status'], [lane('rec swatch loaded'), 'loaded now (snow)'],
        [wire('feed'), 'feeds'], [wire('alt'), 'can reach, through a switch routed elsewhere or not reported'], [wire('load'), 'feeding the loaded slot'],
      ].map(([icon, text]) => h('span', {}, icon, text));
    }

    // The example's whole capabilities.topology, as its manifest carries it: one row per tool and per unit. The row of
    // the selected part (a tool or its spool holder, a unit or one of its lanes) is marked, and a row selects its part.
    const inline = (v) => (Array.isArray(v) ? `[${v.map(inline).join(', ')}]`
      : v && typeof v === 'object' ? (Object.keys(v).length ? `{ ${Object.entries(v).map(([k, x]) => `${JSON.stringify(k)}: ${inline(x)}`).join(', ')} }` : '{}')
        : JSON.stringify(v));
    function manifestView(st, m) {
      const title = h('h4', {}, 'Manifest · ', h('code', { text: 'capabilities.topology' }));
      if (!m.M) {
        const said = st.stated && st.stated.topology ? 'This example gives its topology only in words, quoted above.' : 'This example carries no topology.';
        return [title, h('p', { class: 'note', text: said })];
      }
      const [kind, a] = sel.split(':');
      const selTool = kind === 'tool' || kind === 'ext' ? 'T' + a : null;
      const selUnit = kind === 'unit' || kind === 'lane' ? Number(a) : null;
      const line = (text) => h('div', { class: 'mf-line', html: hlJSON(text) });
      const row = (text, key, on, label) => {
        const go = () => { if (m.keys.has(key)) { sel = key; render(); } };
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
            const text = '    ' + inline(e) + (j < v.length - 1 ? ',' : '');
            box.append(k === 'tools' ? row(text, `tool:${toolNum(e.id)}`, e.id === selTool, `Tool ${e.id}`)
              : row(text, `unit:${e.ams_id}`, e.ams_id === selUnit, `Unit ams_id ${e.ams_id}`));
          });
          box.append(line('  ]' + comma));
        } else box.append(line(`  ${JSON.stringify(k)}: ${inline(v)}${comma}`));
      });
      box.append(line('}'));
      return [title, h('p', { class: 'note' }, 'From ', specLink(st.topology.from.href, st.topology.from.text), '. Select a row to select its part in the drawing.'),
        h('div', { class: 'topo-mf-code' }, box)];
    }

    function render(focusKey) {
      const ex = T.examples[exIdx], st = ex.states[stIdx], m = build(st);
      if (!m.keys.has(sel)) sel = m.tools.length ? `tool:${m.tools[0].n}` : '';
      for (const b of $('#topo-pick .opts').children) b.setAttribute('aria-pressed', String(Number(b.dataset.i) === exIdx));
      $('#topo-head').replaceChildren(head(ex, st, m));
      $('#topo-svg').replaceChildren(draw(m));
      $('#topo-side').replaceChildren(...side(m).filter(Boolean));
      $('#topo-manifest').replaceChildren(...manifestView(st, m));
      if (focusKey) { const g = $(`#topo-svg [data-key="${focusKey}"]`); if (g) g.focus(); }
    }
    $('#topo-pick').append(h('div', { class: 'scn-row' }, h('span', { text: 'Printer' }),
      h('div', { class: 'opts' }, T.examples.map((ex, i) => h('button', { type: 'button', 'data-i': i, 'aria-pressed': String(i === exIdx), text: ex.title,
        onclick: () => { exIdx = i; stIdx = 0; sel = 'tool:0'; render(); } })))));
    $('#topo-legend').replaceChildren(...legend());
    $('#topo-rules').replaceChildren(...T.rules.map((r) => specLinks(h('li', {}, h('span', { html: r.html + ' ' }),
      h('span', { class: 'note' }, r.links.flatMap((l, i) => [i ? ' · ' : '', h('a', { href: l.href, text: l.text })]))))));
    render();
  })();

  /* ---------------- what a change pushes ----------------
     Each scenario starts from its printer's state. Every report is merged into a copy of that state as a receiver
     merges it, so the values a report changes can be marked and each key it carries, or leaves out, explained. */
  D.changes && (function changes() {
    const C = D.changes;
    $('#chg-lede').textContent = C.lede;
    const byId = Object.fromEntries(C.scenarios.map((sc) => [sc.id, sc]));
    let cur = C.scenarios[0].id;
    const ENVELOPE = new Set(['command', 'msg', 'sequence_id']);
    const clone = (v) => JSON.parse(JSON.stringify(v));
    const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x)
      ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
    const same = (a, b) => canon(a) === canon(b);
    const pick = (obj, key) => key.split('.').reduce((o, k) => (o == null ? undefined : o[k]), obj);
    const scalar = (v) => v === null || typeof v !== 'object';
    const flat = (v) => v && typeof v === 'object' && !Array.isArray(v)
      && Object.values(v).every((x) => scalar(x) || (Array.isArray(x) && x.every(scalar)));
    // Array entries are matched by what names them, not by position, so a removed entry does not shift the marks.
    const ident = (it) => (it && typeof it === 'object'
      ? ('id' in it ? 'id:' + it.id : 'ams_id' in it ? `slot:${it.ams_id}:${it.slot_id}` : null) : null);
    const partner = (prev, it, i) => {
      if (!Array.isArray(prev)) return undefined;
      const k = ident(it);
      return k == null ? prev[i] : prev.find((p) => ident(p) === k);
    };
    // A receiver's merge: the slot group's keys and each device block are replaced whole.
    function apply(state, p) {
      for (const [k, v] of Object.entries(p)) {
        if (ENVELOPE.has(k)) continue;
        if (k === 'device') { state.device = state.device || {}; for (const [dk, dv] of Object.entries(v)) state.device[dk] = clone(dv); }
        else state[k] = clone(v);
      }
    }
    // What the receiver held for each key the report carries.
    function before(state, payload) {
      const prev = clone(payload);
      for (const k of Object.keys(prev.print)) {
        if (ENVELOPE.has(k)) continue;
        if (k === 'device') for (const dk of Object.keys(prev.print.device)) prev.print.device[dk] = clone((state.device || {})[dk]);
        else prev.print[k] = clone(state[k]);
      }
      return prev;
    }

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
    function lines(v, prev, ind, lead, tail) {
      const pad = ' '.repeat(ind);
      if (scalar(v) || (Array.isArray(v) && v.every(scalar)))
        return [pad + lead + mark(val(v), prev === undefined || !same(v, prev)) + tail];
      if (flat(v) && ind >= 4) return [pad + lead + inline(v, prev && typeof prev === 'object' ? prev : undefined) + tail];
      if (Array.isArray(v)) {
        if (!v.length) return [pad + lead + mark('[]', prev === undefined || !same(v, prev)) + tail];
        return [pad + lead + '[',
          ...v.flatMap((it, i) => lines(it, partner(prev, it, i), ind + 2, '', i < v.length - 1 ? ',' : '')),
          pad + ']' + tail];
      }
      const ks = Object.keys(v);
      return [pad + lead + '{',
        ...ks.flatMap((k, i) => lines(v[k], prev && typeof prev === 'object' ? prev[k] : undefined, ind + 2, keyHtml(k), i < ks.length - 1 ? ',' : '')),
        pad + '}' + tail];
    }
    const codeBlock = (payload, prev) => h('pre', { class: 'code chg-code',
      // Long lines wrap under a hanging indent, so a marked value at the end of a tray stays in view.
      html: lines(payload, prev, 0, '', '').map((l) => {
        const ind = l.match(/^ */)[0].length;
        return `<span class="cl${l.includes('<mark>') ? ' on' : ''}" style="padding-left: calc(14px + ${ind + 4}ch); text-indent: -4ch">${l.slice(ind) || ' '}</span>`;
      }).join('') });

    // Walk a scenario: the receiver's state before each report, and how each tracked key fared.
    function walk(sc) {
      const state = clone(C.printers[sc.printer].state);
      const res = Object.fromEntries(C.keys.map((k) => [k.key, 'none']));
      const steps = sc.steps.map((st) => {
        if (st.kind !== 'report') return { st, prev: st.payload };
        const prev = before(state, st.payload);
        for (const k of C.keys) {
          const nv = pick(st.payload.print, k.key);
          if (nv === undefined) continue;
          const changed = !same(nv, pick(prev.print, k.key));
          if (changed) res[k.key] = 'changed'; else if (res[k.key] === 'none') res[k.key] = 'whole';
        }
        apply(state, st.payload.print);
        return { st, prev };
      });
      return { steps, res };
    }
    const SYM = { changed: ['●', 'chg-on'], whole: ['○', 'chg-whole'], none: ['—', 'chg-none'] };
    const WHO = { command: 'Slicer → Printer · request', reply: 'Printer → Slicer · reply', report: 'Printer → Slicer · status report' };

    function render() {
      const sc = byId[cur], pr = C.printers[sc.printer], w = walk(sc);
      for (const b of document.querySelectorAll('#chg-pick button')) b.setAttribute('aria-pressed', String(b.dataset.id === cur));
      $('#chg-main').replaceChildren(
        h('h3', { text: sc.title }),
        h('p', { text: sc.summary }),
        h('div', { class: 'chg-printer' }, h('b', { text: 'Printer: ' + pr.name + '. ' }), pr.text),
        ...w.steps.map(({ st, prev }, i) => h('div', { class: 'chg-step' },
          h('div', { class: 'hd' }, h('span', { class: 'n', text: String(i + 1) }), h('b', { text: st.label }),
            h('span', { class: 'chip', style: '--c: var(--ch-mqtt)', text: WHO[st.kind] }),
            copyButton(() => JSON.stringify(st.payload))),
          h('p', { text: st.detail }),
          codeBlock(st.payload, prev))));
      $('#chg-side').replaceChildren(
        h('h3', { text: 'Keys in these reports' }),
        h('dl', { class: 'chg-keys' }, C.keys.map((k) => {
          const r = w.res[k.key];
          return h('div', {}, h('dt', {}, h('span', { class: SYM[r][1], text: SYM[r][0] }), h('code', { text: k.key })), h('dd', { text: k[r] || k.none }));
        })),
        h('h3', { text: 'What the client does' }),
        h('p', { text: sc.client }),
        specLinks(h('p', { class: 'links' }, 'In the spec: ', sc.links.flatMap((l, i) => [i ? ' · ' : '', h('a', { href: l.href, text: l.text })]))));
      for (const tr of document.querySelectorAll('#chg-matrix tbody tr')) tr.setAttribute('aria-current', String(tr.dataset.id === cur));
    }
    function select(id, scroll) {
      cur = id; render();
      if (scroll) $('#chg-pick').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    }

    $('#chg-pick').replaceChildren(...C.groups.map((g) => h('div', { class: 'scn-row' }, h('span', { text: g.name }),
      h('div', { class: 'opts' }, C.scenarios.filter((sc) => sc.group === g.id).map((sc) => h('button', {
        type: 'button', 'data-id': sc.id, 'aria-pressed': String(sc.id === cur), text: sc.title, onclick: () => select(sc.id),
      }))))));
    $('#chg-matrix').replaceChildren(
      h('thead', {}, h('tr', {}, h('th', { text: 'Change' }), C.keys.map((k) => h('th', { class: 'c' }, h('code', { text: k.key }))))),
      h('tbody', {}, C.scenarios.map((sc) => {
        const res = walk(sc).res;
        const tr = h('tr', { class: 'clk', tabindex: 0, 'data-id': sc.id },
          h('td', { text: sc.title }),
          C.keys.map((k) => h('td', { class: 'c ' + SYM[res[k.key]][1], title: C.legend[res[k.key]], text: SYM[res[k.key]][0] })));
        tr.addEventListener('click', () => select(sc.id, true));
        tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); select(sc.id, true); } });
        return tr;
      })));
    $('#chg-legend').replaceChildren(...Object.entries(C.legend).flatMap(([k, t], i) =>
      [i ? ' · ' : '', h('span', { class: SYM[k][1], text: SYM[k][0] }), ' ' + t]), '. Select a row to open its change.');
    $('#chg-rules').replaceChildren(...C.rules.map((r) => specLinks(h('li', {}, h('span', { html: r.html + ' ' }),
      h('span', { class: 'note' }, r.links.flatMap((l, i) => [i ? ' · ' : '', h('a', { href: l.href, text: l.text })]))))));
    render();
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
          const req = payloadView(c.req), res = payloadView(c.res);
          tb.append(h('tr', { class: 'exp' }, h('td', { colspan: 5 },
            h('dl', { class: 'kv' },
              h('dt', { text: 'Level' }), h('dd', { text: c.levelName }),
              c.gate ? h('dt', { text: 'Enabled by' }) : null, c.gate ? h('dd', { html: c.gate }) : null,
              c.gateNote ? h('dt', { text: 'Not gated' }) : null, c.gateNote ? h('dd', { html: c.gateNote }) : null,
              c.notes ? h('dt', { text: 'Notes' }) : null, c.notes ? h('dd', { html: c.notes }) : null,
              h('dt', { text: 'Specified in' }), h('dd', { class: 'note', text: c.section || 'Command reference (05-commands), under ' + c.name })),
            h('div', { class: 'ex-grid' },
              req ? h('div', {}, h('h4', { text: 'Request · ' + c.dir }), h('pre', { class: 'code', html: req.html })) : null,
              res ? h('div', {}, h('h4', { text: 'Reply' }), h('pre', { class: 'code', html: res.html })) : null))));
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
})();
