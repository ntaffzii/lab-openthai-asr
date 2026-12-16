// Transcript reader: playback highlighting, click-to-seek, follow mode, search, export links.
(() => {
  const { el, clock, label, active, jobLine, subscribe, transcribeMore } = window.lab;
  const $ = (s) => document.querySelector(s);
  const rid = $('#viewer').dataset.rid;
  const audio = $('#audio'), seek = $('#seek'), wave = $('#wave'), list = $('#segments'), follow = $('#follow'), back = $('#back');
  let rec = null, segs = [], cuts = [], cur = -1, word = null, matches = [], matchAt = -1, shown = null, jobsSeen = '';

  const duration = () => (Number.isFinite(audio.duration) ? audio.duration : rec ? rec.duration_s : 0);
  const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  function playFrom(t) {
    audio.currentTime = Math.min(Math.max(t, 0), duration());
    audio.play().catch(() => {});
  }

  function render(t) {
    list.replaceChildren(...t.segments.map((s, i) => {
      const li = el('li', 'segment grid gap-x-3 rounded-lg px-2 py-2 sm:grid-cols-[5.5rem_1fr]');
      const time = el('button', 'text-muted-foreground justify-self-start font-mono text-xs leading-8 tabular-nums', clock(s.start));
      time.type = 'button';
      time.setAttribute('aria-label', `เล่นตั้งแต่ ${clock(s.start)}`);
      time.onclick = () => playFrom(s.start);
      const p = el('p', 'reading');
      p.lang = 'th';
      if (!s.words.length) p.textContent = s.text;
      for (const [w, a, b] of s.words) {
        if (!w.trim()) { p.append(w); continue; }
        const span = el('span', 'word cursor-pointer', w); // spans are adjacent: no spaces are added between Thai words
        span.dataset.s = a; span.dataset.e = b;
        p.append(span);
      }
      p.onclick = (e) => { if (e.target.classList.contains('word') && !getSelection().toString()) playFrom(Number(e.target.dataset.s)); };
      li.append(time, p);
      return li;
    }));
    segs = t.segments;
    cuts = t.cuts;
    cur = -1;
    word = null;
    document.querySelectorAll('.export').forEach((a) => {
      a.href = `/api/transcripts/${t.id}/export?format=${a.dataset.format}`;
      a.removeAttribute('aria-disabled');
    });
  }

  const signature = (jobs) => JSON.stringify(jobs.map((j) => [j.id, j.status, j.pieces_done]));
  function pressed() {
    document.querySelectorAll('#tracks button').forEach((btn) => {
      const on = btn.dataset.id === shown;
      btn.setAttribute('aria-pressed', String(on));
      btn.dataset.variant = on ? 'primary' : 'outline';
    });
  }
  function open(t) {
    shown = t.id;
    render(t);
    $('#meta').textContent = `${clock(rec.duration_s)} · ${label(t.model)}${t.options.head === 'ctc' ? ' CTC' : ''}${t.options.int8 ? ' int8' : ''} · ถอดใช้ ${t.elapsed_total_s.toFixed(1)} วินาที`
      + (t.segments.length ? '' : ' · โมเดลไม่ได้ยินคำพูดในไฟล์นี้') + (rec.note ? ` · ${rec.note}` : '');
    pressed();
    $('#search').oninput();
    update();
  }

  // one button per transcript (the track being read), and the jobs that have not produced one
  function tracks() {
    const count = {};
    $('#tracks').replaceChildren(...rec.transcripts.map((t) => {
      count[t.model] = (count[t.model] || 0) + 1;
      const btn = el('button', 'btn', count[t.model] > 1 ? `${label(t.model)} (${count[t.model]})` : label(t.model));
      btn.type = 'button';
      btn.dataset.size = 'sm';
      btn.dataset.id = t.id;
      btn.onclick = () => open(t);
      return btn;
    }));
    pressed();
    $('#pending').replaceChildren(...rec.jobs.filter((j) => j.status !== 'done').map(jobLine));
  }

  async function load() {
    const res = await fetch(`/api/recordings/${rid}`);
    if (!res.ok) { $('#meta').textContent = 'ไม่พบรายการนี้'; return; }
    const first = !rec;
    rec = await res.json();
    jobsSeen = signature(rec.jobs);
    if (first) drawWave();
    const t = rec.transcripts.find((x) => x.id === shown) || rec.transcripts[0];
    if (t && t.id !== shown) { shown = t.id; tracks(); open(t); return; }
    tracks();
    if (!t) $('#meta').textContent = rec.jobs.some(active) ? 'กำลังถอดเสียง' : 'ยังไม่มีข้อความจากโมเดลใด';
  }

  // ---- highlighting ----
  function find(t) { // index of the last segment that starts at or before t
    let lo = 0, hi = segs.length - 1, at = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (segs[mid].start <= t) { at = mid; lo = mid + 1; } else hi = mid - 1;
    }
    return at;
  }
  function update() {
    const t = audio.currentTime, i = find(t);
    if (i !== cur) {
      list.children[cur]?.classList.remove('playing');
      list.children[cur]?.removeAttribute('aria-current');
      cur = i;
      list.children[i]?.classList.add('playing');
      list.children[i]?.setAttribute('aria-current', 'true');
      if (follow.checked && !audio.paused) show(i);
    }
    let next = null;
    for (const w of list.children[i]?.querySelectorAll('.word') || []) {
      if (Number(w.dataset.s) <= t) next = w; else break;
    }
    if (next !== word) { word?.classList.remove('now-word'); next?.classList.add('now-word'); word = next; }
    seek.max = duration() || 1;
    seek.value = t;
    seek.setAttribute('aria-valuetext', clock(t));
    $('#clock').textContent = `${clock(t)} / ${clock(duration())}`;
    drawWave();
  }
  function show(i) { list.children[i]?.scrollIntoView({ block: 'center', behavior: calm() ? 'auto' : 'smooth' }); }
  function tick() { update(); if (!audio.paused) requestAnimationFrame(tick); }

  function drawWave() {
    const dpr = devicePixelRatio || 1, w = wave.clientWidth, h = wave.clientHeight;
    if (!rec || !w) return;
    if (wave.width !== Math.round(w * dpr)) { wave.width = Math.round(w * dpr); wave.height = Math.round(h * dpr); }
    const g = wave.getContext('2d'), css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    const played = duration() ? audio.currentTime / duration() : 0;
    const bars = Math.min(rec.peaks.length, Math.floor(w / 3)), step = w / bars, per = rec.peaks.length / bars;
    const on = css('--primary'), off = css('--muted-foreground');
    for (let i = 0; i < bars; i++) {
      const p = Math.max(...rec.peaks.slice(Math.floor(i * per), Math.max(Math.floor((i + 1) * per), Math.floor(i * per) + 1)));
      const height = Math.max(2, Math.sqrt(p) * (h - 8)); // square root: quiet speech stays visible next to one loud peak
      g.globalAlpha = i / bars < played ? 1 : 0.45;
      g.fillStyle = i / bars < played ? on : off;
      g.fillRect(i * step, (h - height) / 2 + 2, Math.max(step - 1, 1), height);
    }
    g.globalAlpha = 1;
    g.fillStyle = css('--foreground'); // short ticks where a long file was cut into pieces
    for (const c of cuts) g.fillRect((c / duration()) * w, 0, 1, 5);
  }

  // ---- controls ----
  const toggle = () => (audio.paused ? audio.play().catch(() => {}) : audio.pause());
  $('#play').onclick = toggle;
  $('#rew').onclick = () => { audio.currentTime -= 5; };
  $('#fwd').onclick = () => { audio.currentTime += 5; };
  $('#rate').onchange = (e) => { audio.playbackRate = Number(e.target.value); };
  seek.oninput = () => { audio.currentTime = Number(seek.value); };
  const icons = () => {
    $('#play .on').hidden = !audio.paused;
    $('#play .off').hidden = audio.paused;
    $('#play').setAttribute('aria-label', audio.paused ? 'เล่น' : 'หยุด');
  };
  audio.onplay = () => { icons(); tick(); };
  audio.onpause = icons;
  audio.ontimeupdate = audio.onseeked = audio.onloadedmetadata = update;
  audio.onerror = () => { $('#clock').textContent = 'เล่นเสียงไม่ได้'; };
  addEventListener('resize', drawWave);
  addEventListener('themechange', drawWave);

  // the reader scrolled away on purpose: stop following until asked to
  const stopFollow = () => { if (follow.checked && !audio.paused) { follow.checked = false; back.hidden = false; } };
  addEventListener('wheel', stopFollow, { passive: true });
  addEventListener('touchmove', stopFollow, { passive: true });
  back.onclick = () => { follow.checked = true; back.hidden = true; show(cur); };
  follow.onchange = () => { back.hidden = true; if (follow.checked) show(cur); };

  addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest('input, select, textarea, button, a, summary')) return;
    if (e.code === 'Space') { e.preventDefault(); toggle(); }
    else if (e.code === 'KeyJ') audio.currentTime -= 5;
    else if (e.code === 'KeyL') audio.currentTime += 5;
    else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault();
      const i = Math.min(Math.max(cur + (e.key === 'ArrowDown' ? 1 : -1), 0), segs.length - 1);
      if (segs[i]) { audio.currentTime = segs[i].start; show(i); }
    }
  });

  // ---- search ----
  const search = $('#search');
  search.oninput = () => {
    const q = search.value.trim().toLowerCase();
    matches = [];
    segs.forEach((s, i) => {
      const hit = q !== '' && s.text.toLowerCase().includes(q);
      list.children[i].classList.toggle('match', hit);
      if (hit) matches.push(i);
    });
    matchAt = -1;
    $('#found').textContent = q ? `พบ ${matches.length} ประโยค` : '';
  };
  search.onkeydown = (e) => {
    if (e.key !== 'Enter' || !matches.length) return;
    matchAt = (matchAt + (e.shiftKey ? -1 : 1) + matches.length) % matches.length;
    stopFollow();
    show(matches[matchAt]);
    $('#found').textContent = `${matchAt + 1} จาก ${matches.length} ประโยค`;
  };

  // ---- reading size ----
  const sizes = document.querySelectorAll('.size');
  const setSize = (px) => {
    document.documentElement.style.setProperty('--reading-size', `${px}px`);
    sizes.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.px === px)));
    localStorage.setItem('reading-size', px);
  };
  sizes.forEach((b) => { b.onclick = () => setSize(b.dataset.px); });
  setSize(localStorage.getItem('reading-size') || '18');

  $('#add').onclick = () => transcribeMore(rid, rec.title, rec.transcripts.map((t) => t.model));
  load().then(() => subscribe((rows) => {
    const mine = rows.find((r) => r.id === rid);
    if (mine && signature(mine.jobs) !== jobsSeen) load();
  }));
})();
