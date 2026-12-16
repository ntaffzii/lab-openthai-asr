// Upload with progress, then poll the job list while anything is queued or running. All text goes in via textContent.
(() => {
  const $ = (s) => document.querySelector(s);
  const input = $('#file'), start = $('#start'), error = $('#error'), list = $('#jobs'), dialog = $('#confirm');
  const MAX_SECONDS = 7200, MAX_BYTES = 2.5 * 1024 ** 3;
  let file = null, timer = null, busy = false;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const clock = (s) => new Date(Math.round(s) * 1000).toISOString().slice(11, 19);

  function pick(f) {
    file = f || null;
    error.textContent = '';
    start.disabled = !file || busy;
    $('#picked').textContent = file ? `${file.name} (${(file.size / 1048576).toFixed(1)} MB)` : 'ลากไฟล์มาวางที่นี่';
    if (!file) return;
    if (file.size > MAX_BYTES) return reject('ไฟล์ใหญ่เกิน 2.5 GB');
    // early warning only: the server checks the real length again
    const probe = new Audio(), url = URL.createObjectURL(file);
    probe.preload = 'metadata';
    probe.onloadedmetadata = () => {
      if (file !== f) return;
      if (Number.isFinite(probe.duration)) {
        $('#picked').textContent += ` · ${clock(probe.duration)}`;
        if (probe.duration > MAX_SECONDS) reject('เสียงยาวเกิน 2 ชั่วโมง');
      }
      URL.revokeObjectURL(url);
    };
    probe.onerror = () => URL.revokeObjectURL(url);
    probe.src = url;
  }
  function reject(message) { error.textContent = message; start.disabled = true; }

  $('#choose').onclick = () => input.click();
  input.onchange = () => pick(input.files[0]);
  const drop = $('#drop');
  ['dragenter', 'dragover'].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('border-primary'); }));
  ['dragleave', 'drop'].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('border-primary'); }));
  addEventListener('drop', (e) => { if (e.dataTransfer.files[0]) pick(e.dataTransfer.files[0]); });

  $('#upload').onsubmit = (e) => {
    e.preventDefault();
    if (!file || busy) return;
    busy = true;
    start.disabled = true;
    error.textContent = '';
    const body = new FormData(e.target);
    body.append('file', file, file.name);
    const box = $('#uploading'), bar = box.querySelector('[role=progressbar]'), note = box.querySelector('p');
    const set = (pct, text) => { bar.setAttribute('aria-valuenow', pct); bar.firstElementChild.style.width = `${pct}%`; note.textContent = text; };
    box.hidden = false;
    set(0, 'กำลังอัปโหลด');
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/recordings');
    xhr.upload.onprogress = (p) => {
      if (!p.lengthComputable) return;
      const pct = Math.round((p.loaded / p.total) * 100);
      set(pct, pct < 100 ? `กำลังอัปโหลด ${pct}%` : 'กำลังแปลงไฟล์เสียง');
    };
    const done = () => { busy = false; box.hidden = true; };
    xhr.onload = () => {
      done();
      if (xhr.status === 202) { input.value = ''; pick(null); refresh(); return; }
      let detail = `อัปโหลดไม่สำเร็จ (${xhr.status})`;
      try { const d = JSON.parse(xhr.responseText).detail; if (typeof d === 'string') detail = d; } catch { /* not JSON */ }
      reject(detail);
      start.disabled = false;
    };
    xhr.onerror = () => { done(); reject('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'); start.disabled = false; };
    xhr.send(body);
  };

  function row(r) {
    const li = el('li', 'py-3'), top = el('div', 'flex flex-wrap items-center gap-3'), info = el('div', 'min-w-0 flex-1');
    info.append(el('p', 'truncate font-semibold', r.title));
    const job = r.jobs[r.jobs.length - 1];
    const status = !job ? '' : job.status === 'queued' ? 'อยู่ในคิว' : job.status === 'running'
      ? (job.pieces_total ? `กำลังถอด ชิ้น ${job.pieces_done + 1 > job.pieces_total ? job.pieces_total : job.pieces_done + 1} จาก ${job.pieces_total}` : 'กำลังเตรียมเสียง')
      : job.status === 'done' ? 'เสร็จ' : `ผิดพลาด: ${job.error || ''}`;
    const when = new Date(r.created_at).toLocaleString('th-TH', { dateStyle: 'medium', timeStyle: 'short' });
    info.append(el('p', `text-sm break-words ${job && job.status === 'error' ? 'text-destructive' : 'text-muted-foreground'}`,
      `${clock(r.duration_s)} · ${when} · ${status}${r.note ? ` · ${r.note}` : ''}`));
    top.append(info);
    if (job && job.status === 'done') {
      const a = el('a', 'btn', 'ดูข้อความ');
      a.dataset.variant = 'outline'; a.dataset.size = 'sm'; a.href = `/recordings/${r.id}`;
      top.append(a);
    }
    const del = el('button', 'btn', 'ลบ');
    del.type = 'button'; del.dataset.variant = 'ghost'; del.dataset.size = 'sm';
    del.setAttribute('aria-label', `ลบ ${r.title}`);
    del.onclick = () => {
      dialog.querySelector('p').textContent = `${r.title} — ลบทั้งไฟล์เสียงและข้อความ กู้คืนไม่ได้`;
      dialog.returnValue = 'no';
      dialog.onclose = async () => {
        if (dialog.returnValue !== 'yes') return;
        await fetch(`/api/recordings/${r.id}`, { method: 'DELETE' });
        refresh();
      };
      dialog.showModal();
    };
    top.append(del);
    li.append(top);
    if (job && job.status === 'running' && job.pieces_total) {
      const bar = el('div', 'bg-muted mt-2 h-1.5 overflow-hidden rounded-full'), fill = el('div', 'bg-primary h-full');
      fill.style.width = `${Math.round((job.pieces_done / job.pieces_total) * 100)}%`;
      bar.append(fill);
      li.append(bar);
    }
    return li;
  }

  let shown = '';
  async function refresh() {
    clearTimeout(timer);
    let active = true;
    try {
      const rows = await (await fetch('/api/recordings')).json();
      const snapshot = JSON.stringify(rows);
      if (snapshot !== shown) { // rebuild only on change, so keyboard focus and screen readers are left alone
        shown = snapshot;
        list.replaceChildren(...rows.map(row));
        $('#empty').hidden = rows.length > 0;
      }
      active = rows.some((r) => r.jobs.some((j) => j.status === 'queued' || j.status === 'running'));
    } catch { /* server restarting: try again */ }
    if (active) timer = setTimeout(refresh, 1500);
  }
  refresh();
})();
