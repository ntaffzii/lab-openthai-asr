// All recordings: search by name or transcript text, add models, delete.
(() => {
  const { subscribe, fill } = window.lab;
  const $ = (s) => document.querySelector(s);
  const list = $('#list'), search = $('#search');
  let timer = null;

  async function refresh() {
    const q = search.value.trim();
    const rows = await (await fetch(`/api/recordings?limit=200&q=${encodeURIComponent(q)}`)).json();
    fill(list, rows);
    $('#empty').hidden = rows.length > 0;
    $('#empty').textContent = q ? 'ไม่พบรายการที่ตรงกับคำค้น' : 'ยังไม่มีรายการ';
    const info = await (await fetch('/api/info')).json();
    $('#disk').textContent = `ใช้พื้นที่ ${(info.disk_bytes / 1048576).toFixed(0)} MB`;
  }
  search.oninput = () => { clearTimeout(timer); timer = setTimeout(refresh, 250); };
  document.addEventListener('recordings-changed', refresh);
  subscribe(() => refresh());
})();
