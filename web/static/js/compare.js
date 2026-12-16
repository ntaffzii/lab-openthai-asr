// Two transcripts side by side (the server aligns them), differences marked like proof-reading.
(() => {
  const { el, clock, label } = window.lab;
  const $ = (s) => document.querySelector(s);
  const rid = $('#cmp').dataset.rid, api = `/api/recordings/${rid}`;
  const left = $('#left'), right = $('#right'), rows = $('#rows'), audio = $('#audio');
  let scores = [], at = -1;

  const cell = (chunks, name) => {
    const p = el('p', 'reading min-w-0');
    p.lang = 'th';
    for (const [text, tag] of chunks) p.append(tag ? el('span', `diff-${tag}`, text) : text);
    if (!chunks.length) p.append(el('span', 'text-muted-foreground', '(ไม่มี)'));
    const box = el('div', 'min-w-0');
    box.append(el('span', 'text-muted-foreground text-xs md:hidden', name), p);
    return box;
  };

  async function draw() {
    at = -1;
    $('#summary').textContent = 'กำลังเทียบ';
    const res = await fetch(`${api}/compare?a=${left.value}&b=${right.value}`);
    if (!res.ok) { $('#summary').textContent = `เทียบไม่สำเร็จ (${res.status})`; return; }
    const out = await res.json();
    const names = [left.selectedOptions[0].textContent, right.selectedOptions[0].textContent];
    rows.replaceChildren(...out.rows.map((r) => {
      const li = el('li', 'compare-row grid gap-x-6 gap-y-1 py-2 md:grid-cols-[5.5rem_1fr_1fr]');
      const time = el('button', 'text-muted-foreground justify-self-start font-mono text-xs leading-8 tabular-nums', clock(r.start));
      time.type = 'button';
      time.setAttribute('aria-label', `เล่นตั้งแต่ ${clock(r.start)}`);
      time.onclick = () => { audio.currentTime = r.start; audio.play().catch(() => {}); };
      li.append(time, cell(r.left, names[0]), cell(r.right, names[1]));
      if ([...r.left, ...r.right].some(([, tag]) => tag)) li.dataset.diff = '1';
      return li;
    }));
    const marks = [left.value, right.value].map((v) => scores.find((s) => s.transcript_id === v)).filter(Boolean)
      .map((s) => `CER ${label(s.model)} ${s.cer.toFixed(2)}%`);
    const referenced = left.value === 'reference' || right.value === 'reference';
    const differs = rows.querySelector('li[data-diff]') !== null;
    const amount = differs && out.difference === 0 ? 'น้อยกว่า 0.1' : out.difference;
    $('#summary').textContent = [`ต่างกัน ${amount}% ของตัวอักษร`, ...(referenced ? marks : [])].join(' · ');
  }

  $('#next').onclick = () => {
    const list = [...rows.querySelectorAll('li[data-diff]')];
    if (!list.length) return;
    at = (at + 1) % list.length;
    list[at].scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    list[at].querySelector('button').focus({ preventScroll: true });
  };
  left.onchange = right.onchange = draw;

  (async () => {
    const rec = await (await fetch(api)).json();
    const ref = await (await fetch(`${api}/reference`)).json();
    scores = ref.scores;
    const count = {};
    const options = rec.transcripts.map((t) => {
      count[t.model] = (count[t.model] || 0) + 1;
      return [t.id, count[t.model] > 1 ? `${label(t.model)} (${count[t.model]})` : label(t.model)];
    });
    if (ref.reference) options.unshift(['reference', 'เฉลย']);
    for (const select of [left, right]) select.replaceChildren(...options.map(([value, text]) => new Option(text, value)));
    if (options.length < 2) { $('#summary').textContent = 'ต้องมีอย่างน้อยสองผล (ถอดด้วยโมเดลอื่น หรือแก้เป็นเฉลยก่อน)'; return; }
    right.selectedIndex = 1;
    draw();
  })();
})();
