// Choose or record audio, pick models, upload with progress; recent jobs update live.
(() => {
  const { clock, subscribe, markAvailable, confirmAction, fill } = window.lab;
  const $ = (s) => document.querySelector(s);
  const form = $('#upload'), input = $('#file'), start = $('#start'), error = $('#error'), list = $('#jobs'), record = $('#record');
  const MAX_SECONDS = 7200, MAX_BYTES = 2.5 * 1024 ** 3;
  let file = null, seconds = null, busy = false, speeds = {}, recorded = null;
  // a recording exists only in this page until it is uploaded
  const unsent = () => file && file === recorded;
  const mayReplace = async () => !unsent() || confirmAction('ทิ้งเสียงที่อัดไว้?', 'เสียงนี้ยังส่งไม่เสร็จ ถ้าใช้เสียงใหม่แทน เสียงเดิมจะหายและกู้คืนไม่ได้', 'ทิ้ง');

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
  input.onchange = async () => { if (await mayReplace()) pick(input.files[0]); else input.value = ''; };
  form.addEventListener('change', (e) => { if (e.target.name === 'models') ready(); });
  const drop = $('#drop');
  ['dragenter', 'dragover'].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('border-primary'); }));
  ['dragleave', 'drop'].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('border-primary'); }));
  addEventListener('drop', async (e) => { const f = e.dataTransfer.files[0]; if (f && await mayReplace()) pick(f); });

  // ---- microphone ----
  // Peak amplitude (0..1) below this counts as silence. Calibration value: adjust per microphone.
  const QUIET_PEAK = 0.01;
  const QUIET_TEXT = 'ยังไม่ได้ยินเสียง ตรวจว่าไมค์ไม่ได้ปิดเสียงอยู่และเลือกถูกตัว';
  const MIC_ERRORS = {
    NotAllowedError: 'ไม่ได้รับอนุญาตให้ใช้ไมค์ ตรวจสิทธิ์ในเบราว์เซอร์ หรือการตั้งค่าความเป็นส่วนตัวของ Windows',
    NotFoundError: 'ไม่พบไมค์ ตรวจว่าเสียบไมค์อยู่',
    NotReadableError: 'ใช้ไมค์ไม่ได้ อาจมีโปรแกรมอื่นใช้อยู่',
  };
  const mic = $('#mic'), [micName, micQuiet] = mic.querySelectorAll('p'), meter = mic.querySelector('[role=meter]');
  let recorder = null, timer = null;
  const recordText = (t) => { record.querySelector('span').textContent = t; };
  addEventListener('beforeunload', (e) => {
    if (!recorder && !unsent()) return;
    e.preventDefault();
    e.returnValue = '';
  });
  async function toggleRecording() {
    if (recorder) { recorder.stop(); return; }
    if (unsent() && !(await mayReplace())) return; // no await otherwise: the button must lock in the same click
    let stream, audio;
    record.disabled = true; // a second click during the permission prompt would start a second recorder
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      error.textContent = MIC_ERRORS[e.name] || 'ใช้ไมค์ไม่ได้ ตรวจว่าเปิดหน้านี้ผ่าน localhost';
      record.disabled = false;
      return;
    }
    const chunks = [], began = Date.now(), [track] = stream.getAudioTracks();
    let analyser, samples, lastHeard = began, heard = null; // null: the level was never measured
    const release = () => { stream.getTracks().forEach((t) => t.stop()); audio?.close(); };
    try {
      audio = new AudioContext();
      analyser = audio.createAnalyser();
      analyser.fftSize = 32768; // about 0.7 s, so throttled timers in a hidden tab still catch speech
      samples = new Float32Array(analyser.fftSize);
      audio.createMediaStreamSource(stream).connect(analyser);
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => {
        chunks.push(e.data);
        // checked here because timers are throttled in hidden tabs; stop early, the server refuses over 7200 s
        if (recorder.state === 'recording' && Date.now() - began >= (MAX_SECONDS - 5) * 1000) recorder.stop();
      };
      recorder.start(1000);
    } catch {
      recorder = null;
      release();
      error.textContent = 'เริ่มอัดเสียงไม่ได้';
      return;
    } finally {
      record.disabled = false;
    }
    recorder.onstop = () => {
      const lost = track.readyState === 'ended'; // read before release() ends the track itself
      clearInterval(timer);
      release();
      const type = recorder.mimeType || 'audio/webm';
      const ext = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm';
      const stamp = new Date().toLocaleString('sv-SE').slice(0, 16).replace(/[-: ]/g, '');
      recorder = null;
      mic.hidden = true;
      recordText('อัดจากไมค์');
      record.dataset.variant = 'outline';
      recorded = new File(chunks, `บันทึกเสียง-${stamp}.${ext}`, { type });
      // wall clock can overshoot the audio (sleeping machine): never reject a recording here, the server checks
      pick(recorded, Math.min((Date.now() - began) / 1000, MAX_SECONDS));
      error.textContent = [lost && 'ไมค์หยุดทำงานระหว่างอัด เสียงที่อัดได้อาจไม่ครบ', heard === false && QUIET_TEXT]
        .filter(Boolean).join(' · ');
    };
    track.onended = () => { if (recorder?.state === 'recording') recorder.stop(); };
    error.textContent = '';
    micName.textContent = `ไมค์: ${track.label || 'ไม่ทราบชื่อ'}`;
    micQuiet.textContent = '';
    mic.hidden = false;
    record.dataset.variant = 'destructive';
    recordText('หยุดอัด 00:00:00');
    timer = setInterval(() => {
      const now = Date.now();
      recordText(`หยุดอัด ${clock((now - began) / 1000)}`);
      if (audio.state !== 'running') return;
      analyser.getFloatTimeDomainData(samples);
      const peak = samples.reduce((max, v) => Math.max(max, Math.abs(v)), 0);
      const pct = Math.min(100, Math.round(Math.sqrt(peak) * 100));
      meter.setAttribute('aria-valuenow', pct);
      meter.firstElementChild.style.width = `${pct}%`;
      if (peak >= QUIET_PEAK) { heard = true; lastHeard = now; } else heard ||= false;
      const warning = now - lastHeard >= 5000 ? QUIET_TEXT : '';
      if (micQuiet.textContent !== warning) micQuiet.textContent = warning; // announce only on change
    }, 100);
  }
  record.onclick = toggleRecording;

  // ---- upload ----
  form.onsubmit = (e) => {
    e.preventDefault();
    if (!file || busy) return;
    busy = true;
    const sent = file;
    error.textContent = '';
    const body = new FormData(form);
    body.append('file', sent, sent.name);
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
      if (xhr.status === 202) {
        // a recording may have finished during the upload: clear only what was sent
        if (file === sent) { input.value = ''; pick(null); }
        return;
      }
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
