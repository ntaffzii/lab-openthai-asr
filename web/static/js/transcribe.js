// Choose or record audio, pick models, upload with progress; recent jobs update live.
(() => {
  const { clock, subscribe, markAvailable, fill } = window.lab;
  const $ = (s) => document.querySelector(s);
  const form = $('#upload'), input = $('#file'), start = $('#start'), error = $('#error'), list = $('#jobs'), record = $('#record');
  const MAX_SECONDS = 7200, MAX_BYTES = 2.5 * 1024 ** 3;
  let file = null, seconds = null, busy = false, speeds = {};

  const ready = () => { start.disabled = !file || busy || !form.querySelector('input[name=models]:checked'); };
  function reject(message) { error.textContent = message; file = null; ready(); }

  function estimate() {
    form.querySelectorAll('.eta').forEach((cell) => {
      const speed = speeds[cell.dataset.model];
      if (!speed) return;
      if (!seconds) { cell.textContent = `ราว ${speed} เท่าของเวลาจริง`; return; }
      const min = Math.ceil(seconds / speed / 60);
      cell.textContent = seconds / speed < 60 ? 'ไม่ถึง 1 นาที' : min < 60 ? `ราว ${min} นาที` : `ราว ${Math.floor(min / 60)} ชม. ${min % 60} นาที`;
    });
  }

  function pick(f, knownSeconds = null) {
    file = f || null;
    seconds = knownSeconds;
    error.textContent = '';
    const name = () => `${file.name} (${(file.size / 1048576).toFixed(1)} MB)`;
    $('#picked').textContent = file ? name() : 'ลากไฟล์มาวางที่นี่';
    estimate();
    ready();
    if (!file) return;
    if (file.size > MAX_BYTES) return reject('ไฟล์ใหญ่เกิน 2.5 GB');
    const show = () => {
      $('#picked').textContent = `${name()} · ${clock(seconds)}`;
      estimate();
      if (seconds > MAX_SECONDS) reject('เสียงยาวเกิน 2 ชั่วโมง');
    };
    if (seconds !== null) return show();
    // early warning and time estimate only: the server checks the real length again
    const probe = new Audio(), url = URL.createObjectURL(file);
    probe.preload = 'metadata';
    probe.onloadedmetadata = () => {
      if (file === f && Number.isFinite(probe.duration)) { seconds = probe.duration; show(); }
      URL.revokeObjectURL(url);
    };
    probe.onerror = () => URL.revokeObjectURL(url);
    probe.src = url;
  }

  $('#choose').onclick = () => input.click();
  input.onchange = () => pick(input.files[0]);
  form.addEventListener('change', (e) => { if (e.target.name === 'models') ready(); });
  const drop = $('#drop');
  ['dragenter', 'dragover'].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('border-primary'); }));
  ['dragleave', 'drop'].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('border-primary'); }));
  addEventListener('drop', (e) => { if (e.dataTransfer.files[0]) pick(e.dataTransfer.files[0]); });

  // ---- microphone ----
  let recorder = null, timer = null;
  const recordText = (t) => { record.querySelector('span').textContent = t; };
  async function toggleRecording() {
    if (recorder) { recorder.stop(); return; }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      error.textContent = e.name === 'NotAllowedError' ? 'ไม่ได้รับอนุญาตให้ใช้ไมค์' : 'ใช้ไมค์ไม่ได้ (ไม่พบไมค์ หรือไม่ได้เปิดผ่าน localhost)';
      return;
    }
    const chunks = [], began = Date.now();
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = () => {
      clearInterval(timer);
      stream.getTracks().forEach((t) => t.stop());
      const type = recorder.mimeType || 'audio/webm';
      const ext = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm';
      const stamp = new Date().toLocaleString('sv-SE').slice(0, 16).replace(/[-: ]/g, '');
      recorder = null;
      recordText('อัดจากไมค์');
      record.dataset.variant = 'outline';
      pick(new File(chunks, `บันทึกเสียง-${stamp}.${ext}`, { type }), (Date.now() - began) / 1000);
    };
    error.textContent = '';
    recorder.start(1000);
    record.dataset.variant = 'destructive';
    recordText('หยุดอัด 00:00:00');
    timer = setInterval(() => {
      const s = (Date.now() - began) / 1000;
      recordText(`หยุดอัด ${clock(s)}`);
      if (s >= MAX_SECONDS) recorder?.stop();
    }, 500);
  }
  record.onclick = toggleRecording;

  // ---- upload ----
  form.onsubmit = (e) => {
    e.preventDefault();
    if (!file || busy) return;
    busy = true;
    error.textContent = '';
    const body = new FormData(form);
    body.append('file', file, file.name);
    ready();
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
    const done = () => { busy = false; box.hidden = true; ready(); };
    xhr.onload = () => {
      done();
      if (xhr.status === 202) { input.value = ''; pick(null); return; }
      let detail = `อัปโหลดไม่สำเร็จ (${xhr.status})`;
      try { const d = JSON.parse(xhr.responseText).detail; if (typeof d === 'string') detail = d; } catch { /* not JSON */ }
      error.textContent = detail;
    };
    xhr.onerror = () => { done(); error.textContent = 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'; };
    xhr.send(body);
  };

  markAvailable(form).then((models) => {
    speeds = Object.fromEntries(models.map((m) => [m.id, m.speed]));
    estimate();
    ready();
  });
  subscribe((rows) => {
    fill(list, rows.slice(0, 5));
    $('#empty').hidden = rows.length > 0;
  });
})();
