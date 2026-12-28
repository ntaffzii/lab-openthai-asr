// Shared by the transcribe, history and viewer pages. All text reaches the page through textContent.
window.lab = (() => {
  const models = JSON.parse(document.getElementById('models').textContent);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const button = (text, variant, size = 'sm') => {
    const b = el('button', 'btn', text);
    b.type = 'button';
    b.dataset.variant = variant;
    b.dataset.size = size;
    return b;
  };
  const clock = (s) => new Date(Math.max(0, Math.floor(s)) * 1000).toISOString().slice(11, 19);
  const label = (id) => models[id]?.label || id;
  const active = (job) => job.status === 'queued' || job.status === 'running';
  const statusText = (job) => ({
    queued: 'อยู่ในคิว',
    running: job.pieces_total ? `กำลังถอด ชิ้น ${Math.min(job.pieces_done + 1, job.pieces_total)} จาก ${job.pieces_total}` : 'กำลังเตรียมเสียง',
    done: 'เสร็จ',
    cancelled: 'ยกเลิกแล้ว',
    error: `ผิดพลาด: ${job.error || ''}`,
  })[job.status];

  // a small button for one job; usable again once the request is over (the row may not change, e.g. it failed again at once)
  function jobButton(job, key, text, run) {
    const b = button(text, 'outline', 'xs');
    b.dataset.key = `${key}-${job.id}`;
    b.setAttribute('aria-label', `${text} ${label(job.model)}`);
    b.onclick = async () => {
      b.disabled = true;
      try { await run(); } finally {
        b.disabled = false;
        if (document.activeElement === document.body) b.focus(); // a disabled button loses the focus, also to the dialog
      }
    };
    return b;
  }

  // one job: "model · status" + progress bar + cancel, or resume and discard after an error
  function jobLine(job) {
    const box = el('div', 'mt-1');
    const line = el('div', 'flex flex-wrap items-center gap-2 text-sm');
    line.append(el('span', `min-w-0 break-words ${job.status === 'error' ? 'text-destructive' : 'text-muted-foreground'}`,
      `${label(job.model)} · ${statusText(job)}`));
    const drop = () => fetch(`/api/jobs/${job.id}`, { method: 'DELETE' });
    if (active(job)) line.append(jobButton(job, 'cancel', 'ยกเลิก', drop));
    if (job.status === 'error') {
      const kept = job.pieces_done > 0;
      const done = `ถอดไว้แล้ว ${job.pieces_done} จาก ${job.pieces_total} ชิ้น`;
      if (kept) line.append(el('span', 'text-muted-foreground', done));
      line.append(jobButton(job, 'retry', kept ? 'ถอดต่อ' : 'ลองใหม่', () => fetch(`/api/jobs/${job.id}/retry`, { method: 'POST' })));
      if (kept) {
        line.append(jobButton(job, 'discard', 'ทิ้ง', async () => {
          if (await confirmAction('ทิ้งงานที่ถอดค้างไว้?', `${label(job.model)} — ${done} ส่วนนี้จะถูกลบ กู้คืนไม่ได้`, 'ทิ้ง')) await drop();
        }));
      }
    }
    box.append(line);
    if (job.status === 'running' && job.pieces_total) {
      const bar = el('div', 'bg-muted mt-1 h-1.5 overflow-hidden rounded-full'), fill = el('div', 'bg-primary h-full');
      const pct = Math.round((job.pieces_done / job.pieces_total) * 100);
      bar.setAttribute('role', 'progressbar');
      bar.setAttribute('aria-label', label(job.model));
      bar.setAttribute('aria-valuenow', pct);
      fill.style.width = `${pct}%`;
      bar.append(fill);
      box.append(bar);
    }
    return box;
  }

  function subscribe(onRows) {
    const source = new EventSource('/api/events');
    source.onmessage = (e) => onRows(JSON.parse(e.data));
    return source;
  }

  function ask(dialog) {
    return new Promise((resolve) => {
      dialog.returnValue = 'no';
      dialog.onclose = () => resolve(dialog.returnValue === 'yes');
      dialog.showModal();
    });
  }

  // which engines answer right now; unavailable models get disabled, with the reason beside them
  async function markAvailable(root) {
    let list = [];
    try { list = await (await fetch('/api/models')).json(); } catch { return []; }
    for (const m of list) {
      const box = root.querySelector(`input[name=models][value="${m.id}"]`);
      if (!box) continue;
      box.disabled = !m.available;
      if (!m.available) box.checked = false;
      const off = box.closest('li').querySelector('.off');
      off.hidden = m.available;
      if (m.why) off.textContent = m.why;
      const eta = box.closest('li').querySelector('.eta'); // only on the upload form
      if (eta) eta.hidden = !m.available; // no estimate for a model that cannot run; the reason needs the room
    }
    return list;
  }

  async function transcribeMore(rid, title, already = []) {
    const dialog = document.getElementById('more');
    dialog.querySelector('p').textContent = title;
    dialog.querySelectorAll('input[name=models]').forEach((i) => { i.checked = false; });
    await markAvailable(dialog);
    dialog.querySelectorAll('li').forEach((li) => {
      li.querySelector('.had').hidden = !already.includes(li.querySelector('input').value);
    });
    if (!(await ask(dialog))) return;
    const body = new FormData(dialog.querySelector('form'));
    if (!body.has('models')) return;
    const res = await fetch(`/api/recordings/${rid}/jobs`, { method: 'POST', body });
    if (!res.ok) alert(`เริ่มถอดไม่สำเร็จ (${res.status})`);
  }

  function confirmAction(title, text, yes) {
    const dialog = document.getElementById('confirm');
    dialog.querySelector('h2').textContent = title;
    dialog.querySelector('p').textContent = text;
    dialog.querySelector('button[value=yes]').textContent = yes;
    return ask(dialog);
  }

  async function remove(r) {
    if (!(await confirmAction('ลบรายการนี้?', `${r.title} — ลบทั้งไฟล์เสียง ข้อความทุกโมเดล และเฉลย กู้คืนไม่ได้`, 'ลบ'))) return false;
    await fetch(`/api/recordings/${r.id}`, { method: 'DELETE' });
    return true;
  }

  // one recording with its jobs and actions; used by the transcribe page and the history page
  function row(r) {
    const li = el('li', 'py-3'), top = el('div', 'flex flex-wrap items-start gap-3'), info = el('div', 'min-w-0 flex-1');
    info.append(el('p', 'truncate font-semibold', r.title));
    const when = new Date(r.created_at).toLocaleString('th-TH', { dateStyle: 'medium', timeStyle: 'short' });
    const checked = r.reference ? ` · เฉลยตรวจแล้ว ${r.reference.checked}/${r.reference.total} ประโยค` : '';
    info.append(el('p', 'text-muted-foreground text-sm break-words', `${clock(r.duration_s)} · ${when}${checked}${r.note ? ` · ${r.note}` : ''}`));
    r.jobs.forEach((j) => info.append(jobLine(j)));
    const actions = el('div', 'flex flex-wrap gap-2');
    if (r.jobs.some((j) => j.status === 'done')) {
      const open = el('a', 'btn', 'ดูข้อความ');
      open.dataset.variant = 'outline';
      open.dataset.size = 'sm';
      open.dataset.key = `open-${r.id}`;
      open.href = `/recordings/${r.id}`;
      actions.append(open);
    }
    const more = button('ถอดเพิ่ม', 'ghost');
    more.dataset.key = `more-${r.id}`;
    more.onclick = () => transcribeMore(r.id, r.title, r.jobs.filter((j) => j.status === 'done').map((j) => j.model));
    const del = button('ลบ', 'ghost');
    del.dataset.key = `del-${r.id}`;
    del.setAttribute('aria-label', `ลบ ${r.title}`);
    del.onclick = () => remove(r).then((gone) => { if (gone) document.dispatchEvent(new Event('recordings-changed')); });
    actions.append(more, del);
    top.append(info, actions);
    li.append(top);
    return li;
  }

  // rebuild a list but keep keyboard focus on the same control
  function fill(list, rows, draw = row) {
    const key = document.activeElement?.dataset.key;
    list.replaceChildren(...rows.map(draw));
    if (key) list.querySelector(`[data-key="${key}"]`)?.focus();
  }

  return { el, button, clock, label, active, jobLine, subscribe, markAvailable, transcribeMore, confirmAction, fill };
})();
