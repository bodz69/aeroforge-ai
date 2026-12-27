'use strict';

(() => {
  const TOKEN_KEY = 'aeroforge_api_token';
  const RECENT_ART_KEY = 'aeroforge_recent_artifacts';
  const TASK_STATES = [
    'DRAFT', 'READY', 'LEASED', 'RUNNING', 'VERIFYING', 'COMPLETED', 'FAILED',
    'WAITING_APPROVAL', 'RETRY_WAIT', 'DEAD_LETTER', 'CANCELLING', 'CANCELLED', 'INTERRUPTED',
  ];
  const TERMINAL_STATES = new Set(['COMPLETED', 'FAILED', 'DEAD_LETTER', 'CANCELLED']);
  const LESSON_STATUSES = ['CANDIDATE', 'VALIDATED', 'REJECTED', 'STALE', 'REVOKED'];
  const DEFAULT_PROFILES = ['coder_primary', 'coder_qwen3_30b'];
  const STATE_TONE = {
    COMPLETED: 'ok', FAILED: 'err', DEAD_LETTER: 'err', WAITING_APPROVAL: 'warn',
    RETRY_WAIT: 'warn', CANCELLING: 'warn', INTERRUPTED: 'warn',
    RUNNING: 'info', VERIFYING: 'info', LEASED: 'info', READY: 'info',
  };
  const LESSON_TONE = { VALIDATED: 'ok', CANDIDATE: 'info', STALE: 'warn', REJECTED: 'err', REVOKED: 'err' };
  const VERDICT_TONE = { PASS: 'pass', FAIL: 'fail', NOT_VERIFIED: 'warn' };

  const $ = (id) => document.getElementById(id);
  const [appEl, authDot, authLabel, authModal, authInput, authReason] =
    ['app', 'auth-dot', 'auth-label', 'auth-modal', 'auth-input', 'auth-reason'].map($);
  let refreshTimer = null;
  let routeGen = 0;

  // --- DOM helpers (never uses innerHTML or inline styles) ---
  function h(tag, props, ...children) {
    const el = document.createElement(tag);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v === undefined || v === null || v === false) continue;
        if (k === 'className') el.className = v;
        else if (k === 'text') el.textContent = String(v);
        else if (k === 'ariaLabel') el.setAttribute('aria-label', String(v));
        else if (k === 'dataset') Object.entries(v).forEach(([dk, dv]) => { el.dataset[dk] = String(dv); });
        else if (k === 'on') Object.entries(v).forEach(([ev, fn]) => el.addEventListener(ev, fn));
        else if (k in el && k !== 'list' && k !== 'type') el[k] = v;
        else el.setAttribute(k, v === true ? '' : String(v));
      }
    }
    for (const c of children.flat()) {
      if (c !== null && c !== undefined && c !== false) {
        el.appendChild(typeof c === 'string' || typeof c === 'number' ? document.createTextNode(String(c)) : c);
      }
    }
    return el;
  }

  const btn = (text, cls, onClick, extra) => h('button', { type: 'button', className: `btn ${cls}`, text, on: onClick ? { click: onClick } : null, ...extra });
  const link = (href, text, cls = '') => h('a', { href, className: cls, text });
  const badge = (text, kind = 'muted') => h('span', { className: `badge badge-${kind}`, text });
  const noticeBox = (msg, kind = 'err') => h('p', { className: `notice notice-${kind}`, text: msg });
  const emptyBox = (msg) => h('div', { className: 'empty-state', text: msg });
  const td = (content, className) => ({ td: h('td', { className }, content) });
  const code = (text, title) => h('code', { text: text || '—', title });
  const card = (title, ...body) => h('section', { className: 'card' },
    title ? h('h2', { className: 'section-title', text: title }) : null, ...body);
  const kvGrid = (items) => h('div', { className: 'kv-grid' }, items.map(([k, v]) => (
    h('div', { className: 'kv-item' }, h('span', { className: 'kv-key', text: k }), h('div', { className: 'kv-val' }, v))
  )));
  const renderTable = (headers, rows) => (!rows.length ? emptyBox('Không có dữ liệu.') : h('div', { className: 'table-wrap' },
    h('table', { className: 'table' },
      h('thead', null, h('tr', null, headers.map((col) => h('th', { text: col })))),
      h('tbody', null, rows.map((cells) => h('tr', null, cells.map((c) => (c && c.td ? c.td : h('td', null, c)))))),
    )));

  // --- Auth & API client ---
  const getToken = () => { try { return sessionStorage.getItem(TOKEN_KEY) || ''; } catch { return ''; } };
  function setToken(val) {
    try { const t = (val || '').trim(); if (t) sessionStorage.setItem(TOKEN_KEY, t); else sessionStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
    updateAuthUI();
  }
  function updateAuthUI() {
    const has = Boolean(getToken());
    authDot.className = `status-dot ${has ? 'dot-ok' : 'dot-warn'}`;
    authLabel.textContent = has ? 'Đã có token' : 'Chưa có token';
  }
  function openAuthModal(reason) {
    authInput.value = getToken();
    authReason.textContent = reason || '';
    authReason.classList.toggle('hidden', !reason);
    authModal.classList.remove('hidden');
    authInput.focus();
  }
  const closeAuthModal = () => authModal.classList.add('hidden');

  async function apiFetch(path, { method = 'GET', body, noAuth = false } = {}) {
    const headers = {};
    if (!noAuth && getToken()) headers.Authorization = `Bearer ${getToken()}`;
    const init = { method, headers };
    if (body !== undefined) { headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
    const res = await fetch(path, init);
    let data = null;
    try { data = await res.json(); } catch { data = null; }
    if (res.status === 401) {
      openAuthModal(data?.error ? `Yêu cầu xác thực (401): ${data.error}` : 'Thiếu hoặc sai API token (HTTP 401).');
      throw Object.assign(new Error(data?.error || 'Yêu cầu xác thực (401)'), { status: 401 });
    }
    if (!res.ok) throw Object.assign(new Error(data?.error || `Lỗi máy chủ (HTTP ${res.status})`), { status: res.status });
    return data;
  }

  // --- Formatters ---
  function fmtBytes(n) {
    if (typeof n !== 'number' || !Number.isFinite(n)) return '—';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let v = n; let i = 0;
    while (v >= 1024 && i < 4) { v /= 1024; i += 1; }
    return `${v >= 100 || i === 0 ? v.toFixed(0) : v.toFixed(1)} ${units[i]}`;
  }
  function fmtDuration(sec) {
    if (typeof sec !== 'number' || !Number.isFinite(sec)) return '—';
    if (sec < 60) return `${Math.round(sec)} giây`;
    const m = Math.floor(sec / 60); const s = Math.round(sec % 60);
    if (m < 60) return s ? `${m} phút ${s} giây` : `${m} phút`;
    const hr = Math.floor(m / 60); const rm = m % 60;
    if (hr < 24) return rm ? `${hr} giờ ${rm} phút` : `${hr} giờ`;
    const d = Math.floor(hr / 24); const rh = hr % 24;
    return rh ? `${d} ngày ${rh} giờ` : `${d} ngày`;
  }
  function fmtTime(val) {
    if (val === null || val === undefined || val === '') return '—';
    if (typeof val === 'number' && Number.isFinite(val)) {
      const d = new Date(val * 1000);
      return Number.isNaN(d.getTime()) ? String(val) : d.toLocaleString('vi-VN');
    }
    return String(val);
  }
  const shortHash = (s) => (!s ? '—' : String(s).length > 14 ? `${String(s).slice(0, 12)}…` : String(s));
  const verdictBadge = (v) => (v ? badge(v, VERDICT_TONE[v] || 'muted') : badge('Chưa đánh giá', 'muted'));
  const admissionBadge = (a) => (a === 'ADMITTED' ? badge(a, 'ok') : a === 'REJECTED' ? badge(a, 'err') : badge('—', 'muted'));
  const stateBadge = (s) => badge(s || '—', STATE_TONE[s] || 'muted');
  const lessonBadge = (s) => badge(s || '—', LESSON_TONE[s] || 'muted');
  const numOrNull = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
  const clearTimer = () => { if (refreshTimer !== null) { clearTimeout(refreshTimer); refreshTimer = null; } };

  // --- Screen 1: Tổng quan (/api/health) ---
  function renderOverview(gen) {
    const body = h('div', { className: 'stack' }, h('p', { className: 'muted', text: 'Đang tải trạng thái hệ thống…' }));
    const btnRefresh = btn('Làm mới', 'btn-secondary btn-sm', () => load());
    appEl.replaceChildren(
      h('div', { className: 'page-header' }, h('h1', { className: 'page-title', text: 'Tổng quan hệ thống' }), btnRefresh),
      body,
    );
    const stat = (label, value, sub, tone) => h('div', { className: `stat-card stat-card-${tone}` },
      h('div', { className: 'stat-label', text: label }), h('div', { className: 'stat-value', text: value }), h('div', { className: 'stat-sub', text: sub }));

    async function load() {
      btnRefresh.disabled = true;
      try {
        const d = await apiFetch('/api/health', { noAuth: true });
        if (gen !== routeGen) return;
        const dbOk = Boolean(d?.db?.ok);
        const { disk = null, queue = null } = d || {};
        const leases = Array.isArray(d?.simulator_leases) ? d.simulator_leases : null;
        const workers = Array.isArray(d?.worker_heartbeats) ? d.worker_heartbeats : null;

        const cards = h('div', { className: 'grid-cards' },
          stat('Cơ sở dữ liệu (DB)', dbOk ? 'Hoạt động tốt' : 'Lỗi kết nối',
            dbOk ? `Chế độ nhật ký: ${d.db.journal_mode || '—'}` : (d?.db?.error || 'Không xác định'), dbOk ? 'ok' : 'err'),
          stat('Dung lượng đĩa trống', disk && typeof disk.free_percent === 'number' ? `${disk.free_percent.toFixed(1)}%` : '—',
            disk ? `${fmtBytes(disk.free_bytes)} khả dụng${disk.warn ? ' (Cảnh báo)' : ''}` : 'Không có dữ liệu', !disk ? 'info' : disk.warn ? 'warn' : 'ok'),
          stat('Độ sâu hàng đợi', queue && typeof queue.depth === 'number' ? String(queue.depth) : '—',
            queue ? 'Tác vụ đang chờ xử lý' : 'Không khả dụng khi DB lỗi', !queue ? 'warn' : queue.depth > 0 ? 'info' : 'ok'),
          stat('Tác vụ READY lâu nhất', queue ? (queue.oldest_ready_age_s == null ? 'Không có' : fmtDuration(queue.oldest_ready_age_s)) : '—',
            'Tuổi tác vụ READY lâu nhất', !queue ? 'warn' : queue.oldest_ready_age_s > 300 ? 'warn' : 'ok'),
          stat('Thuê bộ mô phỏng', leases ? `${leases.length} phiên` : '—',
            leases?.length ? leases.map((l) => `${l.resource} (${l.owner})`).join(', ') : 'Chưa có phiên mô phỏng đang giữ chỗ', leases?.length ? 'info' : 'ok'),
          stat('Sao lưu gần nhất', d?.last_backup_age_s == null ? 'Chưa có' : fmtDuration(d.last_backup_age_s),
            `Kiểm thử khôi phục: ${fmtTime(d?.last_successful_restore_test_at)}`, d?.last_backup_age_s == null ? 'warn' : 'ok'),
          stat('Mô hình suy luận', d?.model == null ? 'Chưa cấu hình' : d.model.reachable ? 'Sẵn sàng' : 'Không phản hồi',
            'Kết nối máy chủ mô hình', d?.model == null ? 'info' : d.model.reachable ? 'ok' : 'err'),
          stat('Worker hoạt động', workers ? `${workers.length} worker` : '—',
            workers?.length ? workers.map((w) => w.worker_id).join(', ') : 'Không có heartbeat', workers?.length ? 'ok' : 'warn'),
        );
        const tables = h('div', { className: 'grid-2' },
          card('Phiên thuê bộ mô phỏng (Simulator Leases)', leases?.length
            ? renderTable(['Tài nguyên', 'Chủ sở hữu', 'Hết hạn'], leases.map((l) => [code(l.resource), code(l.owner), fmtTime(l.lease_until)]))
            : emptyBox('Không có phiên thuê bộ mô phỏng đang hoạt động.')),
          card('Nhịp tim Worker (Heartbeats)', workers?.length
            ? renderTable(['Worker ID', 'Giữ chỗ đến'], workers.map((w) => [code(w.worker_id), fmtTime(w.lease_until)]))
            : emptyBox('Chưa ghi nhận worker heartbeat.')),
        );
        body.replaceChildren(cards, tables);
      } catch (err) {
        if (gen !== routeGen) return;
        body.replaceChildren(noticeBox(`Không tải được trạng thái hệ thống: ${err.message}`));
      } finally { btnRefresh.disabled = false; }
    }
    load();
  }

  // --- Screen 2: Nhiệm vụ UAV (/api/experiments) ---
  function renderExperiments(gen) {
    const formNotice = h('div', { className: 'hidden' });
    const goalInput = h('textarea', { className: 'textarea', placeholder: 'Ví dụ: Đo độ ổn định bay treo ở độ cao 10 m trong AeroForge Core…', required: true });
    const profileSelect = h('select', { className: 'select' },
      ...DEFAULT_PROFILES.map((p) => h('option', { value: p, text: p })),
      h('option', { value: '__custom__', text: 'Nhập mã profile khác…' }));
    const customProfile = h('input', { className: 'input hidden', type: 'text', placeholder: 'Khóa profile trong model registry' });
    const submitBtn = h('button', { type: 'submit', className: 'btn btn-primary', text: 'Gửi nhiệm vụ bay' });
    const autoBadge = h('span', { className: 'badge badge-info hidden', text: 'Tự làm mới mỗi 5 giây' });
    const refreshBtn = btn('Làm mới', 'btn-secondary btn-sm', () => loadList());
    const listWrap = h('div', null, h('p', { className: 'muted', text: 'Đang tải danh sách thí nghiệm…' }));

    profileSelect.addEventListener('change', () => {
      const custom = profileSelect.value === '__custom__';
      customProfile.classList.toggle('hidden', !custom);
      customProfile.required = custom;
      if (custom) customProfile.focus();
    });

    const form = h('form', { className: 'stack' },
      h('label', { className: 'field' }, h('span', { className: 'field-label', text: 'Mục tiêu bay' }), goalInput),
      h('div', { className: 'row' },
        h('label', { className: 'field field-grow' }, h('span', { className: 'field-label', text: 'Profile mô hình' }), profileSelect), customProfile),
      h('div', { className: 'row-between' }, h('span', { className: 'help-text', text: 'Nhiệm vụ mới sẽ tạo tác vụ READY cho worker UAV.' }), submitBtn),
      formNotice,
    );

    appEl.replaceChildren(
      h('div', { className: 'page-header' }, h('h1', { className: 'page-title', text: 'Nhiệm vụ UAV' })),
      h('div', { className: 'stack' },
        card('Khởi tạo thí nghiệm mới', form),
        card(null, h('div', { className: 'row-between' },
          h('h2', { className: 'section-title', text: 'Danh sách thí nghiệm UAV' }), h('div', { className: 'row' }, autoBadge, refreshBtn)), listWrap)),
    );

    async function loadList() {
      clearTimer();
      refreshBtn.disabled = true;
      try {
        const data = await apiFetch('/api/experiments');
        if (gen !== routeGen) return;
        const exps = Array.isArray(data?.experiments) ? data.experiments : [];
        const hasActive = exps.some((e) => !TERMINAL_STATES.has(e.state));
        autoBadge.classList.toggle('hidden', !hasActive);
        listWrap.replaceChildren(exps.length
          ? renderTable(['Mã tác vụ', 'Trạng thái', 'Chấp nhận', 'Kết luận', 'Run ID', 'Liên kết'], exps.map((e) => {
            const enc = encodeURIComponent(e.task_id);
            return [
              td(link(`#/experiments/${enc}`, e.task_id, 'mono'), 'cell-nowrap'),
              td(stateBadge(e.state), 'cell-nowrap'), td(admissionBadge(e.admission), 'cell-nowrap'),
              td(verdictBadge(e.verdict), 'cell-nowrap'), td(code(shortHash(e.run_id), e.run_id || ''), 'cell-nowrap'),
              td(h('div', { className: 'row' }, link(`#/experiments/${enc}`, 'Chi tiết', 'btn btn-secondary btn-sm'),
                link(`#/tasks/${enc}`, 'Tác vụ', 'btn btn-ghost btn-sm')), 'cell-nowrap'),
            ];
          }))
          : emptyBox('Chưa có thí nghiệm UAV nào. Hãy gửi mục tiêu bay ở biểu mẫu phía trên.'));
        if (hasActive && gen === routeGen) refreshTimer = setTimeout(loadList, 5000);
      } catch (err) {
        if (gen !== routeGen) return;
        autoBadge.classList.add('hidden');
        listWrap.replaceChildren(noticeBox(`Không tải được danh sách thí nghiệm: ${err.message}`));
      } finally { refreshBtn.disabled = false; }
    }

    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const goal = goalInput.value.trim();
      const profile = (profileSelect.value === '__custom__' ? customProfile.value : profileSelect.value).trim();
      if (!goal || !profile) { formNotice.className = ''; formNotice.replaceChildren(noticeBox('Vui lòng nhập đầy đủ Mục tiêu bay và Profile.', 'warn')); return; }
      submitBtn.disabled = true; formNotice.className = 'hidden';
      try {
        const res = await apiFetch('/api/experiments', { method: 'POST', body: { goal, profile } });
        if (gen !== routeGen) return;
        const tid = res?.task_id || ''; const enc = encodeURIComponent(tid);
        formNotice.className = '';
        formNotice.replaceChildren(h('div', { className: 'notice notice-ok row-between' },
          h('span', null, 'Đã tạo nhiệm vụ UAV với mã tác vụ: ', code(tid)),
          h('div', { className: 'row' }, link(`#/experiments/${enc}`, 'Xem thí nghiệm', 'btn btn-secondary btn-sm'),
            link(`#/tasks/${enc}`, 'Xem tác vụ', 'btn btn-ghost btn-sm'))));
        goalInput.value = '';
        loadList();
      } catch (err) {
        if (gen !== routeGen) return;
        formNotice.className = ''; formNotice.replaceChildren(noticeBox(`Không gửi được nhiệm vụ: ${err.message}`));
      } finally { submitBtn.disabled = false; }
    });
    loadList();
  }

  // --- Screen 3: Chi tiết thí nghiệm & Canvas plots ---
  function extractHomeAndWaypoints(contract) {
    const home = { north: 0, east: 0 };
    const waypoints = [];
    if (!contract || typeof contract !== 'object') return { home, waypoints };
    const src = contract.inputs && typeof contract.inputs === 'object' && !Array.isArray(contract.inputs) ? contract.inputs : contract;
    const readNE = (o) => {
      if (!o || typeof o !== 'object') return null;
      const n = numOrNull(o.north) ?? numOrNull(o.north_m) ?? numOrNull(o.n);
      const e = numOrNull(o.east) ?? numOrNull(o.east_m) ?? numOrNull(o.e);
      return n !== null && e !== null ? { north: n, east: e, label: o.name || o.label || o.id || null } : null;
    };
    const hp = readNE(src.home) || readNE(contract.home);
    if (hp) { home.north = hp.north; home.east = hp.east; }
    const rawWps = Array.isArray(src.waypoints) ? src.waypoints
      : Array.isArray(contract.waypoints) ? contract.waypoints
        : Array.isArray(src.mission?.waypoints) ? src.mission.waypoints : [];
    rawWps.forEach((wp, i) => { const pt = readNE(wp); if (pt) waypoints.push({ ...pt, label: pt.label ? String(pt.label) : `WP${i + 1}` }); });
    const target = readNE(src.target);
    if (target && !waypoints.length) waypoints.push({ ...target, label: target.label ? String(target.label) : 'Đích' });
    const tn = numOrNull(src.target_north) ?? numOrNull(src.target_north_m);
    const te = numOrNull(src.target_east) ?? numOrNull(src.target_east_m);
    if (tn !== null && te !== null && !waypoints.length) waypoints.push({ north: tn, east: te, label: 'Đích' });
    return { home, waypoints };
  }

  function niceStep(raw) {
    if (!Number.isFinite(raw) || raw <= 0) return 1;
    const base = 10 ** Math.floor(Math.log10(raw));
    const f = raw / base;
    return f <= 1 ? base : f <= 2 ? 2 * base : f <= 5 ? 5 * base : 10 * base;
  }

  function altColor(alt, minAlt, maxAlt) {
    if (alt === null) return '#64748b';
    const stops = [[29, 78, 216], [13, 148, 136], [217, 119, 6], [220, 38, 38]];
    const t = maxAlt > minAlt ? Math.max(0, Math.min(1, (alt - minAlt) / (maxAlt - minAlt))) : 0.5;
    const s = t * (stops.length - 1); const i = Math.min(stops.length - 2, Math.floor(s)); const f = s - i;
    const c = [0, 1, 2].map((k) => Math.round(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * f));
    return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
  }

  function prepCanvas(canvas, w, hPx) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(hPx * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, w, hPx);
    return ctx;
  }

  function dot(ctx, x, y, r, fill, stroke, lw = 2) {
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
  }

  function drawPlotFrame(ctx, box, xR, yR, xTitle, yTitle, toX, toY, stepX, stepY, hPx) {
    const { left, top, right, bottom, plotW, plotH } = box;
    ctx.strokeStyle = '#e5e7eb'; ctx.lineWidth = 1; ctx.fillStyle = '#475569'; ctx.font = '11px monospace';
    for (let xv = Math.ceil(xR[0] / stepX) * stepX; xv <= xR[1] + stepX * 1e-6; xv += stepX) {
      const x = toX(xv); if (x < left - 1 || x > right + 1) continue;
      ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke();
      ctx.textAlign = 'center'; ctx.fillText(Math.abs(xv) < 1e-6 ? '0' : Number(xv.toFixed(2)).toString(), x, bottom + 15);
    }
    for (let yv = Math.ceil(yR[0] / stepY) * stepY; yv <= yR[1] + stepY * 1e-6; yv += stepY) {
      const y = toY(yv); if (y < top - 1 || y > bottom + 1) continue;
      ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke();
      ctx.textAlign = 'right'; ctx.fillText(Math.abs(yv) < 1e-6 ? '0' : Number(yv.toFixed(2)).toString(), left - 6, y + 4);
    }
    ctx.strokeStyle = '#94a3b8'; ctx.strokeRect(left, top, plotW, plotH);
    ctx.fillStyle = '#334155'; ctx.font = '600 12px sans-serif'; ctx.textAlign = 'center';
    ctx.fillText(xTitle, left + plotW / 2, hPx - 8);
    ctx.save(); ctx.translate(15, top + plotH / 2); ctx.rotate(-Math.PI / 2); ctx.fillText(yTitle, 0, 0); ctx.restore();
  }

  function drawTrajectoryPlot(canvas, telemetry, home, waypoints) {
    const W = 600; const H = 440;
    const ctx = prepCanvas(canvas, W, H);
    const box = { left: 58, top: 22, plotW: 454, plotH: 374, right: 512, bottom: 396 };
    const valid = telemetry.filter((p) => numOrNull(p.north) !== null && numOrNull(p.east) !== null);
    if (!valid.length && !waypoints.length) {
      ctx.fillStyle = '#64748b'; ctx.font = '13px sans-serif'; ctx.textAlign = 'center';
      ctx.fillText('Chưa có dữ liệu quỹ đạo telemetry (north/east).', W / 2, H / 2); return;
    }

    const allE = [home.east, ...waypoints.map((w) => w.east), ...valid.map((p) => p.east)];
    const allN = [home.north, ...waypoints.map((w) => w.north), ...valid.map((p) => p.north)];
    const minE = Math.min(...allE); const maxE = Math.max(...allE);
    const minN = Math.min(...allN); const maxN = Math.max(...allN);
    const scale = Math.min(box.plotW / Math.max((maxE - minE) * 1.28, 2), box.plotH / Math.max((maxN - minN) * 1.28, 2));
    const midE = (minE + maxE) / 2; const midN = (minN + maxN) / 2;
    const toX = (e) => box.left + box.plotW / 2 + (e - midE) * scale;
    const toY = (n) => box.top + box.plotH / 2 - (n - midN) * scale;
    const visE = [midE - box.plotW / (2 * scale), midE + box.plotW / (2 * scale)];
    const visN = [midN - box.plotH / (2 * scale), midN + box.plotH / (2 * scale)];
    const step = niceStep(Math.max(visE[1] - visE[0], visN[1] - visN[0]) / 5);

    drawPlotFrame(ctx, box, visE, visN, 'Đông (m)', 'Bắc (m)', toX, toY, step, step, H);
    ctx.strokeStyle = '#cbd5e1';
    if (visE[0] <= 0 && visE[1] >= 0) { ctx.beginPath(); ctx.moveTo(toX(0), box.top); ctx.lineTo(toX(0), box.bottom); ctx.stroke(); }
    if (visN[0] <= 0 && visN[1] >= 0) { ctx.beginPath(); ctx.moveTo(box.left, toY(0)); ctx.lineTo(box.right, toY(0)); ctx.stroke(); }

    ctx.save(); ctx.beginPath(); ctx.rect(box.left, box.top, box.plotW, box.plotH); ctx.clip();
    if (waypoints.length > 1) {
      ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = 'rgba(124, 58, 237, 0.45)'; ctx.lineWidth = 1.5;
      ctx.beginPath(); waypoints.forEach((wp, i) => (i === 0 ? ctx.moveTo(toX(wp.east), toY(wp.north)) : ctx.lineTo(toX(wp.east), toY(wp.north))));
      ctx.stroke(); ctx.restore();
    }

    const alts = telemetry.map((p) => numOrNull(p.rel_alt)).filter((v) => v !== null);
    const minAlt = alts.length ? Math.min(...alts) : 0; const maxAlt = alts.length ? Math.max(...alts) : 0;
    ctx.lineWidth = 2.5; ctx.lineCap = 'round';
    let prev = null;
    for (const pt of telemetry) {
      const n = numOrNull(pt.north); const e = numOrNull(pt.east);
      if (n === null || e === null) { prev = null; continue; }
      const x = toX(e); const y = toY(n); const alt = numOrNull(pt.rel_alt);
      if (prev) {
        const segAlt = alt !== null && prev.alt !== null ? (alt + prev.alt) / 2 : (alt ?? prev.alt);
        ctx.strokeStyle = altColor(segAlt, minAlt, maxAlt);
        ctx.beginPath(); ctx.moveTo(prev.x, prev.y); ctx.lineTo(x, y); ctx.stroke();
      }
      prev = { x, y, alt };
    }
    if (valid.length) {
      dot(ctx, toX(valid[0].east), toY(valid[0].north), 4, '#0f172a');
      dot(ctx, toX(valid[valid.length - 1].east), toY(valid[valid.length - 1].north), 5, '#ffffff', '#0f172a', 2);
    }
    ctx.font = '600 11px sans-serif'; ctx.textAlign = 'left';
    for (const wp of waypoints) {
      const x = toX(wp.east); const y = toY(wp.north);
      dot(ctx, x, y, 5.5, '#7c3aed'); dot(ctx, x, y, 2, '#ffffff');
      ctx.fillStyle = '#5b21b6'; ctx.fillText(wp.label, x + 8, y + 4);
    }
    const hx = toX(home.east); const hy = toY(home.north);
    dot(ctx, hx, hy, 7, '#16a34a', '#ffffff', 2);
    ctx.fillStyle = '#ffffff'; ctx.font = '700 9px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('H', hx, hy + 3);
    ctx.fillStyle = '#166534'; ctx.font = '600 11px sans-serif'; ctx.textAlign = 'left'; ctx.fillText('Home', hx + 9, hy - 4);
    ctx.restore();

    const barX = box.right + 18; const barY = box.top + 40; const barW = 14; const barH = 180;
    for (let i = 0; i < barH; i += 1) {
      ctx.fillStyle = alts.length ? altColor(minAlt + (1 - i / (barH - 1)) * (maxAlt - minAlt), minAlt, maxAlt) : '#94a3b8';
      ctx.fillRect(barX, barY + i, barW, 1.5);
    }
    ctx.strokeStyle = '#94a3b8'; ctx.lineWidth = 1; ctx.strokeRect(barX, barY, barW, barH);
    ctx.fillStyle = '#0f172a'; ctx.font = '700 11px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('Bắc ↑', barX + 18, box.top + 12);
    ctx.fillStyle = '#334155'; ctx.font = '600 11px sans-serif'; ctx.textAlign = 'left'; ctx.fillText('Độ cao', barX - 2, barY - 12);
    ctx.font = '11px monospace'; ctx.fillStyle = '#475569';
    if (alts.length) {
      ctx.fillText(`${maxAlt.toFixed(1)}m`, barX + barW + 6, barY + 9);
      ctx.fillText(`${((minAlt + maxAlt) / 2).toFixed(1)}m`, barX + barW + 6, barY + barH / 2 + 4);
      ctx.fillText(`${minAlt.toFixed(1)}m`, barX + barW + 6, barY + barH);
    } else ctx.fillText('—', barX + barW + 6, barY + 9);
  }

  function drawAltitudePlot(canvas, telemetry) {
    const W = 600; const H = 220;
    const ctx = prepCanvas(canvas, W, H);
    const box = { left: 56, top: 16, right: 582, bottom: 178, plotW: 526, plotH: 162 };
    const valid = telemetry.filter((p) => numOrNull(p.t) !== null && numOrNull(p.rel_alt) !== null);
    if (!valid.length) {
      ctx.fillStyle = '#64748b'; ctx.font = '13px sans-serif'; ctx.textAlign = 'center';
      ctx.fillText('Chưa có dữ liệu độ cao theo thời gian (t / rel_alt).', W / 2, H / 2); return;
    }
    const minT = Math.min(...valid.map((p) => p.t)); const maxT = Math.max(...valid.map((p) => p.t));
    const spanT = Math.max(maxT - minT, 1);
    let minA = Math.min(...valid.map((p) => p.rel_alt)); let maxA = Math.max(...valid.map((p) => p.rel_alt));
    const padA = Math.max((maxA - minA) * 0.12, 0.5);
    minA -= padA; maxA += padA;
    const spanA = Math.max(maxA - minA, 1);
    const toX = (t) => box.left + ((t - minT) / spanT) * box.plotW;
    const toY = (a) => box.bottom - ((a - minA) / spanA) * box.plotH;
    drawPlotFrame(ctx, box, [minT, maxT], [minA, maxA], 'Thời gian (s)', 'Độ cao (m)', toX, toY, niceStep(spanT / 6), niceStep(spanA / 4), H);

    const runs = []; let cur = [];
    for (const p of telemetry) {
      const t = numOrNull(p.t); const a = numOrNull(p.rel_alt);
      if (t === null || a === null) { if (cur.length) { runs.push(cur); cur = []; } } else cur.push({ x: toX(t), y: toY(a) });
    }
    if (cur.length) runs.push(cur);
    for (const run of runs) {
      if (run.length === 1) { dot(ctx, run[0].x, run[0].y, 3, '#1d4ed8'); continue; }
      ctx.fillStyle = 'rgba(37, 99, 235, 0.12)';
      ctx.beginPath(); ctx.moveTo(run[0].x, box.bottom); run.forEach((pt) => ctx.lineTo(pt.x, pt.y));
      ctx.lineTo(run[run.length - 1].x, box.bottom); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = '#1d4ed8'; ctx.lineWidth = 2;
      ctx.beginPath(); run.forEach((pt, i) => (i === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y))); ctx.stroke();
    }
  }

  const fmtVal = (v) => (v === null || v === undefined ? '—' : typeof v === 'object' ? code(JSON.stringify(v)) : String(v));

  function renderExperimentDetail(taskId, gen) {
    const enc = encodeURIComponent(taskId);
    const body = h('div', { className: 'stack' }, h('p', { className: 'muted', text: 'Đang tải chi tiết thí nghiệm…' }));
    const refreshBtn = btn('Làm mới', 'btn-secondary btn-sm', () => load());
    appEl.replaceChildren(
      h('div', { className: 'page-header' },
        h('div', { className: 'row' }, link('#/experiments', '← Nhiệm vụ UAV', 'btn btn-secondary btn-sm'), h('h1', { className: 'page-title', text: `Chi tiết thí nghiệm: ${taskId}` })),
        h('div', { className: 'row' }, link(`#/tasks/${enc}`, 'Xem tác vụ', 'btn btn-secondary btn-sm'), refreshBtn)), body);

    async function load() {
      refreshBtn.disabled = true;
      try {
        const exp = await apiFetch(`/api/experiments/${enc}`);
        if (gen !== routeGen) return;
        const telemetry = Array.isArray(exp?.telemetry) ? exp.telemetry : [];
        const checks = Array.isArray(exp?.verification_checks) ? exp.verification_checks : [];
        const contract = exp?.contract && typeof exp.contract === 'object' ? exp.contract : null;
        const { home, waypoints } = extractHomeAndWaypoints(contract);

        const summary = card(null, kvGrid([
          ['Mã tác vụ', code(exp.task_id)], ['Run ID', code(exp.run_id)],
          ['Trạng thái', stateBadge(exp.state)], ['Chấp nhận', admissionBadge(exp.admission)], ['Kết luận', verdictBadge(exp.verdict)],
        ]));
        const trajCanvas = h('canvas', { className: 'plot-canvas plot-traj', width: 600, height: 440 });
        const altCanvas = h('canvas', { className: 'plot-canvas plot-alt', width: 600, height: 220 });
        const alts = telemetry.map((p) => numOrNull(p.rel_alt)).filter((v) => v !== null);
        const altInfo = alts.length
          ? `Mẫu: ${telemetry.length} • Cao nhất: ${Math.max(...alts).toFixed(2)} m • Thấp nhất: ${Math.min(...alts).toFixed(2)} m`
          : `Số mẫu telemetry: ${telemetry.length}`;

        let contractView = emptyBox('Chưa có hợp đồng thí nghiệm được chấp nhận.');
        if (contract) {
          const inputsObj = contract.inputs && typeof contract.inputs === 'object' && !Array.isArray(contract.inputs) ? contract.inputs : contract;
          const extra = inputsObj !== contract ? Object.entries(contract).filter(([k]) => k !== 'inputs') : [];
          const entries = Object.entries(inputsObj);
          contractView = h('div', { className: 'stack-sm' },
            extra.length ? kvGrid(extra.map(([k, v]) => [k, fmtVal(v)])) : null,
            entries.length ? renderTable(['Tham số', 'Giá trị'], entries.map(([k, v]) => [td(code(k), 'cell-nowrap'), td(fmtVal(v), 'cell-wrap')]))
              : emptyBox('Hợp đồng không có tham số đầu vào.'));
        }

        const checksView = checks.length
          ? renderTable(['Kiểm tra', 'Kết quả', 'Chi tiết'], checks.map((c) => [
            td(code(c.name), 'cell-nowrap'), td(c.ok ? badge('✓ Đạt', 'pass') : badge('✗ Không đạt', 'fail'), 'cell-nowrap'),
            td(c.detail || '—', 'cell-wrap')]))
          : emptyBox('Chưa có kết quả kiểm tra xác minh.');

        const plotsCol = h('div', { className: 'stack' },
          card('Quỹ đạo mặt bằng (Bắc / Đông — tỉ lệ 1:1)', trajCanvas, h('div', { className: 'legend-row' },
            h('span', null, h('span', { className: 'legend-swatch swatch-home' }), 'Home'),
            h('span', null, h('span', { className: 'legend-swatch swatch-wp' }), `Waypoint (${waypoints.length})`),
            h('span', null, h('span', { className: 'legend-swatch swatch-start' }), 'Điểm bắt đầu'),
            h('span', { text: 'Màu đường bay: rel_alt' }))),
          card(null, h('div', { className: 'row-between' }, h('h2', { className: 'section-title', text: 'Độ cao theo thời gian' }),
            h('span', { className: 'help-text', text: altInfo })), altCanvas),
        );
        const rightCol = h('div', { className: 'stack' },
          card('Kiểm tra xác minh (Verifier)', checksView), card('Tham số đầu vào hợp đồng (Contract Inputs)', contractView));

        body.replaceChildren(summary, h('div', { className: 'grid-exp-detail' }, plotsCol, rightCol));
        drawTrajectoryPlot(trajCanvas, telemetry, home, waypoints);
        drawAltitudePlot(altCanvas, telemetry);
      } catch (err) {
        if (gen !== routeGen) return;
        body.replaceChildren(noticeBox(`Không tải được chi tiết thí nghiệm: ${err.message}`));
      } finally { refreshBtn.disabled = false; }
    }
    load();
  }

  // --- Screen 4: Tác vụ (/api/tasks) ---
  function renderTasks(gen) {
    const stateSel = h('select', { className: 'select select-inline', ariaLabel: 'Lọc theo trạng thái' },
      h('option', { value: '', text: 'Tất cả trạng thái' }), ...TASK_STATES.map((s) => h('option', { value: s, text: s })));
    const limitSel = h('select', { className: 'select select-inline', ariaLabel: 'Giới hạn số dòng' },
      ...[25, 50, 100, 250].map((n) => h('option', { value: String(n), text: `Tối đa ${n}`, selected: n === 100 })));
    const refreshBtn = btn('Làm mới', 'btn-secondary btn-sm', () => load());
    const listWrap = h('div', null, h('p', { className: 'muted', text: 'Đang tải danh sách tác vụ…' }));
    appEl.replaceChildren(
      h('div', { className: 'page-header' }, h('h1', { className: 'page-title', text: 'Danh sách tác vụ' }), h('div', { className: 'row' }, stateSel, limitSel, refreshBtn)),
      card(null, listWrap));
    async function load() {
      refreshBtn.disabled = true;
      try {
        const params = new URLSearchParams({ limit: limitSel.value });
        if (stateSel.value) params.set('state', stateSel.value);
        const data = await apiFetch(`/api/tasks?${params}`);
        if (gen !== routeGen) return;
        const tasks = Array.isArray(data?.tasks) ? data.tasks : [];
        listWrap.replaceChildren(tasks.length
          ? renderTable(['ID', 'Dự án', 'Phiên bản yêu cầu', 'Trạng thái', 'Lần thử', 'Lỗi gần nhất', 'Thao tác'], tasks.map((t) => {
            const enc = encodeURIComponent(t.id);
            return [
              td(link(`#/tasks/${enc}`, t.id, 'mono'), 'cell-nowrap'), td(code(t.project_id), 'cell-nowrap'),
              td(code(t.requirement_version_id), 'cell-nowrap'), td(stateBadge(t.state), 'cell-nowrap'),
              td(String(t.attempt ?? 0), 'cell-nowrap'), td(t.last_error || '—', 'cell-wrap'),
              td(h('div', { className: 'row' }, link(`#/tasks/${enc}`, 'Chi tiết', 'btn btn-secondary btn-sm'),
                t.project_id === 'uav' ? link(`#/experiments/${enc}`, 'Thí nghiệm', 'btn btn-ghost btn-sm') : null), 'cell-nowrap'),
            ];
          })) : emptyBox('Không có tác vụ nào khớp bộ lọc.'));
      } catch (err) {
        if (gen !== routeGen) return;
        listWrap.replaceChildren(noticeBox(`Không tải được danh sách tác vụ: ${err.message}`));
      } finally { refreshBtn.disabled = false; }
    }
    stateSel.addEventListener('change', load); limitSel.addEventListener('change', load);
    load();
  }

  function renderTaskDetail(taskId, gen) {
    const enc = encodeURIComponent(taskId);
    const noticeArea = h('div', { className: 'hidden' });
    const body = h('div', { className: 'stack' }, h('p', { className: 'muted', text: 'Đang tải chi tiết tác vụ…' }));
    const refreshBtn = btn('Làm mới', 'btn-secondary btn-sm', () => load());
    const cancelBtn = btn('Hủy tác vụ', 'btn-danger btn-sm', null, { disabled: true });
    appEl.replaceChildren(
      h('div', { className: 'page-header' },
        h('div', { className: 'row' }, link('#/tasks', '← Danh sách tác vụ', 'btn btn-secondary btn-sm'), h('h1', { className: 'page-title', text: `Tác vụ: ${taskId}` })),
        h('div', { className: 'row' }, refreshBtn, cancelBtn)),
      noticeArea, body);
    const showNotice = (msg, kind) => { noticeArea.className = ''; noticeArea.replaceChildren(noticeBox(msg, kind)); };

    async function sendDecision(approvalId, decision, b) {
      if (!window.confirm(`Xác nhận ${decision === 'APPROVE' ? 'phê duyệt' : 'từ chối'} sự kiện #${approvalId}?`)) return;
      b.disabled = true;
      try {
        const res = await apiFetch(`/api/approvals/${encodeURIComponent(String(approvalId))}`, { method: 'POST', body: { decision } });
        if (gen !== routeGen) return;
        showNotice(`Đã ghi nhận ${res.decision} cho #${res.approval_id} bởi ${res.approver}.`, 'ok');
        load();
      } catch (err) {
        if (gen !== routeGen) return;
        showNotice(`Không gửi được quyết định: ${err.message}`, 'err');
        b.disabled = false;
      }
    }

    async function load() {
      refreshBtn.disabled = true;
      try {
        const task = await apiFetch(`/api/tasks/${enc}`);
        if (gen !== routeGen) return;
        cancelBtn.disabled = TERMINAL_STATES.has(task.state);
        const attempts = Array.isArray(task.attempts) ? task.attempts : [];
        const events = Array.isArray(task.audit_events) ? task.audit_events : [];

        const metaCard = card(null,
          h('div', { className: 'row-between' }, h('h2', { className: 'section-title', text: 'Thông tin tác vụ' }),
            task.project_id === 'uav' ? link(`#/experiments/${enc}`, 'Chi tiết thí nghiệm UAV', 'btn btn-secondary btn-sm') : null),
          kvGrid([
            ['ID', code(task.id)], ['Dự án', code(task.project_id)], ['Phiên bản yêu cầu', code(task.requirement_version_id)],
            ['Trạng thái', stateBadge(task.state)], ['Lần thử hiện tại', String(task.attempt ?? 0)], ['Lỗi gần nhất', task.last_error || '—'],
          ]));
        const attemptsCard = card(`Lịch sử thực thi (${attempts.length})`, attempts.length
          ? renderTable(['Lần thử', 'Bắt đầu', 'Kết thúc'], attempts.map((a) => [
            String(a.attempt), fmtTime(a.started_at), a.finished_at ? fmtTime(a.finished_at) : badge('Đang chạy', 'info')]))
          : emptyBox('Chưa có lượt thực thi nào.'));
        const eventsCard = card(`Nhật ký kiểm toán (${events.length})`, events.length
          ? renderTable(['ID', 'Thời điểm', 'Loại sự kiện', 'Chuyển trạng thái', 'Tác nhân / Công cụ', 'Kết quả / Đầu ra'], events.map((ev) => {
            const trans = ev.from_state || ev.to_state ? `${ev.from_state || '—'} → ${ev.to_state || '—'}` : '—';
            const canApprove = ev.event_type === 'tool.call' && (ev.outcome === 'APPROVAL_REQUIRED' || ev.outcome === 'APPROVAL_EXPIRED');
            const okB = canApprove ? btn('Phê duyệt', 'btn-ok btn-sm', (e) => sendDecision(ev.id, 'APPROVE', e.currentTarget)) : null;
            const noB = canApprove ? btn('Từ chối', 'btn-danger btn-sm', (e) => sendDecision(ev.id, 'REJECT', e.currentTarget)) : null;
            return [
              td(String(ev.id), 'cell-nowrap mono'), td(fmtTime(ev.created_at), 'cell-nowrap'),
              td(code(ev.event_type), 'cell-nowrap'), td(trans, 'cell-nowrap'),
              td(h('div', { className: 'stack-sm' }, ev.actor || '—', ev.tool ? code(ev.tool) : null), 'cell-nowrap'),
              td(h('div', { className: 'stack-sm' },
                ev.outcome ? badge(ev.outcome, canApprove ? 'warn' : 'muted') : null,
                canApprove ? h('div', { className: 'row' }, okB, noB) : null,
                ev.output ? h('pre', { className: 'output-pre', text: ev.output }) : (!ev.outcome ? '—' : null)), 'cell-wrap'),
            ];
          }))
          : emptyBox('Chưa có sự kiện kiểm toán.'));
        body.replaceChildren(metaCard, attemptsCard, eventsCard);
      } catch (err) {
        if (gen !== routeGen) return;
        body.replaceChildren(noticeBox(`Không tải được chi tiết tác vụ: ${err.message}`));
      } finally { refreshBtn.disabled = false; }
    }

    cancelBtn.addEventListener('click', async () => {
      if (!window.confirm(`Bạn có chắc chắn muốn hủy tác vụ "${taskId}"?`)) return;
      cancelBtn.disabled = true;
      try {
        const res = await apiFetch(`/api/tasks/${enc}/cancel`, { method: 'POST' });
        if (gen !== routeGen) return;
        showNotice(`Đã yêu cầu hủy tác vụ ${res.id}. Trạng thái: ${res.state}.`, 'ok');
        load();
      } catch (err) {
        if (gen !== routeGen) return;
        showNotice(`Không thể hủy tác vụ: ${err.message}`, 'err');
        cancelBtn.disabled = false;
      }
    });
    load();
  }

  // --- Screen 5: Artifacts (/api/artifacts/:id/...) ---
  const getRecentArts = () => { try { const a = JSON.parse(sessionStorage.getItem(RECENT_ART_KEY) || '[]'); return Array.isArray(a) ? a : []; } catch { return []; } };
  const saveRecentArt = (id) => { try { sessionStorage.setItem(RECENT_ART_KEY, JSON.stringify([id, ...getRecentArts().filter((x) => x !== id)].slice(0, 8))); } catch { /* ignore */ } };

  function renderDiffPre(diffText) {
    const pre = h('pre', { className: 'diff-pre' });
    for (const line of String(diffText || '').split('\n')) {
      const cls = line.startsWith('+++') || line.startsWith('---') ? 'diff-file'
        : line.startsWith('@@') ? 'diff-hunk' : line.startsWith('+') ? 'diff-add' : line.startsWith('-') ? 'diff-del' : 'diff-ctx';
      pre.appendChild(h('span', { className: `diff-line ${cls}`, text: line }));
    }
    return pre;
  }

  function renderArtifacts(initialId, gen) {
    const idInput = h('input', { className: 'input', type: 'text', value: initialId || '', placeholder: 'Nhập mã artifact (ví dụ: a1)', required: true });
    const form = h('form', { className: 'row' }, h('div', { className: 'field-grow' }, idInput), h('button', { type: 'submit', className: 'btn btn-primary', text: 'Tải phiên bản' }));
    const recent = getRecentArts();
    const recentRow = recent.length ? h('div', { className: 'chips' }, h('span', { className: 'help-text', text: 'Gần đây:' }),
      ...recent.map((rid) => h('button', { type: 'button', className: `chip${rid === initialId ? ' chip-active' : ''}`, text: rid, on: { click: () => { location.hash = `#/artifacts/${encodeURIComponent(rid)}`; } } }))) : null;
    const workspace = h('div', { className: 'stack' });
    appEl.replaceChildren(
      h('div', { className: 'page-header' }, h('h1', { className: 'page-title', text: 'Artifacts & Phiên bản' })),
      h('div', { className: 'stack' }, h('section', { className: 'card stack-sm' }, h('h2', { className: 'section-title', text: 'Tra cứu Artifact' }), form, recentRow), workspace));
    form.addEventListener('submit', (ev) => {
      ev.preventDefault();
      const target = idInput.value.trim();
      if (!target) return;
      const next = `#/artifacts/${encodeURIComponent(target)}`;
      if (location.hash === next) loadArtifact(target); else location.hash = next;
    });

    async function loadArtifact(artifactId) {
      const enc = encodeURIComponent(artifactId);
      workspace.replaceChildren(h('p', { className: 'muted', text: `Đang tải phiên bản của "${artifactId}"…` }));
      try {
        const data = await apiFetch(`/api/artifacts/${enc}/revisions`);
        if (gen !== routeGen) return;
        saveRecentArt(artifactId);
        const revs = Array.isArray(data?.revisions) ? data.revisions : [];
        if (!revs.length) { workspace.replaceChildren(emptyBox(`Artifact "${artifactId}" chưa có phiên bản nào.`)); return; }

        const contentTitle = h('h2', { className: 'section-title', text: 'Nội dung phiên bản' });
        const contentBox = h('div', null, emptyBox('Chọn một phiên bản để xem nội dung.'));

        async function loadContent(revNum) {
          contentTitle.textContent = `Nội dung phiên bản #${revNum}`;
          contentBox.replaceChildren(h('p', { className: 'muted', text: 'Đang tải nội dung…' }));
          try {
            const cData = await apiFetch(`/api/artifacts/${enc}/revisions/${encodeURIComponent(String(revNum))}/content`);
            if (gen !== routeGen) return;
            contentBox.replaceChildren(h('pre', { className: 'code-pre', text: cData?.content ?? '' }));
          } catch (err) {
            if (gen !== routeGen) return;
            contentBox.replaceChildren(noticeBox(`Không tải được nội dung: ${err.message}`));
          }
        }

        const revCard = card(`Danh sách phiên bản (${revs.length})`,
          renderTable(['Phiên bản', 'Trạng thái', 'Content SHA-256', 'Manifest SHA-256', 'Manifest JSON', 'Thao tác'], revs.map((r) => [
            td(code(`#${r.revision}`), 'cell-nowrap'),
            td(r.status === 'FINALIZED' ? badge('FINALIZED', 'ok') : badge(r.status || 'DRAFT', 'warn'), 'cell-nowrap'),
            td(code(shortHash(r.content_sha256), r.content_sha256 || ''), 'cell-nowrap'),
            td(code(shortHash(r.manifest_sha256), r.manifest_sha256 || ''), 'cell-nowrap'),
            td(code(r.manifest_json), 'cell-wrap'),
            td(btn('Xem nội dung', 'btn-secondary btn-sm', () => loadContent(r.revision)), 'cell-nowrap'),
          ])));

        const fromSel = h('select', { className: 'select select-inline', ariaLabel: 'Từ phiên bản' }, ...revs.map((r) => h('option', { value: String(r.revision), text: `Từ #${r.revision}` })));
        const toSel = h('select', { className: 'select select-inline', ariaLabel: 'Đến phiên bản' }, ...revs.map((r) => h('option', { value: String(r.revision), text: `Đến #${r.revision}` })));
        if (revs.length >= 2) { fromSel.value = String(revs[revs.length - 2].revision); toSel.value = String(revs[revs.length - 1].revision); }
        const diffBtn = btn('So sánh', 'btn-primary btn-sm', () => loadDiff());
        const diffBox = h('div', null, emptyBox('Chọn hai phiên bản và nhấn "So sánh".'));
        async function loadDiff() {
          diffBtn.disabled = true;
          diffBox.replaceChildren(h('p', { className: 'muted', text: `Đang so sánh #${fromSel.value} → #${toSel.value}…` }));
          try {
            const dData = await apiFetch(`/api/artifacts/${enc}/diff?${new URLSearchParams({ from: fromSel.value, to: toSel.value })}`);
            if (gen !== routeGen) return;
            diffBox.replaceChildren(dData?.diff ? renderDiffPre(dData.diff) : emptyBox('Không có khác biệt giữa hai phiên bản.'));
          } catch (err) {
            if (gen !== routeGen) return;
            diffBox.replaceChildren(noticeBox(`Không tải được diff: ${err.message}`));
          } finally { diffBtn.disabled = false; }
        }
        workspace.replaceChildren(revCard, h('div', { className: 'grid-2' },
          card(null, contentTitle, contentBox),
          h('section', { className: 'card stack-sm' },
            h('div', { className: 'row-between' }, h('h2', { className: 'section-title', text: 'So sánh phiên bản (Diff)' }),
              h('div', { className: 'row' }, fromSel, toSel, diffBtn)), diffBox)));
        loadContent(revs[revs.length - 1].revision);
        if (revs.length >= 2) loadDiff();
      } catch (err) {
        if (gen !== routeGen) return;
        workspace.replaceChildren(noticeBox(`Không tải được artifact "${artifactId}": ${err.message}`));
      }
    }

    if (initialId) loadArtifact(initialId);
    else workspace.replaceChildren(emptyBox('Nhập mã artifact ở trên để xem phiên bản, nội dung và diff.'));
  }

  // --- Screen 6: Tri thức (/api/knowledge/search & /api/lessons) ---
  function renderKnowledge(gen) {
    const qInput = h('input', { className: 'input', type: 'search', placeholder: 'Nhập từ khóa tìm kiếm tri thức (ví dụ: hover)…' });
    const searchBtn = h('button', { type: 'submit', className: 'btn btn-primary', text: 'Tìm kiếm' });
    const hitsWrap = h('div', { className: 'stack-sm' }, emptyBox('Nhập từ khóa để tìm kiếm kho tri thức kèm trích dẫn nguồn.'));
    const searchForm = h('form', { className: 'row' }, h('div', { className: 'field-grow' }, qInput), searchBtn);

    let selectedStatus = '';
    const statusChips = h('div', { className: 'chips' });
    const lessonsWrap = h('div', null, h('p', { className: 'muted', text: 'Đang tải danh sách bài học…' }));

    function renderChips() {
      statusChips.replaceChildren(...[['', 'Tất cả'], ...LESSON_STATUSES.map((s) => [s, s])].map(([val, lbl]) => h('button', {
        type: 'button', className: `chip${selectedStatus === val ? ' chip-active' : ''}`, text: lbl,
        on: { click: () => { selectedStatus = val; renderChips(); loadLessons(); } },
      })));
    }
    appEl.replaceChildren(
      h('div', { className: 'page-header' }, h('h1', { className: 'page-title', text: 'Kho tri thức & Bài học' })),
      h('div', { className: 'stack' },
        h('section', { className: 'card stack-sm' }, h('h2', { className: 'section-title', text: 'Tìm kiếm tri thức' }), searchForm, hitsWrap),
        h('section', { className: 'card stack-sm' },
          h('div', { className: 'row-between' }, h('h2', { className: 'section-title', text: 'Bài học kinh nghiệm (Lessons)' }), statusChips), lessonsWrap)));

    searchForm.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const q = qInput.value.trim();
      if (!q) { hitsWrap.replaceChildren(emptyBox('Vui lòng nhập từ khóa tìm kiếm.')); return; }
      searchBtn.disabled = true;
      hitsWrap.replaceChildren(h('p', { className: 'muted', text: 'Đang tìm kiếm…' }));
      try {
        const data = await apiFetch(`/api/knowledge/search?${new URLSearchParams({ q })}`);
        if (gen !== routeGen) return;
        const hits = Array.isArray(data?.hits) ? data.hits : [];
        hitsWrap.replaceChildren(hits.length ? hits.map((hit) => {
          const src = hit.source || {}; const cit = hit.citation || {};
          return h('article', { className: 'hit-card' },
            h('div', { className: 'row-between' },
              h('div', { className: 'row' }, code(src.source_id), src.trust_tier ? badge(src.trust_tier, 'info') : null, src.uri ? code(src.uri) : null),
              h('span', { className: 'help-text mono', text: `ordinal: ${hit.ordinal ?? '—'} • bm25: ${typeof hit.bm25 === 'number' ? hit.bm25.toFixed(3) : '—'}` })),
            h('p', { className: 'hit-text', text: hit.text?.text || '—' }),
            h('div', { className: 'citation-box' },
              h('span', { className: 'sub-title', text: 'Trích dẫn (Citation)' }),
              cit.quote ? h('p', { className: 'citation-quote', text: `“${cit.quote}”` }) : null,
              h('div', { className: 'row help-text' },
                h('span', null, 'Nguồn: ', code(cit.source_version_id)), h('span', null, 'Chunk: ', code(cit.chunk_id)),
                h('span', null, 'Ký tự: ', code(`${cit.start_char ?? '—'}–${cit.end_char ?? '—'}`)),
                h('span', null, 'SHA-256: ', code(shortHash(cit.content_sha256), cit.content_sha256 || '')))));
        }) : emptyBox(`Không tìm thấy kết quả nào cho "${q}".`));
      } catch (err) {
        if (gen !== routeGen) return;
        hitsWrap.replaceChildren(noticeBox(`Lỗi tìm kiếm tri thức: ${err.message}`));
      } finally { searchBtn.disabled = false; }
    });

    async function loadLessons() {
      lessonsWrap.replaceChildren(h('p', { className: 'muted', text: 'Đang tải danh sách bài học…' }));
      try {
        const qs = selectedStatus ? `?${new URLSearchParams({ status: selectedStatus })}` : '';
        const data = await apiFetch(`/api/lessons${qs}`);
        if (gen !== routeGen) return;
        const lessons = Array.isArray(data?.lessons) ? data.lessons : [];
        lessonsWrap.replaceChildren(lessons.length
          ? renderTable(['Mã', 'Trạng thái', 'Nội dung (Claim)', 'Phạm vi', 'Độ tin cậy', 'Người tạo / Suite', 'Trích dẫn'], lessons.map((l) => {
            const cits = Array.isArray(l.citations) ? l.citations : [];
            return [
              td(code(l.lesson_id), 'cell-nowrap'), td(lessonBadge(l.status), 'cell-nowrap'),
              td(l.claim || '—', 'cell-wrap'), td(code(l.scope), 'cell-nowrap'),
              td(typeof l.confidence === 'number' ? `${Math.round(l.confidence * 100)}%` : '—', 'cell-nowrap'),
              td(h('div', { className: 'stack-sm' }, l.created_by || '—', l.regression_suite ? code(l.regression_suite) : null), 'cell-nowrap'),
              td(cits.length ? h('div', { className: 'stack-sm' }, cits.map((c) => code(`${c.version_id || '—'} (${shortHash(c.sha256)})`, c.sha256 || ''))) : '—', 'cell-nowrap'),
            ];
          }))
          : emptyBox('Không có bài học nào ở trạng thái đã chọn.'));
      } catch (err) {
        if (gen !== routeGen) return;
        lessonsWrap.replaceChildren(noticeBox(`Không tải được danh sách bài học: ${err.message}`));
      }
    }
    renderChips();
    loadLessons();
  }

  // --- Hash Router & Bootstrap ---
  const updateNav = (k) => document.querySelectorAll('.nav-link').forEach((a) => a.classList.toggle('active', a.dataset.route === k));
  const decodeSeg = (s) => { try { return decodeURIComponent(s); } catch { return s; } };

  function renderRoute() {
    clearTimer();
    const gen = ++routeGen;
    const [head = 'overview', rawSub = ''] = (location.hash || '#/overview').replace(/^#/, '').split('/').filter(Boolean);
    const sub = rawSub ? decodeSeg(rawSub) : '';
    const routes = {
      overview: () => renderOverview(gen),
      experiments: () => (sub ? renderExperimentDetail(sub, gen) : renderExperiments(gen)),
      tasks: () => (sub ? renderTaskDetail(sub, gen) : renderTasks(gen)),
      artifacts: () => renderArtifacts(sub, gen),
      knowledge: () => renderKnowledge(gen),
    };
    if (!routes[head]) { location.hash = '#/overview'; return; }
    updateNav(head);
    routes[head]();
  }

  $('auth-btn').addEventListener('click', () => openAuthModal(''));
  $('auth-close').addEventListener('click', closeAuthModal);
  $('auth-clear').addEventListener('click', () => { setToken(''); authInput.value = ''; closeAuthModal(); renderRoute(); });
  authModal.addEventListener('click', (ev) => { if (ev.target === authModal) closeAuthModal(); });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && !authModal.classList.contains('hidden')) closeAuthModal(); });
  $('auth-form').addEventListener('submit', (ev) => { ev.preventDefault(); setToken(authInput.value); closeAuthModal(); renderRoute(); });
  window.addEventListener('hashchange', renderRoute);
  updateAuthUI();
  if (!location.hash) location.hash = '#/overview'; else renderRoute();
})();
