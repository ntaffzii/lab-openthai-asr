// Transcript reader and corrector: playback highlighting, click-to-seek, follow mode, search, editing into a reference, scores.
(() => {
  const { el, button, clock, label, active, jobLine, subscribe, transcribeMore, confirmAction } = window.lab;
  const $ = (s) => document.querySelector(s);
  const rid = $('#viewer').dataset.rid;
  const api = `/api/recordings/${rid}`;
  const audio = $('#audio'), seek = $('#seek'), wave = $('#wave'), list = $('#segments'), follow = $('#follow'), back = $('#back');
  const REF = 'reference';
  let rec = null, ref = null, scores = [], shown = null, segs = [], cuts = [], cur = -1, word = null, matches = [], matchAt = -1;
  let jobsSeen = '', editing = false, stopAt = null, filter = 'all';

  const duration = () => (Number.isFinite(audio.duration) ? audio.duration : rec ? rec.duration_s : 0);
  const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const transcript = (id) => rec.transcripts.find((t) => t.id === id);
  const editable = () => !ref || shown === REF; // once a reference exists, only it is edited

  function playFrom(t, until = null) {
    stopAt = until;
    audio.currentTime = Math.min(Math.max(t, 0), duration());
    audio.play().catch(() => {});
  }

  // ---- filter by what has been checked (only the reference knows) ----
  const FILTERS = { all: () => true, unchecked: (s) => !s.checked, checked: (s) => s.checked, edited: (s) => s.edited };
  function applyFilter() {
    const on = shown === REF;
    const keep = FILTERS[on ? filter : 'all'];
    let left = 0;
    segs.forEach((s, i) => {
      const li = list.children[i];
      li.hidden = !keep(s) && !li.querySelector('textarea'); // never hide the sentence being edited
      if (!li.hidden) left++;
    });
    $('#filters').hidden = !on;
    $('#empty').hidden = !on || left > 0;
    document.querySelectorAll('.filter').forEach((btn) => {
      const pick = btn.dataset.filter === filter;
      btn.setAttribute('aria-pressed', String(pick));
      btn.dataset.variant = pick ? 'primary' : 'outline';
      btn.querySelector('span').textContent = on ? segs.filter(FILTERS[btn.dataset.filter]).length : '';
    });
    $('#search').oninput(); // search only what is on screen
  }

  // ---- one sentence ----
  function words(s) {
    const p = el('p', 'reading min-w-0');
    p.lang = 'th';
    if (!s.words.length) p.textContent = s.text || '(ไม่มีคำพูด)';
    for (const [w, a, b] of s.words) {
      if (!w.trim()) { p.append(w); continue; }
      const span = el('span', 'word cursor-pointer', w); // spans are adjacent: no spaces are added between Thai words
      span.dataset.s = a;
      span.dataset.e = b;
      p.append(span);
    }
    p.onclick = (e) => { if (e.target.classList.contains('word') && !getSelection().toString()) playFrom(Number(e.target.dataset.s)); };
    return p;
  }

  function sentence(s) {
    const li = el('li', 'segment group grid gap-x-3 rounded-lg px-2 py-2 sm:grid-cols-[5.5rem_1fr_auto]');
    const time = el('button', 'text-muted-foreground justify-self-start font-mono text-xs leading-8 tabular-nums', clock(s.start));
    time.type = 'button';
    time.setAttribute('aria-label', `เล่นตั้งแต่ ${clock(s.start)}`);
    time.onclick = () => playFrom(s.start);
    const body = el('div', 'min-w-0');
    body.append(words(s));
    if (s.checked) body.append(el('span', 'badge', s.edited ? 'แก้แล้ว' : 'ตรวจแล้ว'));
    if (s.checked) body.lastChild.dataset.variant = 'outline';
    const actions = el('div', 'flex gap-1 self-start sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100');
    if (editable()) {
      const edit = button('แก้ไข', 'ghost', 'xs');
      edit.classList.add('edit');
      edit.setAttribute('aria-label', `แก้ไขประโยคที่ ${clock(s.start)}`);
      edit.onclick = () => openEditor(s, li);
      actions.append(edit);
      if (!s.checked) {
        const ok = button('ถูกแล้ว', 'ghost', 'xs');
        ok.setAttribute('aria-label', `ประโยคที่ ${clock(s.start)} ถูกแล้ว`);
        ok.onclick = () => save(s, null);
        actions.append(ok);
      }
    }
    li.append(time, body, actions);
    return li;
  }

  function openEditor(s, li) {
    if (editing) return;
    editing = true;
    follow.checked = false;
    const form = el('div', 'min-w-0 sm:col-span-2');
    const box = el('textarea', 'input reading h-auto w-full');
    box.lang = 'th';
    box.value = s.text;
    box.rows = Math.max(2, Math.ceil(s.text.length / 45));
    box.setAttribute('aria-label', `ข้อความของประโยคที่ ${clock(s.start)}`);
    const row = el('div', 'mt-1 flex flex-wrap items-center gap-2');
    const ok = button('บันทึก', 'primary');
    const cancel = button('ยกเลิก', 'outline');
    const listen = button('ฟังประโยคนี้', 'ghost');
    const close = () => { editing = false; const fresh = sentence(s); li.replaceWith(fresh); fresh.querySelector('.edit')?.focus(); update(); };
    ok.onclick = () => { editing = false; save(s, box.value); };
    cancel.onclick = close;
    listen.onclick = () => playFrom(s.start, s.end + 0.3);
    box.onkeydown = (e) => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); ok.click(); }
      else if (e.key === 'Escape') { e.preventDefault(); close(); }
    };
    row.append(ok, cancel, listen, el('span', 'text-muted-foreground text-xs', 'Ctrl+Enter บันทึก · Esc ยกเลิก'));
    form.append(box, row);
    li.replaceChildren(li.firstChild, form);
    box.focus();
    playFrom(s.start, s.end + 0.3);
  }

  async function send(method, path, body) {
    const res = await fetch(`${api}${path}`, {
      method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) { $('#meta').textContent = `บันทึกไม่สำเร็จ (${res.status})`; return null; }
    return res.status === 204 ? {} : res.json();
  }

  // correct one sentence (text) or declare it right (null); the first one turns the shown transcript into the reference
  async function save(s, text) {
    const out = await send('PUT', `/reference/${s.idx}`, { text, base: shown === REF ? null : shown });
    if (!out) return;
    const alreadyThere = shown === REF;
    apply(out);
    if (alreadyThere) { // redraw just this sentence: long files have a thousand of them
      segs = ref.segments;
      const fresh = sentence(segs[s.idx]);
      list.children[s.idx].replaceWith(fresh);
      if (cur === s.idx) { fresh.classList.add('playing'); fresh.setAttribute('aria-current', 'true'); }
      word = null;
      applyFilter();
    } else {
      const y = scrollY;
      shown = REF;
      tracks();
      open(REF);
      scrollTo(0, y);
    }
    const rows = [...list.children];
    const next = rows.slice(s.idx + 1).find((r) => !r.hidden) || rows.slice(0, s.idx + 1).reverse().find((r) => !r.hidden);
    next?.querySelector('.edit')?.focus({ preventScroll: true });
  }

  // ---- tracks, scores, page state ----
  function apply(out) {
    ref = out.reference;
    scores = out.scores;
    score();
  }

  function score() {
    const box = $('#score');
    box.hidden = !ref;
    $('#compare').hidden = !(rec.transcripts.length + (ref ? 1 : 0) >= 2);
    if (!ref) return;
    const minutes = (ref.checked_seconds / 60).toFixed(1);
    $('#progress').textContent = `ตรวจแล้ว ${ref.checked} จาก ${ref.total} ประโยค (${minutes} นาที)`;
    $('#check-all').hidden = ref.checked === ref.total;
    $('#scores').replaceChildren(...scores.map((r) => {
      const tr = el('tr');
      tr.append(el('td', 'whitespace-normal', `${label(r.model)}${r.base ? ' *' : ''}`), el('td', 'text-end font-semibold tabular-nums', r.cer.toFixed(2)));
      for (const k of ['substitutions', 'deletions', 'insertions']) tr.append(el('td', 'text-end tabular-nums', String(r[k])));
      return tr;
    }));
    $('#score-table').hidden = !scores.length;
  }

  function pressed() {
    document.querySelectorAll('#tracks button').forEach((btn) => {
      const on = btn.dataset.id === shown;
      btn.setAttribute('aria-pressed', String(on));
      btn.dataset.variant = on ? 'primary' : 'outline';
    });
  }

  function tracks() {
    const count = {};
    const items = rec.transcripts.map((t) => {
      count[t.model] = (count[t.model] || 0) + 1;
      return [t.id, count[t.model] > 1 ? `${label(t.model)} (${count[t.model]})` : label(t.model)];
    });
    if (ref) items.push([REF, 'เฉลย']);
    $('#tracks').replaceChildren(...items.map(([id, text]) => {
      const btn = button(text, 'outline');
      btn.dataset.id = id;
      btn.onclick = () => { editing = false; open(id); };
      return btn;
    }));
    pressed();
    $('#pending').replaceChildren(...rec.jobs.filter((j) => j.status !== 'done').map(jobLine));
  }

  function open(id) {
    shown = id;
    const t = id === REF ? null : transcript(id);
    segs = id === REF ? ref.segments : t.segments;
    cuts = t ? t.cuts : [];
    cur = -1;
    word = null;
    list.replaceChildren(...segs.map(sentence));
    const what = t
      ? `${label(t.model)}${t.options.head === 'ctc' ? ' CTC' : ''}${t.options.int8 ? ' int8' : ''} · ถอดใช้ ${t.elapsed_total_s.toFixed(1)} วินาที`
      : 'เฉลยที่คุณตรวจ';
    $('#meta').textContent = `${clock(rec.duration_s)} · ${what}${segs.length ? '' : ' · โมเดลไม่ได้ยินคำพูดในไฟล์นี้'}${rec.note ? ` · ${rec.note}` : ''}`;
    $('#readonly').hidden = editable();
    document.querySelectorAll('.export').forEach((a) => {
      a.href = `${t ? `/api/transcripts/${t.id}` : `${api}/reference`}/export?format=${a.dataset.format}`;
      a.removeAttribute('aria-disabled');
    });
    pressed();
    applyFilter();
    update();
  }

  const signature = (jobs) => JSON.stringify(jobs.map((j) => [j.id, j.status, j.pieces_done]));

  async function load() {
    const res = await fetch(api);
    if (!res.ok) { $('#meta').textContent = 'ไม่พบรายการนี้'; return; }
    const first = !rec;
    rec = await res.json();
    jobsSeen = signature(rec.jobs);
    apply(await (await fetch(`${api}/reference`)).json());
    if (first) drawWave();
    const keep = shown === REF ? Boolean(ref) : Boolean(transcript(shown));
    tracks();
    if (first && ref) open(REF);
    else if (!keep && rec.transcripts.length) open(rec.transcripts[0].id);
    else if (!rec.transcripts.length) $('#meta').textContent = rec.jobs.some(active) ? 'กำลังถอดเสียง' : 'ยังไม่มีข้อความจากโมเดลใด';
  }

  // ---- highlighting ----
  function find(t) { // index of the last sentence that starts at or before t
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
    if (stopAt !== null && t >= stopAt) { stopAt = null; audio.pause(); }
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
  const toggle = () => { stopAt = null; if (audio.paused) audio.play().catch(() => {}); else audio.pause(); };
  $('#play').onclick = toggle;
  $('#rew').onclick = () => { audio.currentTime -= 5; };
  $('#fwd').onclick = () => { audio.currentTime += 5; };
  $('#rate').onchange = (e) => { audio.playbackRate = Number(e.target.value); };
  seek.oninput = () => { stopAt = null; audio.currentTime = Number(seek.value); };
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
      const step = e.key === 'ArrowDown' ? 1 : -1;
      let i = Math.max(cur + step, 0);
      while (list.children[i]?.hidden) i += step;
      if (segs[i]) { audio.currentTime = segs[i].start; show(i); }
    }
  });

  // ---- search ----
  const search = $('#search');
  search.oninput = () => {
    const q = search.value.trim().toLowerCase();
    matches = [];
    segs.forEach((s, i) => {
      const hit = q !== '' && !list.children[i]?.hidden && s.text.toLowerCase().includes(q);
      list.children[i]?.classList.toggle('match', hit);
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

  document.querySelectorAll('.filter').forEach((btn) => { btn.onclick = () => { filter = btn.dataset.filter; applyFilter(); }; });

  // ---- reading size ----
  const sizes = document.querySelectorAll('.size');
  const setSize = (px) => {
    document.documentElement.style.setProperty('--reading-size', `${px}px`);
    sizes.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.px === px)));
    localStorage.setItem('reading-size', px);
  };
  sizes.forEach((b) => { b.onclick = () => setSize(b.dataset.px); });
  setSize(localStorage.getItem('reading-size') || '18');

  // ---- reference actions ----
  $('#check-all').onclick = async () => {
    const left = ref.total - ref.checked;
    if (!(await confirmAction('ที่เหลือถูกทั้งหมด?', `จะถือว่าอีก ${left} ประโยคที่ยังไม่ได้ตรวจถูกต้อง CER จะคิดจากทั้งไฟล์`, 'ยืนยัน'))) return;
    const out = await send('POST', '/reference', {});
    if (out) { apply(out); open(REF); }
  };
  $('#clear-ref').onclick = async () => {
    if (!(await confirmAction('ล้างเฉลย?', 'การแก้ไขทั้งหมดของไฟล์นี้จะถูกลบ กู้คืนไม่ได้ (ข้อความของโมเดลยังอยู่)', 'ล้าง'))) return;
    if (!(await send('DELETE', '/reference'))) return;
    apply({ reference: null, scores: [] });
    shown = rec.transcripts[0].id;
    tracks();
    open(shown);
  };

  $('#add').onclick = () => transcribeMore(rid, rec.title, rec.transcripts.map((t) => t.model));
  load().then(() => subscribe((rows) => {
    const mine = rows.find((r) => r.id === rid);
    if (mine && !editing && signature(mine.jobs) !== jobsSeen) load();
  }));
})();
