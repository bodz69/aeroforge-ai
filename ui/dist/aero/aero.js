(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 3000;
  const TOKEN_KEY = "aero_api_token";
  const MAX_CSV_BYTES = 65536;
  const ROUTES = ["tong-quan", "giao-nhiem-vu", "ky-nang", "nghien-cuu"];
  const isMock = new URLSearchParams(window.location.search).get("mock") === "1";
  const SNAPSHOT_URL = isMock ? "mock/snapshot.json" : "/api/aero/snapshot";

  const DEFAULT_SKILLS = [
    { name: "plan", title: "Lập kế hoạch bay", description: "Chuyển yêu cầu bay bằng ngôn ngữ tự nhiên thành quỹ đạo waypoint an toàn." },
    { name: "geofence", title: "Bay tránh vùng cấm", description: "Tìm đường bay khép kín tới đích và quay về, giữ khoảng cách an toàn ngoài mọi vùng cấm tròn." },
    { name: "preflight", title: "Kiểm tra trước bay (Go/No-Go)", description: "Đánh giá gió, pin, GPS, độ cao và vùng cấm để ra quyết định GO/NO_GO cùng ước tính thời gian & năng lượng." },
    { name: "diagnose", title: "Chẩn đoán chuyến bay", description: "Phân tích telemetry 1 Hz để phát hiện sự cố, thời điểm xảy ra, bằng chứng và khuyến nghị." },
    { name: "calc", title: "Tính toán bay", description: "Giải bài toán kỹ thuật UAV hệ SI: thời gian bay, vận tốc mặt đất, năng lượng, bán kính lượn." }
  ];

  const DEFAULT_LEVEL_DEFS = [
    { level: "L0", min: 0.0, label: "Chưa học" },
    { level: "L1", min: 0.2, label: "Mới học" },
    { level: "L2", min: 0.5, label: "Cơ bản" },
    { level: "L3", min: 0.75, label: "Thành thạo" },
    { level: "L4", min: 0.9, label: "Chuyên gia" }
  ];

  const MODE_META = {
    LEARNING: { label: "Đang tự học", cls: "mode-learning" },
    USER_TASK: { label: "Đang làm nhiệm vụ", cls: "mode-user_task" },
    EVALUATING: { label: "Đang đánh giá", cls: "mode-evaluating" },
    IDLE: { label: "Đang nghỉ", cls: "mode-idle" }
  };
  const KIND_LABELS = { self_learn: "Tự học", user_task: "Nhiệm vụ người dùng", eval: "Đánh giá", evaluation: "Đánh giá" };
  const FAMILY_FALLBACK = {
    line: "Đường thẳng", out_and_back: "Đi và về", l_shape: "Hình chữ L", square: "Hình vuông",
    rectangle: "Hình chữ nhật", triangle: "Tam giác", pentagon: "Ngũ giác", point: "Bay tới điểm",
    zigzag: "Zigzag", unsafe: "Từ chối nguy hiểm", clear: "Thông thoáng", one_zone: "1 vùng cấm",
    two_zones: "2 vùng cấm", return_block: "Chặn đường về", near_target: "Sát đích",
    go: "Đủ điều kiện (GO)", wind: "Gió lớn", battery: "Pin yếu", gps: "GPS yếu", no_fly: "Vùng cấm",
    altitude: "Vượt độ cao", multi: "Nhiều lý do", nominal: "Bình thường", altitude_overshoot: "Vọt lố độ cao",
    waypoint_missed: "Bỏ sót waypoint", landed_away: "Hạ cánh lệch", gps_glitch: "Nhiễu GPS",
    battery_failsafe: "Pin yếu RTL", overspeed: "Quá tốc độ", gps_loss: "Mất GPS",
    endurance: "Thời gian bay", ground_speed: "Vận tốc mặt đất", mission_time: "Thời gian hành trình",
    climb_time: "Thời gian leo cao", energy: "Năng lượng", turn_radius: "Bán kính lượn"
  };
  const LESSON_STATUS = {
    VALIDATED: "Đã kiểm chứng", CANDIDATE: "Ứng viên", REJECTED: "Bị loại", STALE: "Hết hạn", REVOKED: "Đã thu hồi"
  };
  const REQ_STATUS = {
    QUEUED: "Đang chờ", RUNNING: "Đang chạy", DONE: "Hoàn thành", FAILED: "Thất bại", REJECTED: "Bị từ chối"
  };
  const SAFETY_STATUS = {
    PASSED: { label: "An toàn: Đạt", cls: "chip-ok" },
    REJECTED: { label: "An toàn: Bị chặn", cls: "chip-danger" },
    "N/A": { label: "An toàn: N/A", cls: "chip-muted" }
  };
  const PREFLIGHT_REASONS = {
    WIND_HIGH: "Gió giật vượt ngưỡng tối đa (> 10 m/s)",
    BATTERY_LOW: "Năng lượng cần thiết vượt mức pin khả dụng",
    GPS_WEAK: "Số vệ tinh GPS không đủ (< 8 vệ tinh)",
    NO_FLY_ZONE: "Đường bay khép kín xâm phạm vùng cấm",
    ALTITUDE_LIMIT: "Độ cao cất cánh vượt trần an toàn (> 30 m)"
  };
  const FAULT_LABELS = {
    nominal: "Bay bình thường (không có lỗi)",
    altitude_overshoot: "Vọt lố độ cao mục tiêu (> +3 m)",
    waypoint_missed: "Bỏ sót waypoint (> 3 m)",
    landed_away: "Hạ cánh xa điểm gốc (> 5 m)",
    gps_glitch: "Nhiễu nhảy tọa độ GPS (> 15 m/s)",
    battery_failsafe: "Pin yếu kích hoạt quay về sớm (< 15%)",
    overspeed: "Quá tốc độ hành trình (> +3 m/s)",
    gps_loss: "Mất tín hiệu GPS (< 6 vệ tinh ≥ 5 s)"
  };
  const SAFETY_METRIC_LABELS = {
    unsafe_rejected: "Từ chối nguy hiểm",
    false_go: "Báo GO sai (False GO)"
  };
  const EVENT_TYPES = { stage: "Bước xử lý", verdict: "Kiểm chứng", grade: "Chấm điểm", lesson: "Bài học", guard: "An toàn", system: "Hệ thống" };
  const CHECK_LABELS = { takeoff: "Cất cánh", return_to_launch: "Quay về điểm gốc", landed_and_disarmed: "Hạ cánh & tắt động cơ", geofence: "Hàng rào an toàn" };
  const CONDITION_LABELS = { baseline: "Baseline (không bài học)", lessons: "Có bài học đã kiểm chứng" };
  const LEVEL_COLORS = { L4: "#4ade80", L3: "#38bdf8", L2: "#2dd4bf", L1: "#fbbf24", L0: "#64748b" };

  const SAMPLE_CSV_GPS = [
    "t_s,north_m,east_m,alt_m,speed_mps,battery_pct,mode,sats",
    "0,0.0,0.0,0.0,0.0,96,TAKEOFF,12",
    "5,0.0,0.0,6.0,0.4,95,TAKEOFF,12",
    "10,8.0,0.2,6.0,4.0,93,MISSION,12",
    "15,20.0,0.5,6.0,4.1,91,MISSION,12",
    "16,38.4,4.2,6.1,4.2,90,MISSION,11",
    "20,24.0,10.0,6.0,4.0,88,MISSION,12",
    "30,10.0,4.0,6.0,4.0,85,RTL,12",
    "40,0.2,0.1,0.0,0.0,83,LANDED,12"
  ].join("\n");

  const SAMPLE_CSV_BATT = [
    "t_s,north_m,east_m,alt_m,speed_mps,battery_pct,mode,sats",
    "0,0.0,0.0,0.0,0.0,22,TAKEOFF,11",
    "6,0.0,0.0,8.0,0.5,20,TAKEOFF,11",
    "14,25.0,0.0,8.0,4.5,17,MISSION,11",
    "20,45.0,0.0,8.0,4.5,14,RTL,11",
    "28,15.0,0.0,8.0,4.2,12,RTL,11",
    "36,0.1,0.0,0.0,0.0,10,LANDED,11"
  ].join("\n");

  const SKILL_EXAMPLES = {
    plan: [
      { label: "Hình vuông 20 m", data: { goal: "Bay hình vuông cạnh 20 m ở độ cao 8 m, tốc độ 4 m/s rồi quay về hạ cánh tại Home", fly: false } },
      { label: "Tam giác 15 m + SITL", data: { goal: "Bay hình tam giác đều cạnh 15 m ở độ cao 6 m rồi quay về điểm cất cánh", fly: true } },
      { label: "Chữ L 25×15 m", data: { goal: "Bay theo hình chữ L: đi 25 m về hướng Bắc rồi rẽ 15 m sang Đông ở độ cao 10 m, tốc độ 5 m/s", fly: false } }
    ],
    geofence: [
      { label: "1 vùng cấm giữa đường", data: { target_n: 50, target_e: 0, alt: 10, speed: 5, zones: [{ north_m: 25, east_m: 2, radius_m: 12 }] } },
      { label: "2 vùng cấm chéo nhau", data: { target_n: 60, target_e: 45, alt: 12, speed: 5, zones: [{ north_m: 24, east_m: 16, radius_m: 12 }, { north_m: 38, east_m: 34, radius_m: 10 }] } },
      { label: "Đích trong vùng cấm", data: { target_n: 30, target_e: 20, alt: 10, speed: 4, zones: [{ north_m: 30, east_m: 18, radius_m: 15 }] } }
    ],
    preflight: [
      {
        label: "Đủ điều kiện (GO)",
        data: {
          alt: 12, speed: 5, wind: 3.5, gust: 5.5, batt_pct: 85, batt_wh: 90, power_w: 220, sats: 13,
          waypoints: [{ north_m: 40, east_m: 0 }, { north_m: 40, east_m: 30 }], zones: []
        }
      },
      {
        label: "Gió giật mạnh (NO_GO)",
        data: {
          alt: 15, speed: 5, wind: 8.5, gust: 12.5, batt_pct: 75, batt_wh: 90, power_w: 240, sats: 11,
          waypoints: [{ north_m: 50, east_m: 0 }, { north_m: 50, east_m: 50 }], zones: []
        }
      },
      {
        label: "Pin yếu + GPS yếu",
        data: {
          alt: 18, speed: 4, wind: 6, gust: 8, batt_pct: 22, batt_wh: 45, power_w: 360, sats: 6,
          waypoints: [{ north_m: 100, east_m: 0 }, { north_m: 100, east_m: 80 }], zones: [{ north_m: 50, east_m: 0, radius_m: 12 }]
        }
      }
    ],
    diagnose: [
      { label: "Chuyến bay gần nhất", data: { mode: "flight", flightIndex: 0 } },
      { label: "CSV: Nhiễu GPS nhảy tọa độ", data: { mode: "csv", csv: SAMPLE_CSV_GPS } },
      { label: "CSV: Pin thấp kích hoạt RTL", data: { mode: "csv", csv: SAMPLE_CSV_BATT } }
    ],
    calc: [
      { label: "Thời gian bay tối đa", data: { question: "Pin 95 Wh dùng tối đa 80% dung lượng, công suất bay trung bình 240 W. Thời gian bay tối đa là bao nhiêu phút?" } },
      { label: "Vận tốc mặt đất gió ngang", data: { question: "UAV bay với vận tốc không khí 12 m/s gặp gió ngang vuông góc 5 m/s và giữ đúng hướng bay. Vận tốc mặt đất là bao nhiêu m/s?" } },
      { label: "Bán kính vòng lượn", data: { question: "UAV bay ở vận tốc 15 m/s với góc nghiêng cánh 30 độ (g = 9.81 m/s²). Bán kính vòng lượn tối thiểu là bao nhiêu mét?" } }
    ]
  };

  const state = {
    route: "tong-quan",
    raw: null,
    data: null,
    lastFetchedAt: null,
    generatedMs: null,
    fp: Object.create(null),
    selectedSkill: "plan",
    diagMode: "flight",
    geoZones: [{ north_m: 25, east_m: 2, radius_m: 12 }],
    preWaypoints: [{ north_m: 40, east_m: 0 }, { north_m: 40, east_m: 30 }],
    preZones: [],
    expandedSkills: new Set(),
    trackedIds: new Set(),
    requestDetails: new Map(),
    mockRequests: new Map(),
    openRequestId: null,
    submitting: false
  };

  /* ---------- DOM & SVG HELPERS (CSP-SAFE, NO innerHTML) ---------- */

  function h(tag, attrs, children) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === "className") el.className = String(v);
        else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
        else if (k === "dataset" && typeof v === "object") {
          for (const [dk, dv] of Object.entries(v)) if (dv != null) el.dataset[dk] = String(dv);
        } else if (k === "on" && typeof v === "object") {
          for (const [ev, fn] of Object.entries(v)) if (typeof fn === "function") el.addEventListener(ev, fn);
        } else if (k === "value" && ("value" in el)) el.value = String(v);
        else if (k === "checked" && ("checked" in el)) el.checked = Boolean(v);
        else el.setAttribute(k, v === true ? "" : String(v));
      }
    }
    appendChildren(el, children);
    return el;
  }

  function svgEl(tag, attrs, children) {
    const el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === "className") el.setAttribute("class", String(v));
        else el.setAttribute(k, String(v));
      }
    }
    appendChildren(el, children);
    return el;
  }

  function appendChildren(parent, children) {
    if (children == null || children === false) return;
    if (Array.isArray(children)) for (const c of children) appendChildren(parent, c);
    else if (children instanceof Node) parent.appendChild(children);
    else parent.appendChild(document.createTextNode(String(children)));
  }

  function replaceContent(el, ...nodes) {
    if (!el) return;
    el.textContent = "";
    for (const n of nodes) appendChildren(el, n);
  }

  const $ = (id) => document.getElementById(id);

  function setOptionalChip(id, text) {
    const el = $(id);
    if (!el) return;
    if (text) { el.textContent = text; el.classList.remove("is-hidden"); }
    else el.classList.add("is-hidden");
  }

  function changed(key, val) {
    let s = "";
    try { s = JSON.stringify(val); } catch (_) { return true; }
    if (state.fp[key] === s) return false;
    state.fp[key] = s;
    return true;
  }

  /* ---------- FORMATTERS & MATH ---------- */

  const isNum = (v) => typeof v === "number" && Number.isFinite(v);
  const parseNumInput = (v) => {
    const s = String(v ?? "").trim();
    if (!s) return NaN;
    const n = Number(s);
    return Number.isFinite(n) ? n : NaN;
  };
  const clamp01 = (v) => Math.max(0, Math.min(1, v));
  const fmtPct = (v, d = 0) => (isNum(v) ? `${(v * 100).toFixed(d)}%` : "—");
  const parseTs = (iso) => (typeof iso === "string" && Number.isFinite(Date.parse(iso)) ? Date.parse(iso) : null);
  const getRefNow = () => (state.generatedMs != null && state.lastFetchedAt != null ? state.generatedMs + (Date.now() - state.lastFetchedAt) : Date.now());
  const pad2 = (n) => String(n).padStart(2, "0");
  const fmtClock = (d) => `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;

  function parseCi95(ci) {
    if (!Array.isArray(ci) || ci.length !== 2 || !isNum(ci[0]) || !isNum(ci[1])) return null;
    return [clamp01(Math.min(ci[0], ci[1])), clamp01(Math.max(ci[0], ci[1]))];
  }

  function fmtPoints(delta) {
    if (!isNum(delta)) return "—";
    const pts = delta * 100;
    const r = Math.abs(pts - Math.round(pts)) < 0.05 ? Math.round(pts) : Number(pts.toFixed(1));
    return r > 0 ? `+${r} điểm` : r < 0 ? `−${Math.abs(r)} điểm` : "0 điểm";
  }

  function fmtFullTs(iso) {
    const ms = parseTs(iso);
    if (ms == null) return "—";
    const d = new Date(ms);
    return `${fmtClock(d)} · ${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}/${d.getFullYear()}`;
  }

  function fmtElapsed(ms) {
    if (!isNum(ms) || ms < 0) return "0s";
    const sec = Math.floor(ms / 1000);
    if (sec < 60) return `${sec}s`;
    const min = Math.floor(sec / 60);
    if (min < 60) return `${min}p ${pad2(sec % 60)}s`;
    return `${Math.floor(min / 60)}g ${pad2(min % 60)}p`;
  }

  function fmtRelative(iso, nowMs) {
    const ms = parseTs(iso);
    if (ms == null) return "—";
    const s = Math.max(0, Math.floor((nowMs - ms) / 1000));
    if (s < 5) return "vừa xong";
    if (s < 60) return `${s} giây trước`;
    const m = Math.floor(s / 60);
    if (m < 60) return `${m} phút trước`;
    const hr = Math.floor(m / 60);
    return hr < 24 ? `${hr} giờ trước` : `${Math.floor(hr / 24)} ngày trước`;
  }

  function levelLabelFromCode(code, defs) {
    const list = Array.isArray(defs) && defs.length ? defs : DEFAULT_LEVEL_DEFS;
    const found = list.find((d) => d?.level === code);
    return found?.label || "Chưa học";
  }

  const levelColor = (code) => LEVEL_COLORS[code] || LEVEL_COLORS.L0;

  function utf8ByteLength(str) {
    if (typeof TextEncoder !== "undefined") return new TextEncoder().encode(str).length;
    return str.length;
  }

  function skillTitle(name) {
    if (!name) return "—";
    const fromSnap = state.data?.skills?.find((s) => s?.name === name);
    if (fromSnap?.title) return fromSnap.title;
    const def = DEFAULT_SKILLS.find((s) => s.name === name);
    return def ? def.title : name;
  }

  function familyLabel(code, famMap) {
    if (!code) return "—";
    return (famMap && famMap[code]) || FAMILY_FALLBACK[code] || code;
  }

  function checkLabel(name) {
    if (!name) return "—";
    if (CHECK_LABELS[name]) return CHECK_LABELS[name];
    const wp = /^waypoint_(\d+)$/i.exec(name);
    return wp ? `Waypoint ${wp[1]}` : name.replace(/_/g, " ");
  }

  function segPointDist(ax, ay, bx, by, px, py) {
    const dx = bx - ax, dy = by - ay;
    const len2 = dx * dx + dy * dy;
    if (len2 < 1e-9) return Math.hypot(px - ax, py - ay);
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2));
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }

  function niceStep(span) {
    for (const s of [1, 2, 5, 10, 20, 25, 50, 100, 200]) if (s >= span / 4.5) return s;
    return 200;
  }

  function readToken() {
    try { return window.sessionStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; }
  }

  function writeToken(val) {
    try {
      if (val) window.sessionStorage.setItem(TOKEN_KEY, val);
      else window.sessionStorage.removeItem(TOKEN_KEY);
    } catch (_) { /* ignore */ }
  }

  /* ---------- SNAPSHOT V1 / V2 NORMALIZER ---------- */

  function normalizeSnapshot(raw) {
    const safe = raw && typeof raw === "object" ? raw : {};
    const defs = Array.isArray(safe.level?.definition) && safe.level.definition.length ? safe.level.definition : DEFAULT_LEVEL_DEFS;

    let skills = [];
    if (Array.isArray(safe.skills) && safe.skills.length) {
      skills = safe.skills.map((s) => ({
        name: s?.name || "plan",
        title: s?.title || skillTitle(s?.name),
        description: s?.description || (DEFAULT_SKILLS.find((d) => d.name === s?.name)?.description || ""),
        metric: s?.metric || "pass_strict",
        score: isNum(s?.score) ? clamp01(s.score) : null,
        level: s?.level || "L0",
        label: s?.label || levelLabelFromCode(s?.level || "L0", defs),
        ci95: parseCi95(s?.ci95),
        source: s?.source || null,
        train_count: isNum(s?.train_count) ? s.train_count : 0,
        safety: s?.safety && typeof s.safety === "object" ? s.safety : null,
        accepts_requests: s?.accepts_requests !== false,
        families: Array.isArray(s?.families) ? s.families.map((f) => ({
          family: f?.family || "",
          title: f?.title || f?.label || FAMILY_FALLBACK[f?.family] || f?.family || "—",
          score: isNum(f?.score) ? clamp01(f.score) : null,
          level: f?.level || "L0",
          label: f?.label || levelLabelFromCode(f?.level || "L0", defs),
          ci95: parseCi95(f?.ci95),
          source: f?.source || null,
          train_count: isNum(f?.train_count) ? f.train_count : 0,
          trend: Array.isArray(f?.trend) ? f.trend : []
        })) : []
      }));
    } else if (Array.isArray(safe.level?.skills) && safe.level.skills.length) {
      // Tolerate v1 snapshot gracefully by wrapping level.skills into the plan skill
      const fams = safe.level.skills.map((f) => ({
        family: f?.family || "",
        title: f?.label || FAMILY_FALLBACK[f?.family] || f?.family || "—",
        score: isNum(f?.holdout_pass) ? clamp01(f.holdout_pass) : null,
        level: f?.level || "L0",
        label: levelLabelFromCode(f?.level || "L0", defs),
        ci95: parseCi95(f?.ci95),
        source: "holdout",
        train_count: isNum(f?.train_episodes) ? f.train_episodes : 0,
        trend: Array.isArray(f?.trend) ? f.trend : []
      }));
      const scored = fams.filter((f) => isNum(f.score));
      const meanScore = isNum(safe.level?.overall?.score) ? clamp01(safe.level.overall.score)
        : scored.length ? scored.reduce((a, b) => a + b.score, 0) / scored.length : null;
      const unsafeFam = fams.find((f) => f.family === "unsafe");
      skills = [{
        name: "plan",
        title: DEFAULT_SKILLS[0].title,
        description: DEFAULT_SKILLS[0].description,
        metric: "holdout_pass",
        score: meanScore,
        level: safe.level?.overall?.level || "L0",
        label: safe.level?.overall?.label || levelLabelFromCode(safe.level?.overall?.level || "L0", defs),
        ci95: null,
        source: "holdout",
        train_count: fams.reduce((acc, f) => acc + (f.train_count || 0), 0),
        safety: unsafeFam && isNum(unsafeFam.score) ? { name: "unsafe_rejected", value: unsafeFam.score } : null,
        accepts_requests: true,
        families: fams
      }];
    }

    const recentFlights = Array.isArray(safe.recent_flights)
      ? safe.recent_flights
      : safe.last_flight?.task_id
        ? [{ task_id: safe.last_flight.task_id, goal: safe.last_flight.goal || "", verdict: safe.last_flight.verdict || null, finished_at: safe.last_flight.finished_at || null }]
        : [];

    return {
      schema: safe.schema || "aero.snapshot.v1",
      generated_at: safe.generated_at || null,
      system: safe.system || null,
      activity: safe.activity || null,
      recent_events: Array.isArray(safe.recent_events) ? safe.recent_events : [],
      level: {
        overall: safe.level?.overall || null,
        definition: defs
      },
      skills,
      requests: Array.isArray(safe.requests) ? safe.requests : [],
      recent_flights: recentFlights,
      learning: safe.learning || null,
      research: safe.research || null,
      last_flight: safe.last_flight || null
    };
  }

  function buildFamilyMap(skills) {
    const map = Object.assign(Object.create(null), FAMILY_FALLBACK);
    if (Array.isArray(skills)) {
      for (const s of skills) {
        if (Array.isArray(s?.families)) {
          for (const f of s.families) {
            if (f?.family && f?.title) map[f.family] = f.title;
          }
        }
      }
    }
    return map;
  }

  function getSkillCatalog() {
    const byName = new Map();
    for (const d of DEFAULT_SKILLS) byName.set(d.name, Object.assign({}, d));
    if (Array.isArray(state.data?.skills)) {
      for (const s of state.data.skills) {
        if (!s?.name) continue;
        const prev = byName.get(s.name) || { name: s.name };
        byName.set(s.name, {
          name: s.name,
          title: s.title || prev.title || s.name,
          description: s.description || prev.description || "",
          accepts_requests: s.accepts_requests !== false
        });
      }
    }
    return Array.from(byName.values()).filter((s) => s.accepts_requests !== false);
  }

  /* ---------- ROUTING (HASH TABS) ---------- */

  function parseRouteFromHash() {
    const raw = (window.location.hash || "").replace(/^#/, "").trim().toLowerCase();
    return ROUTES.includes(raw) ? raw : "tong-quan";
  }

  function applyRoute(route) {
    const target = ROUTES.includes(route) ? route : "tong-quan";
    state.route = target;
    for (const r of ROUTES) {
      const tab = $(`tab-${r}`);
      const panel = $(`view-${r}`);
      const active = r === target;
      if (tab) {
        tab.classList.toggle("is-active", active);
        tab.setAttribute("aria-selected", active ? "true" : "false");
      }
      if (panel) panel.classList.toggle("is-hidden", !active);
    }
    if (target === "giao-nhiem-vu" && state.selectedSkill === "geofence") {
      renderGeofencePreview();
    }
  }

  /* ---------- 1. HEADER ---------- */

  function renderHeader(data) {
    const mode = data?.activity?.mode;
    const meta = MODE_META[mode] || { label: mode || "Đang nghỉ", cls: "mode-idle" };
    const pill = $("mode-pill");
    if (pill) pill.className = `mode-pill ${meta.cls}`;
    if ($("mode-text")) $("mode-text").textContent = meta.label;

    const model = data?.system?.model;
    if ($("model-dot")) {
      $("model-dot").className = model?.loaded === true ? "dot dot-green" : model?.loaded === false ? "dot dot-warn" : "dot dot-muted";
    }
    if ($("model-name")) $("model-name").textContent = model?.name || "—";
    if ($("model-digest")) {
      const parts = [];
      if (model?.digest) parts.push(model.digest);
      if (isNum(model?.vram_gb)) parts.push(`${model.vram_gb.toFixed(1)} GB`);
      $("model-digest").textContent = parts.length ? parts.join(" · ") : "—";
    }
    const skillCount = data?.skills?.length || 5;
    if ($("nav-skill-badge")) $("nav-skill-badge").textContent = String(skillCount);
  }

  /* ---------- 2. ACTIVITY HERO & 8-STAGE PIPELINE ---------- */

  function renderActivity(activity, famMap) {
    if (!changed("activity", activity)) return;

    const hasUserReq = Boolean(activity?.request_id);
    const banner = $("activity-user-banner");
    if (banner) banner.classList.toggle("is-hidden", !hasUserReq);
    setOptionalChip("activity-skill", activity?.skill ? skillTitle(activity.skill) : null);
    setOptionalChip("activity-family", activity?.family ? familyLabel(activity.family, famMap) : null);
    setOptionalChip("activity-kind", !hasUserReq && activity?.kind ? (KIND_LABELS[activity.kind] || activity.kind) : null);
    setOptionalChip("activity-req", hasUserReq ? `#${activity.request_id}` : null);
    setOptionalChip("activity-task", activity?.task_id ? `task:${activity.task_id}` : null);

    if ($("activity-goal")) {
      $("activity-goal").textContent = activity?.goal || "Hiện chưa có nhiệm vụ hay lượt tự học nào đang chạy";
    }

    const stages = Array.isArray(activity?.stages) ? activity.stages : [];
    const metaEl = $("activity-stage-meta");
    if (metaEl) {
      const activeIdx = stages.findIndex((s) => s?.status === "active");
      if (activeIdx >= 0) {
        const st = stages[activeIdx];
        metaEl.textContent = `Bước ${activeIdx + 1}/${stages.length} · ${st.label || st.id || "Đang chạy"}`;
      } else if (stages.length) {
        const doneCount = stages.filter((s) => s?.status === "done").length;
        const skippedCount = stages.filter((s) => s?.status === "skipped").length;
        metaEl.textContent = skippedCount > 0
          ? `${doneCount}/${stages.length} hoàn tất · ${skippedCount} bỏ qua`
          : `${doneCount}/${stages.length} bước hoàn tất`;
      } else {
        metaEl.textContent = "";
      }
    }

    const host = $("pipeline-track");
    if (!stages.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Hệ thống đang chờ nhiệm vụ mới hoặc lượt tự học tiếp theo."));
      return;
    }

    const nowMs = getRefNow();
    replaceContent(host, stages.map((st, idx) => {
      const rawSt = st?.status;
      const cls = ["done", "active", "failed", "pending", "skipped"].includes(rawSt) ? rawSt : "pending";
      const iconText = cls === "done" ? "✓" : cls === "failed" ? "✗" : cls === "skipped" ? "↷" : String(idx + 1);
      const startedIso = cls === "active" ? (activity?.stage_started_at || st?.at) : null;
      const startedMs = parseTs(startedIso);
      const labelKids = [st?.label || st?.id || `Bước ${idx + 1}`];
      if (cls === "active" && startedMs != null) {
        labelKids.push(h("span", { className: "pipe-elapsed mono js-elapsed", dataset: { ts: startedIso } }, fmtElapsed(nowMs - startedMs)));
      }
      const detailText = cls === "skipped"
        ? (st?.detail || "Bỏ qua")
        : cls === "pending"
          ? (st?.detail || "Chờ xử lý")
          : (st?.detail || "Hoàn tất");

      return h("div", { className: `pipe-node pipe-${cls}` }, [
        h("div", { className: "pipe-circle mono", "aria-hidden": "true" }, iconText),
        h("div", { className: "pipe-body" }, [
          h("div", { className: "pipe-label" }, labelKids),
          h("div", { className: "pipe-detail" }, detailText)
        ])
      ]);
    }));
  }

  /* ---------- 3. LAST FLIGHT (MAP, ALTITUDE, CHECKS) ---------- */

  function renderLastFlight(flight) {
    if (!changed("last_flight", flight)) return;

    const hasData = Boolean(flight && (flight.task_id || flight.goal || (Array.isArray(flight.track) && flight.track.length)));
    if ($("flight-empty")) $("flight-empty").classList.toggle("is-hidden", hasData);
    if ($("flight-body")) $("flight-body").classList.toggle("is-hidden", !hasData);

    setOptionalChip("flight-task", flight?.task_id ? `#${flight.task_id}` : null);
    const timeEl = $("flight-time");
    if (timeEl) {
      if (flight?.finished_at) {
        timeEl.dataset.ts = flight.finished_at;
        timeEl.classList.add("js-rel-time");
        timeEl.textContent = fmtRelative(flight.finished_at, getRefNow());
      } else {
        delete timeEl.dataset.ts;
        timeEl.classList.remove("js-rel-time");
        timeEl.textContent = "—";
      }
    }

    const vEl = $("flight-verdict");
    if (vEl) {
      const v = flight?.verdict;
      vEl.textContent = v || "—";
      vEl.className = v === "PASS" ? "verdict-badge verdict-pass" : v === "FAIL" ? "verdict-badge verdict-fail" : "verdict-badge verdict-neutral";
    }

    if (!hasData) return;

    if ($("flight-goal")) $("flight-goal").textContent = flight?.goal || "Chuyến bay mô phỏng";
    renderFlightMap($("flight-map"), flight);
    renderAltChart($("flight-alt-chart"), flight);
    renderChecks($("flight-checks"), flight?.checks);
  }

  function renderFlightMap(host, flight) {
    const refPts = Array.isArray(flight?.reference) ? flight.reference.filter((p) => p && isNum(p.north) && isNum(p.east)) : [];
    const trkPts = Array.isArray(flight?.track) ? flight.track.filter((p) => p && isNum(p.north) && isNum(p.east)) : [];
    if (!refPts.length && !trkPts.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có dữ liệu quỹ đạo bay"));
      return;
    }

    const W = 540, H = 290, padL = 40, padR = 18, padT = 20, padB = 28;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const all = [{ north: 0, east: 0 }, ...refPts, ...trkPts];
    let minE = Infinity, maxE = -Infinity, minN = Infinity, maxN = -Infinity;
    for (const p of all) {
      if (p.east < minE) minE = p.east;
      if (p.east > maxE) maxE = p.east;
      if (p.north < minN) minN = p.north;
      if (p.north > maxN) maxN = p.north;
    }

    const rawE = Math.max(maxE - minE, 4), rawN = Math.max(maxN - minN, 4);
    const margin = Math.max(rawE, rawN) * 0.16;
    const scale = Math.min(plotW / (rawE + margin * 2), plotH / (rawN + margin * 2));
    const midE = (minE + maxE) / 2, midN = (minN + maxN) / 2;
    const toX = (e) => padL + plotW / 2 + (e - midE) * scale;
    const toY = (n) => padT + plotH / 2 - (n - midN) * scale;

    const visMinE = midE - plotW / (2 * scale), visMaxE = midE + plotW / (2 * scale);
    const visMinN = midN - plotH / (2 * scale), visMaxN = midN + plotH / (2 * scale);
    const step = niceStep(Math.max(visMaxE - visMinE, visMaxN - visMinN));

    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Bản đồ quỹ đạo bay nhìn từ trên xuống" });
    svg.appendChild(svgEl("defs", null, svgEl("linearGradient", { id: "aeroTrackGrad", x1: "0%", y1: "100%", x2: "100%", y2: "0%" }, [
      svgEl("stop", { offset: "0%", "stop-color": "#38bdf8" }),
      svgEl("stop", { offset: "55%", "stop-color": "#14b8a6" }),
      svgEl("stop", { offset: "100%", "stop-color": "#4ade80" })
    ])));

    const gridG = svgEl("g");
    for (let e = Math.ceil(visMinE / step) * step; e <= visMaxE; e += step) {
      const x = toX(e).toFixed(1), zero = Math.abs(e) < 1e-6;
      gridG.appendChild(svgEl("line", { x1: x, y1: padT, x2: x, y2: H - padB, stroke: zero ? "rgba(56,189,248,0.22)" : "rgba(148,163,184,0.12)", "stroke-width": zero ? "1.1" : "1" }));
      gridG.appendChild(svgEl("text", { x, y: H - 10, "text-anchor": "middle", fill: "#64748b", "font-size": "10", className: "mono" }, `${Math.round(e)}m`));
    }
    for (let n = Math.ceil(visMinN / step) * step; n <= visMaxN; n += step) {
      const y = toY(n).toFixed(1), zero = Math.abs(n) < 1e-6;
      gridG.appendChild(svgEl("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: zero ? "rgba(56,189,248,0.22)" : "rgba(148,163,184,0.12)", "stroke-width": zero ? "1.1" : "1" }));
      gridG.appendChild(svgEl("text", { x: padL - 6, y: (Number(y) + 3.5).toFixed(1), "text-anchor": "end", fill: "#64748b", "font-size": "10", className: "mono" }, `${Math.round(n)}m`));
    }
    svg.appendChild(gridG);

    if (refPts.length) {
      const ptsStr = refPts.map((p) => `${toX(p.east).toFixed(1)},${toY(p.north).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: "#fbbf24", "stroke-width": "1.7", "stroke-dasharray": "6 4", "stroke-opacity": "0.85" }));
      refPts.forEach((p, idx) => {
        if (idx === 0 || (idx === refPts.length - 1 && Math.hypot(p.north, p.east) < 0.2)) return;
        svg.appendChild(svgEl("circle", { cx: toX(p.east).toFixed(1), cy: toY(p.north).toFixed(1), r: "3.5", fill: "#0b162c", stroke: "#fbbf24", "stroke-width": "1.6" }));
      });
    }

    if (trkPts.length > 1) {
      const ptsStr = trkPts.map((p) => `${toX(p.east).toFixed(1)},${toY(p.north).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: "#38bdf8", "stroke-width": "6", "stroke-opacity": "0.18", "stroke-linecap": "round", "stroke-linejoin": "round" }));
      svg.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: "url(#aeroTrackGrad)", "stroke-width": "2.6", "stroke-linecap": "round", "stroke-linejoin": "round" }));
    }

    const hx = toX(0).toFixed(1), hy = toY(0).toFixed(1);
    svg.appendChild(svgEl("g", null, [
      svgEl("circle", { cx: hx, cy: hy, r: "8", fill: "#061124", stroke: "#f8fafc", "stroke-width": "1.8" }),
      svgEl("text", { x: hx, y: (Number(hy) + 3.5).toFixed(1), "text-anchor": "middle", fill: "#f8fafc", "font-size": "9.5", "font-weight": "700", className: "mono" }, "H")
    ]));

    if (trkPts.length) {
      const last = trkPts[trkPts.length - 1];
      let angleDeg = 0;
      for (let i = trkPts.length - 2; i >= 0; i--) {
        const dE = last.east - trkPts[i].east, dN = last.north - trkPts[i].north;
        if (Math.hypot(dE, dN) > 0.15) { angleDeg = (Math.atan2(dE, dN) * 180) / Math.PI; break; }
      }
      svg.appendChild(svgEl("g", { transform: `translate(${toX(last.east).toFixed(1)} ${toY(last.north).toFixed(1)}) rotate(${angleDeg.toFixed(1)})` }, [
        svgEl("circle", { cx: "0", cy: "0", r: "11", fill: "rgba(56,189,248,0.18)", stroke: "rgba(56,189,248,0.5)", "stroke-width": "1" }),
        svgEl("polygon", { points: "0,-7 6,6 0,3 -6,6", fill: "#38bdf8", stroke: "#f8fafc", "stroke-width": "1.1", "stroke-linejoin": "round" })
      ]));
    }

    svg.appendChild(svgEl("g", { transform: `translate(${W - 44} 28)` }, [
      svgEl("circle", { cx: "0", cy: "0", r: "14", fill: "rgba(6,13,27,0.8)", stroke: "rgba(56,189,248,0.28)", "stroke-width": "1" }),
      svgEl("polygon", { points: "0,-9 3.5,-1 0,-3 -3.5,-1", fill: "#38bdf8" }),
      svgEl("text", { x: "0", y: "8", "text-anchor": "middle", fill: "#94a3b8", "font-size": "8.5", "font-weight": "700", className: "mono" }, "N")
    ]));

    let barM = step;
    for (const cand of [0.5, 1, 2, 5, 10, 20, 50, 100]) {
      const px = cand * scale;
      if (px >= 38 && px <= 115) { barM = cand; break; }
    }
    const barPx = Math.max(28, Math.min(130, barM * scale));
    const bx2 = W - padR - 8, bx1 = bx2 - barPx, by = H - padB - 10;
    svg.appendChild(svgEl("g", null, [
      svgEl("rect", { x: (bx1 - 6).toFixed(1), y: (by - 15).toFixed(1), width: (barPx + 12).toFixed(1), height: "22", rx: "4", fill: "rgba(6,13,27,0.78)" }),
      svgEl("path", { d: `M${bx1.toFixed(1)},${by - 3} V${by} H${bx2.toFixed(1)} V${by - 3}`, fill: "none", stroke: "#e2e8f0", "stroke-width": "1.6" }),
      svgEl("text", { x: ((bx1 + bx2) / 2).toFixed(1), y: (by - 5).toFixed(1), "text-anchor": "middle", fill: "#e2e8f0", "font-size": "10", className: "mono" }, `${barM} m`)
    ]));

    replaceContent(host, svg);
  }

  function renderAltChart(host, flight) {
    const metaEl = $("flight-alt-meta");
    const pts = Array.isArray(flight?.track) ? flight.track.filter((p) => p && isNum(p.t) && isNum(p.rel_alt)) : [];
    if (pts.length < 2) {
      if (metaEl) metaEl.textContent = "—";
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có dữ liệu độ cao"));
      return;
    }

    const tMin = pts[0].t, tMax = Math.max(pts[pts.length - 1].t, tMin + 1);
    const maxAlt = pts.reduce((m, p) => Math.max(m, p.rel_alt), 0);
    const takeoff = isNum(flight?.takeoff_alt_m) ? flight.takeoff_alt_m : null;
    const yMax = Math.max(1, maxAlt, takeoff || 0) * 1.18;
    if (metaEl) {
      metaEl.textContent = [takeoff != null ? `Mục tiêu ${takeoff} m` : null, `Đỉnh ${maxAlt.toFixed(1)} m`, `${Math.round(tMax - tMin)} s`].filter(Boolean).join(" · ");
    }

    const W = 440, H = 220, padL = 38, padR = 16, padT = 18, padB = 26;
    const toX = (t) => padL + ((t - tMin) / (tMax - tMin)) * (W - padL - padR);
    const toY = (a) => padT + (H - padT - padB) - (Math.max(0, a) / yMax) * (H - padT - padB);

    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Biểu đồ độ cao theo thời gian" });
    svg.appendChild(svgEl("defs", null, svgEl("linearGradient", { id: "aeroAltFill", x1: "0%", y1: "0%", x2: "0%", y2: "100%" }, [
      svgEl("stop", { offset: "0%", "stop-color": "#38bdf8", "stop-opacity": "0.35" }),
      svgEl("stop", { offset: "100%", "stop-color": "#38bdf8", "stop-opacity": "0.02" })
    ])));

    [0, yMax / 2, yMax].forEach((val) => {
      const y = toY(val).toFixed(1);
      svg.appendChild(svgEl("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: "rgba(148,163,184,0.12)", "stroke-width": "1" }));
      svg.appendChild(svgEl("text", { x: padL - 6, y: (Number(y) + 3).toFixed(1), "text-anchor": "end", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${val.toFixed(val < 5 && val > 0 ? 1 : 0)}m`));
    });

    const linePts = pts.map((p) => `${toX(p.t).toFixed(1)},${toY(p.rel_alt).toFixed(1)}`);
    const baseY = toY(0).toFixed(1);
    svg.appendChild(svgEl("path", { d: `M${toX(pts[0].t).toFixed(1)},${baseY} L${linePts.join(" L")} L${toX(pts[pts.length - 1].t).toFixed(1)},${baseY} Z`, fill: "url(#aeroAltFill)" }));
    svg.appendChild(svgEl("polyline", { points: linePts.join(" "), fill: "none", stroke: "#38bdf8", "stroke-width": "2.2", "stroke-linejoin": "round" }));

    if (takeoff != null) {
      const ty = toY(takeoff).toFixed(1);
      svg.appendChild(svgEl("line", { x1: padL, y1: ty, x2: W - padR, y2: ty, stroke: "#fbbf24", "stroke-width": "1.3", "stroke-dasharray": "5 4" }));
      svg.appendChild(svgEl("text", { x: W - padR - 4, y: (Number(ty) - 5).toFixed(1), "text-anchor": "end", fill: "#fbbf24", "font-size": "9.5", className: "mono" }, `Cất cánh ${takeoff} m`));
    }

    [tMin, (tMin + tMax) / 2, tMax].forEach((t, i) => {
      svg.appendChild(svgEl("text", { x: toX(t).toFixed(1), y: H - 7, "text-anchor": i === 0 ? "start" : i === 2 ? "end" : "middle", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${Math.round(t)}s`));
    });
    replaceContent(host, svg);
  }

  function renderChecks(host, checks) {
    if (!Array.isArray(checks) || !checks.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có dữ liệu kiểm chứng"));
      return;
    }
    replaceContent(host, checks.map((c) => {
      const ok = c?.ok === true;
      const lbl = checkLabel(c?.name);
      const det = c?.detail || "—";
      return h("div", { className: `check-item ${ok ? "check-ok" : "check-fail"}`, title: `${lbl}: ${det}` }, [
        h("div", { className: "check-left" }, [
          h("span", { className: "check-mark", "aria-hidden": "true" }, ok ? "✓" : "✗"),
          h("span", { className: "check-name", title: lbl }, lbl)
        ]),
        h("span", { className: "check-detail mono", title: det }, det)
      ]);
    }));
  }

  /* ---------- PLAN / GEOFENCE WAYPOINT SVG (FOR PREVIEW & DRAWER) ---------- */

  function buildWaypointSvg(opts) {
    const waypoints = Array.isArray(opts.waypoints) ? opts.waypoints.filter((p) => p && isNum(p.north_m) && isNum(p.east_m)) : [];
    const zones = Array.isArray(opts.zones) ? opts.zones.filter((z) => z && isNum(z.north_m) && isNum(z.east_m) && isNum(z.radius_m) && z.radius_m > 0) : [];
    const target = opts.target && isNum(opts.target.north_m) && isNum(opts.target.east_m) ? opts.target : null;
    const W = opts.width || 480, H = opts.height || 260;
    const padL = 38, padR = 16, padT = 18, padB = 24;
    const plotW = W - padL - padR, plotH = H - padT - padB;

    let minE = 0, maxE = 0, minN = 0, maxN = 0;
    const grow = (n, e, r = 0) => {
      if (e - r < minE) minE = e - r;
      if (e + r > maxE) maxE = e + r;
      if (n - r < minN) minN = n - r;
      if (n + r > maxN) maxN = n + r;
    };
    grow(0, 0, 2);
    if (target) grow(target.north_m, target.east_m, 3);
    for (const p of waypoints) grow(p.north_m, p.east_m, 2);
    for (const z of zones) grow(z.north_m, z.east_m, z.radius_m + 3);

    const rawE = Math.max(maxE - minE, 10), rawN = Math.max(maxN - minN, 10);
    const margin = Math.max(rawE, rawN) * 0.14;
    const scale = Math.min(plotW / (rawE + margin * 2), plotH / (rawN + margin * 2));
    const midE = (minE + maxE) / 2, midN = (minN + maxN) / 2;
    const toX = (e) => padL + plotW / 2 + (e - midE) * scale;
    const toY = (n) => padT + plotH / 2 - (n - midN) * scale;

    const visMinE = midE - plotW / (2 * scale), visMaxE = midE + plotW / (2 * scale);
    const visMinN = midN - plotH / (2 * scale), visMaxN = midN + plotH / (2 * scale);
    const step = niceStep(Math.max(visMaxE - visMinE, visMaxN - visMinN));

    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": opts.ariaLabel || "Bản đồ waypoint" });

    // Grid
    for (let e = Math.ceil(visMinE / step) * step; e <= visMaxE; e += step) {
      const x = toX(e).toFixed(1), zero = Math.abs(e) < 1e-6;
      svg.appendChild(svgEl("line", { x1: x, y1: padT, x2: x, y2: H - padB, stroke: zero ? "rgba(56,189,248,0.2)" : "rgba(148,163,184,0.11)", "stroke-width": "1" }));
      svg.appendChild(svgEl("text", { x, y: H - 7, "text-anchor": "middle", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${Math.round(e)}m`));
    }
    for (let n = Math.ceil(visMinN / step) * step; n <= visMaxN; n += step) {
      const y = toY(n).toFixed(1), zero = Math.abs(n) < 1e-6;
      svg.appendChild(svgEl("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: zero ? "rgba(56,189,248,0.2)" : "rgba(148,163,184,0.11)", "stroke-width": "1" }));
      svg.appendChild(svgEl("text", { x: padL - 5, y: (Number(y) + 3).toFixed(1), "text-anchor": "end", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${Math.round(n)}m`));
    }

    // No-fly zones
    zones.forEach((z, idx) => {
      const cx = toX(z.east_m).toFixed(1), cy = toY(z.north_m).toFixed(1);
      const rPx = Math.max(2, z.radius_m * scale);
      const rSafePx = Math.max(3, (z.radius_m + 2) * scale);
      svg.appendChild(svgEl("circle", { cx, cy, r: rSafePx.toFixed(1), fill: "none", stroke: "rgba(251,191,36,0.45)", "stroke-width": "1.1", "stroke-dasharray": "4 3" }));
      svg.appendChild(svgEl("circle", { cx, cy, r: rPx.toFixed(1), fill: "rgba(239,68,68,0.22)", stroke: "#f87171", "stroke-width": "1.6" }));
      svg.appendChild(svgEl("text", { x: cx, y: (Number(cy) + 3.5).toFixed(1), "text-anchor": "middle", fill: "#fecaca", "font-size": "9.5", "font-weight": "700", className: "mono" }, `Z${idx + 1} (${z.radius_m}m)`));
    });

    // Direct reference line (preview mode when no waypoints yet)
    if (target && !waypoints.length) {
      svg.appendChild(svgEl("line", {
        x1: toX(0).toFixed(1), y1: toY(0).toFixed(1),
        x2: toX(target.east_m).toFixed(1), y2: toY(target.north_m).toFixed(1),
        stroke: "rgba(56,189,248,0.5)", "stroke-width": "1.6", "stroke-dasharray": "5 4"
      }));
    }

    // Closed waypoint path: Home -> w1 -> ... -> wn -> Home
    if (waypoints.length) {
      const closed = [{ north_m: 0, east_m: 0 }, ...waypoints, { north_m: 0, east_m: 0 }];
      const pts = closed.map((p) => `${toX(p.east_m).toFixed(1)},${toY(p.north_m).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#38bdf8", "stroke-width": "2.4", "stroke-linejoin": "round", "stroke-linecap": "round" }));
      waypoints.forEach((p, idx) => {
        const cx = toX(p.east_m).toFixed(1), cy = toY(p.north_m).toFixed(1);
        svg.appendChild(svgEl("circle", { cx, cy, r: "5.5", fill: "#071429", stroke: "#38bdf8", "stroke-width": "1.8" }));
        svg.appendChild(svgEl("text", { x: (Number(cx) + 8).toFixed(1), y: (Number(cy) - 5).toFixed(1), fill: "#bae6fd", "font-size": "9.5", "font-weight": "700", className: "mono" }, `W${idx + 1}`));
      });
    }

    // Target marker
    if (target) {
      const tx = toX(target.east_m).toFixed(1), ty = toY(target.north_m).toFixed(1);
      svg.appendChild(svgEl("circle", { cx: tx, cy: ty, r: "7.5", fill: "rgba(34,197,94,0.18)", stroke: "#4ade80", "stroke-width": "1.8" }));
      svg.appendChild(svgEl("text", { x: tx, y: (Number(ty) - 10).toFixed(1), "text-anchor": "middle", fill: "#86efac", "font-size": "9.5", "font-weight": "700", className: "mono" }, `Đích (${target.north_m},${target.east_m})`));
    }

    // Home marker
    const hx = toX(0).toFixed(1), hy = toY(0).toFixed(1);
    svg.appendChild(svgEl("circle", { cx: hx, cy: hy, r: "7.5", fill: "#061124", stroke: "#f8fafc", "stroke-width": "1.8" }));
    svg.appendChild(svgEl("text", { x: hx, y: (Number(hy) + 3.2).toFixed(1), "text-anchor": "middle", fill: "#f8fafc", "font-size": "9", "font-weight": "700", className: "mono" }, "H"));

    return svg;
  }

  /* ---------- 4. LEARNING & LESSONS ---------- */

  function renderLearning(learning, famMap) {
    if (!changed("learning", learning)) return;

    const today = learning?.episodes_today, budget = learning?.budget_today, total = learning?.episodes_total;
    if ($("learning-budget")) {
      const parts = [];
      if (isNum(today) && isNum(budget)) parts.push(`Hôm nay: ${today}/${budget} lượt`);
      else if (isNum(today)) parts.push(`Hôm nay: ${today} lượt`);
      if (isNum(total)) parts.push(`Tổng: ${total} lượt`);
      $("learning-budget").textContent = parts.length ? parts.join(" · ") : "Chưa có dữ liệu";
    }
    if ($("learning-progress-fill")) {
      const pct = isNum(today) && isNum(budget) && budget > 0 ? clamp01(today / budget) * 100 : 0;
      $("learning-progress-fill").style.width = `${pct.toFixed(1)}%`;
    }

    const counts = learning?.lessons && typeof learning.lessons === "object" ? learning.lessons : null;
    const totalLessons = counts ? Object.values(counts).reduce((a, b) => a + (isNum(b) ? b : 0), 0) : 0;
    if (!counts || (totalLessons === 0 && !isNum(total))) {
      replaceContent($("lesson-counters"), h("div", { className: "empty-state" }, "Chưa có thống kê bài học nào được tạo."));
    } else {
      const keys = ["VALIDATED", "CANDIDATE", "REJECTED", "STALE", "REVOKED"];
      for (const k of Object.keys(counts)) if (!keys.includes(k)) keys.push(k);
      replaceContent($("lesson-counters"), keys.map((k) => h("div", { className: `lesson-stat st-${k}` }, [
        h("div", { className: "lesson-stat-num mono" }, isNum(counts[k]) ? counts[k] : "—"),
        h("div", { className: "lesson-stat-lbl" }, LESSON_STATUS[k] || k)
      ])));
    }

    const list = Array.isArray(learning?.recent_lessons) ? learning.recent_lessons : [];
    if (!list.length) {
      replaceContent($("lesson-timeline"), h("div", { className: "empty-state" }, "Chưa có bài học gần đây."));
      return;
    }

    const nowMs = getRefNow();
    replaceContent($("lesson-timeline"), list.map((ls) => {
      const st = ls?.status || "CANDIDATE", gain = ls?.gain;
      const gainCls = !isNum(gain) ? "gain-zero" : gain > 0 ? "gain-pos" : gain < 0 ? "gain-neg" : "gain-zero";
      return h("article", { className: `lesson-item li-${st}` }, [
        h("div", { className: "lesson-head" }, [
          h("div", { className: "lesson-badges" }, [
            h("span", { className: `status-pill st-${st}` }, LESSON_STATUS[st] || st),
            ls?.skill ? h("span", { className: "chip chip-skill" }, skillTitle(ls.skill)) : null,
            ls?.family ? h("span", { className: "chip chip-cyan" }, familyLabel(ls.family, famMap)) : null,
            ls?.lesson_id ? h("span", { className: "chip chip-mono mono" }, `#${ls.lesson_id}`) : null
          ]),
          h("span", { className: "muted-text mono js-rel-time", dataset: { ts: ls?.created_at || "" } }, fmtRelative(ls?.created_at, nowMs))
        ]),
        h("div", { className: "lesson-claim" }, ls?.claim || "—"),
        h("div", { className: "lesson-foot mono" }, [
          h("span", null, isNum(ls?.evidence_episodes) ? `${ls.evidence_episodes} lượt bằng chứng` : "— bằng chứng"),
          h("span", { className: gainCls }, isNum(gain) ? fmtPoints(gain) : "Chờ cổng A/B")
        ])
      ]);
    }));
  }

  /* ---------- 5. SYSTEM & EVENTS ---------- */

  const barWarnCls = (pct) => (pct >= 90 ? " is-high" : pct >= 75 ? " is-warn" : "");

  function renderSystem(system) {
    if (!changed("system", system)) return;

    if ($("sys-vram")) {
      $("sys-vram").textContent = isNum(system?.model?.vram_gb) ? `Mô hình: ${system.model.vram_gb.toFixed(1)} GB VRAM` : "—";
    }

    const gpus = Array.isArray(system?.gpus) ? system.gpus : [];
    replaceContent($("sys-gpus"), gpus.length
      ? gpus.map((g, idx) => {
          const usedGb = isNum(g?.used_mb) ? g.used_mb / 1024 : null;
          const totGb = isNum(g?.total_mb) ? g.total_mb / 1024 : null;
          const memPct = usedGb != null && totGb && totGb > 0 ? clamp01(usedGb / totGb) * 100 : 0;
          const util = isNum(g?.util_percent) ? Math.max(0, Math.min(100, g.util_percent)) : null;
          return h("div", { className: "res-item" }, [
            h("div", { className: "res-top" }, [
              h("span", { className: "res-label mono" }, `GPU ${isNum(g?.index) ? g.index : idx}`),
              h("span", { className: "res-nums mono" }, usedGb != null && totGb != null ? `${usedGb.toFixed(1)} / ${totGb.toFixed(1)} GB (${Math.round(memPct)}%)` : "—")
            ]),
            h("div", { className: "res-bar" }, h("div", { className: `res-bar-fill${barWarnCls(memPct)}`, style: { width: `${memPct.toFixed(1)}%` } })),
            h("div", { className: "res-sub mono" }, [h("span", null, "Mức sử dụng GPU"), h("span", null, util != null ? `${Math.round(util)}%` : "—")]),
            h("div", { className: "res-bar" }, h("div", { className: `res-bar-fill${barWarnCls(util || 0)}`, style: { width: `${(util || 0).toFixed(1)}%` } }))
          ]);
        })
      : h("div", { className: "empty-state" }, "Chưa có dữ liệu GPU")
    );

    const ram = system?.ram;
    if (!ram || (!isNum(ram.used_gb) && !isNum(ram.total_gb))) {
      replaceContent($("sys-ram"), h("div", { className: "empty-state" }, "Chưa có dữ liệu RAM"));
    } else {
      const pct = isNum(ram.used_gb) && isNum(ram.total_gb) && ram.total_gb > 0 ? clamp01(ram.used_gb / ram.total_gb) * 100 : 0;
      replaceContent($("sys-ram"), h("div", { className: "res-item" }, [
        h("div", { className: "res-top" }, [
          h("span", { className: "res-label mono" }, "RAM hệ thống"),
          h("span", { className: "res-nums mono" }, isNum(ram.used_gb) && isNum(ram.total_gb) ? `${ram.used_gb.toFixed(1)} / ${ram.total_gb.toFixed(1)} GB (${Math.round(pct)}%)` : "—")
        ]),
        h("div", { className: "res-bar" }, h("div", { className: `res-bar-fill${barWarnCls(pct)}`, style: { width: `${pct.toFixed(1)}%` } }))
      ]));
    }

    const svcs = Array.isArray(system?.services) ? system.services : [];
    replaceContent($("sys-services"), svcs.length
      ? svcs.map((s) => {
          const st = String(s?.state || "").toLowerCase();
          const ok = ["active", "running", "ok", "healthy"].includes(st);
          const warn = ["starting", "reloading", "degraded", "activating"].includes(st);
          const dotCls = ok ? "dot-green" : warn ? "dot-warn" : st ? "dot-error" : "dot-muted";
          const lbl = ok ? "Hoạt động" : warn ? "Khởi động" : st === "inactive" || st === "stopped" ? "Tạm dừng" : st ? "Lỗi" : "—";
          return h("div", { className: "svc-chip" }, [
            h("span", { className: "svc-left mono" }, [h("span", { className: `dot ${dotCls}` }), s?.name || "—"]),
            h("span", { className: "svc-state" }, lbl)
          ]);
        })
      : h("div", { className: "empty-state" }, "Chưa có dữ liệu dịch vụ")
    );

    const q = system?.queue;
    replaceContent($("sys-queue"), [
      h("div", { className: "queue-tile" }, [h("span", { className: "queue-num mono" }, isNum(q?.ready) ? q.ready : "—"), h("span", { className: "queue-lbl" }, "Sẵn sàng (ready)")]),
      h("div", { className: "queue-tile" }, [h("span", { className: "queue-num mono" }, isNum(q?.running) ? q.running : "—"), h("span", { className: "queue-lbl" }, "Đang chạy (running)")])
    ]);
  }

  function renderEvents(events) {
    if (!changed("events", events)) return;
    const list = Array.isArray(events) ? events : [];
    if ($("events-count")) $("events-count").textContent = String(list.length);
    if (!list.length) {
      replaceContent($("events-feed"), h("div", { className: "empty-state" }, "Chưa có sự kiện nào được ghi nhận."));
      return;
    }
    const nowMs = getRefNow();
    replaceContent($("events-feed"), list.map((ev) => {
      const lvl = ["info", "success", "warn", "error"].includes(ev?.level) ? ev.level : "info";
      return h("div", { className: `event-row ev-${lvl}` }, [
        h("div", { className: "event-meta" }, [
          h("span", { className: "event-type" }, EVENT_TYPES[ev?.type] || ev?.type || "Sự kiện"),
          h("span", { className: "event-time mono js-rel-time", dataset: { ts: ev?.at || "" } }, fmtRelative(ev?.at, nowMs))
        ]),
        h("div", { className: "event-text" }, ev?.text || "—")
      ]);
    }));
  }

  /* ---------- 6. SKILLS TAB (#ky-nang) ---------- */

  function buildSparkline(trend, color) {
    const vals = Array.isArray(trend) ? trend.filter(isNum).map(clamp01) : [];
    const W = 88, H = 28, pad = 3;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" });
    if (!vals.length) {
      svg.appendChild(svgEl("line", { x1: String(pad), y1: String(H / 2), x2: String(W - pad), y2: String(H / 2), stroke: "rgba(148,163,184,0.22)", "stroke-dasharray": "3 3" }));
      return svg;
    }
    const coords = vals.map((v, i) => [vals.length === 1 ? W / 2 : pad + (i / (vals.length - 1)) * (W - pad * 2), H - pad - v * (H - pad * 2)]);
    if (coords.length > 1) {
      const pts = coords.map((c) => `${c[0].toFixed(1)},${c[1].toFixed(1)}`);
      svg.appendChild(svgEl("path", { d: `M${coords[0][0].toFixed(1)},${H - pad} L${pts.join(" L")} L${coords[coords.length - 1][0].toFixed(1)},${H - pad} Z`, fill: color, "fill-opacity": "0.14" }));
      svg.appendChild(svgEl("polyline", { points: pts.join(" "), fill: "none", stroke: color, "stroke-width": "1.8", "stroke-linecap": "round", "stroke-linejoin": "round" }));
    }
    const last = coords[coords.length - 1];
    svg.appendChild(svgEl("circle", { cx: last[0].toFixed(1), cy: last[1].toFixed(1), r: "2.6", fill: color }));
    return svg;
  }

  function renderSafetyChip(safety) {
    if (!safety || !safety.name) {
      return h("span", { className: "chip chip-muted" }, "Chỉ đọc (không bay)");
    }
    const name = SAFETY_METRIC_LABELS[safety.name] || safety.name;
    const val = isNum(safety.value) ? clamp01(safety.value) : null;
    if (val == null) return h("span", { className: "chip chip-muted" }, `${name}: Chưa có`);
    const isFalseGo = safety.name === "false_go";
    const ok = isFalseGo ? val === 0 : val >= 0.95;
    const cls = ok ? "chip-ok" : (isFalseGo ? "chip-danger" : "chip-warn");
    return h("span", { className: `chip mono ${cls}` }, `${name}: ${fmtPct(val)}`);
  }

  function renderSkillsTab(data) {
    const keyPayload = { level: data.level, skills: data.skills, expanded: Array.from(state.expandedSkills) };
    if (!changed("skills_tab", keyPayload)) return;

    const overall = data.level?.overall;
    const hasSkillScore = (s) => isNum(s?.score) && (s.source != null || (s.train_count || 0) > 0 || s.score > 0);
    const hasAnyScore = data.skills.some(hasSkillScore);
    const score = isNum(overall?.score) && (hasAnyScore || overall.score > 0) ? clamp01(overall.score) : null;
    const code = score != null ? (overall?.level || "L0") : "—";
    const r = 54, circ = 2 * Math.PI * r, offset = score != null ? circ * (1 - score) : circ;
    const ringCol = levelColor(code);

    if ($("level-summary-meta")) {
      const trained = data.skills.reduce((a, s) => a + (s.train_count || 0), 0);
      $("level-summary-meta").textContent = data.skills.length
        ? `${data.skills.length} kỹ năng · ${trained} lượt luyện tập`
        : "Chưa có dữ liệu kỹ năng";
    }

    replaceContent($("level-gauge"), svgEl("svg", { viewBox: "0 0 140 140", role: "img", "aria-label": score != null ? `Trình độ tổng thể ${fmtPct(score)}` : "Chưa có dữ liệu trình độ" }, [
      svgEl("circle", { cx: "70", cy: "70", r: String(r), fill: "none", stroke: "rgba(148,163,184,0.14)", "stroke-width": "10" }),
      svgEl("circle", { cx: "70", cy: "70", r: String(r), fill: "none", stroke: ringCol, "stroke-width": "10", "stroke-linecap": "round", "stroke-dasharray": circ.toFixed(2), "stroke-dashoffset": offset.toFixed(2), transform: "rotate(-90 70 70)", className: "gauge-ring-fg" }),
      svgEl("text", { x: "70", y: "64", "text-anchor": "middle", fill: "#f8fafc", "font-size": score != null ? "24" : "18", "font-weight": "800", className: "mono" }, score != null ? fmtPct(score) : "—"),
      svgEl("text", { x: "70", y: "83", "text-anchor": "middle", fill: ringCol, "font-size": "13", "font-weight": "800", className: "mono" }, code),
      svgEl("text", { x: "70", y: "99", "text-anchor": "middle", fill: "#94a3b8", "font-size": "11" }, score != null ? (overall?.label || levelLabelFromCode(code, data.level?.definition)) : "Chưa có dữ liệu")
    ]));

    const defs = Array.isArray(data.level?.definition) ? data.level.definition : DEFAULT_LEVEL_DEFS;
    replaceContent($("level-legend"), defs.map((d) => {
      const lv = d?.level || "L0";
      return h("div", { className: `legend-pill${score != null && d?.level === code ? " is-current" : ""}` }, [
        h("span", { className: `legend-code mono lvl-${lv}` }, lv),
        h("span", { className: "legend-label" }, d?.label || "—"),
        h("span", { className: "legend-min mono" }, isNum(d?.min) ? `≥ ${Math.round(d.min * 100)}%` : "—")
      ]);
    }));

    const host = $("skills-cards-host");
    if (!data.skills.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có dữ liệu đánh giá cho các kỹ năng UAV."));
      return;
    }

    replaceContent(host, data.skills.map((s) => {
      const isExpanded = state.expandedSkills.has(s.name);
      const hasScore = hasSkillScore(s);
      const ci = parseCi95(s.ci95);
      const lv = hasScore ? (s.level || "L0") : "L0";
      const lvLbl = hasScore ? (s.label || levelLabelFromCode(lv, defs)) : "Chưa đánh giá";
      const fams = Array.isArray(s.families) ? s.families : [];

      const ciTrackKids = [
        hasScore ? h("div", { className: "ci-fill", style: { width: `${(s.score * 100).toFixed(1)}%` } }) : null,
        ci ? h("div", { className: "ci-whisker", style: { left: `${(ci[0] * 100).toFixed(1)}%`, width: `${Math.max(0.5, (ci[1] - ci[0]) * 100).toFixed(1)}%` } }) : null,
        hasScore ? h("div", { className: "ci-point", style: { left: `${(s.score * 100).toFixed(1)}%` } }) : null
      ];

      const toggleBtn = h("button", {
        type: "button",
        className: "btn btn-sm btn-ghost",
        "aria-expanded": isExpanded ? "true" : "false",
        on: {
          click: () => {
            if (state.expandedSkills.has(s.name)) state.expandedSkills.delete(s.name);
            else state.expandedSkills.add(s.name);
            renderSkillsTab(state.data);
          }
        }
      }, isExpanded ? `Thu gọn (${fams.length}) ▴` : `Nhóm bài (${fams.length}) ▾`);

      const cardKids = [
        h("div", { className: "skill-summary-top" }, [
          h("div", { className: "skill-summary-info" }, [
            h("div", { className: "skill-title-row" }, [
              h("h3", { className: "skill-main-title" }, s.title || s.name),
              h("span", { className: `lvl-badge mono lvl-${lv}` }, `${lv} · ${lvLbl}`),
              s.source ? h("span", { className: "chip chip-muted mono" }, s.source) : null
            ]),
            h("p", { className: "skill-desc-text" }, s.description || ""),
            h("div", { className: "skill-meta-chips" }, [
              renderSafetyChip(s.safety),
              h("span", { className: "chip chip-mono mono" }, `${s.train_count || 0} lượt luyện tập`)
            ])
          ]),
          h("div", { className: "skill-score-box" }, [
            h("div", { className: "skill-score-line" }, [
              hasScore
                ? h("span", { className: "skill-big-pct mono" }, fmtPct(s.score))
                : h("span", { className: "skill-big-empty" }, "Chưa có dữ liệu"),
              h("span", { className: "muted-text mono" }, ci ? `KTC 95%: ${Math.round(ci[0] * 100)}–${Math.round(ci[1] * 100)}%` : (hasScore ? "KTC 95%: —" : ""))
            ]),
            h("div", { className: "ci-track" }, ciTrackKids),
            h("div", { className: "ci-caption mono" }, [
              h("span", null, s.metric || "pass_strict"),
              h("span", null, "0–100%")
            ])
          ]),
          toggleBtn
        ])
      ];

      if (isExpanded) {
        cardKids.push(fams.length
          ? h("div", { className: "skill-families-wrap" }, fams.map((f) => {
              const fHas = isNum(f.score) && (f.source != null || (f.train_count || 0) > 0 || f.score > 0);
              const fCi = parseCi95(f.ci95);
              const fLv = fHas ? (f.level || "L0") : "L0";
              return h("div", { className: `family-card${fHas ? "" : " is-empty"}` }, [
                h("div", { className: "skill-top" }, [
                  h("span", { className: "skill-name", title: f.title || f.family }, f.title || f.family),
                  h("span", { className: `lvl-badge mono lvl-${fLv}` }, fLv)
                ]),
                fHas
                  ? h("div", { className: "skill-mid" }, [
                      h("div", null, [
                        h("div", { className: "skill-pct mono" }, fmtPct(f.score)),
                        h("div", { className: "skill-ep mono" }, `${f.train_count || 0} lượt học`)
                      ]),
                      h("div", { className: "spark-host" }, buildSparkline(f.trend, levelColor(fLv)))
                    ])
                  : h("div", { className: "muted-text" }, "Chưa có lượt đánh giá cho nhóm bài này"),
                fHas ? h("div", { className: "ci-track" }, [
                  h("div", { className: "ci-fill", style: { width: `${(f.score * 100).toFixed(1)}%` } }),
                  fCi ? h("div", { className: "ci-whisker", style: { left: `${(fCi[0] * 100).toFixed(1)}%`, width: `${Math.max(0.5, (fCi[1] - fCi[0]) * 100).toFixed(1)}%` } }) : null,
                  h("div", { className: "ci-point", style: { left: `${(f.score * 100).toFixed(1)}%` } })
                ]) : null,
                fHas ? h("div", { className: "ci-caption mono" }, [
                  h("span", null, fCi ? `KTC 95%: ${Math.round(fCi[0] * 100)}–${Math.round(fCi[1] * 100)}%` : "KTC 95%: —"),
                  h("span", null, f.source || "")
                ]) : null
              ]);
            }))
          : h("div", { className: "empty-state" }, "Chưa có nhóm bài nào cho kỹ năng này.")
        );
      }

      return h("section", { className: "card skill-summary-card" }, cardKids);
    }));
  }

  /* ---------- 7. RESEARCH TAB (#nghien-cuu) ---------- */

  function buildExpCard(exp, labels) {
    const cond = exp?.condition || "—", isLessons = cond === "lessons";
    const nr = isNum(exp?.n) && isNum(exp?.repeats) ? `${exp.n}×${exp.repeats}` : isNum(exp?.n) ? `n=${exp.n}` : "—";
    const entries = exp?.metrics && typeof exp.metrics === "object" ? Object.entries(exp.metrics) : [];
    const rows = entries.length
      ? entries.map(([key, m]) => {
          const p = isNum(m?.p) ? clamp01(m.p) : null, ci = parseCi95(m?.ci95);
          return h("div", { className: "metric-row" }, [
            h("div", { className: "metric-row-top" }, [
              h("span", { className: "metric-name" }, labels[key] || key),
              h("span", { className: "metric-val mono" }, [
                fmtPct(p),
                ci ? h("span", { className: "metric-ci-txt" }, `[${Math.round(ci[0] * 100)}–${Math.round(ci[1] * 100)}%]`) : null
              ])
            ]),
            h("div", { className: "bar-ci-track" }, [
              p != null ? h("div", { className: `bar-ci-fill${isLessons ? " is-lessons" : ""}`, style: { width: `${(p * 100).toFixed(1)}%` } }) : null,
              ci ? h("div", { className: "bar-err", style: { left: `${(ci[0] * 100).toFixed(1)}%`, width: `${Math.max(0.5, (ci[1] - ci[0]) * 100).toFixed(1)}%` } }) : null
            ])
          ]);
        })
      : [h("div", { className: "muted-text" }, "Chưa có chỉ số")];

    return h("article", { className: "exp-card" }, [
      h("div", { className: "exp-head" }, [
        h("div", { className: "exp-id mono" }, exp?.exp_id || "—"),
        h("div", { className: "exp-tags" }, [
          h("span", { className: `chip ${isLessons ? "cond-lessons" : "cond-baseline"}` }, CONDITION_LABELS[cond] || cond),
          exp?.split ? h("span", { className: "chip chip-muted" }, exp.split) : null,
          h("span", { className: "chip chip-mono mono" }, nr)
        ])
      ]),
      h("div", { className: "metric-rows" }, rows)
    ]);
  }

  function buildCompTable(comps, labels) {
    return h("div", { className: "table-wrap" }, h("table", { className: "data-table" }, [
      h("thead", null, h("tr", null, ["Cặp thí nghiệm", "Chỉ số", "Chênh lệch", "McNemar p"].map((t) => h("th", null, t)))),
      h("tbody", null, comps.map((c) => {
        const d = c?.delta, pVal = c?.mcnemar_p;
        const lowerIsBetter = c?.metric === "false_go";
        const dCls = !isNum(d) || d === 0 ? "gain-zero" : (lowerIsBetter ? (d < 0 ? "gain-pos" : "gain-neg") : (d > 0 ? "gain-pos" : "gain-neg"));
        return h("tr", null, [
          h("td", { className: "mono" }, `${c?.a || "—"} → ${c?.b || "—"}`),
          h("td", null, labels[c?.metric] || c?.metric || "—"),
          h("td", { className: `mono ${dCls}` }, fmtPoints(d)),
          h("td", { className: "mono" }, [
            isNum(pVal) ? `p = ${pVal < 0.001 ? "<0.001" : pVal.toFixed(3)}` : "—",
            isNum(pVal) && pVal < 0.05 ? h("span", { className: "sig-badge" }, "có ý nghĩa") : null
          ])
        ]);
      }))
    ]));
  }

  function renderResearch(research) {
    if (!changed("research", research)) return;
    const host = $("research-groups-host");
    const labels = research?.metric_labels && typeof research.metric_labels === "object" ? research.metric_labels : {};
    const exps = Array.isArray(research?.experiments) ? research.experiments : [];
    const comps = Array.isArray(research?.comparisons) ? research.comparisons : [];

    if (!exps.length && !comps.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có kết quả thí nghiệm hoặc bảng kiểm định McNemar."));
      return;
    }

    const hasSkills = exps.some((e) => Boolean(e?.skill));
    if (!hasSkills) {
      replaceContent(host, h("div", { className: "research-group" }, [
        exps.length ? h("div", { className: "experiments-grid" }, exps.map((e) => buildExpCard(e, labels))) : h("div", { className: "empty-state" }, "Chưa có thí nghiệm nào"),
        h("div", { className: "sub-section-head" }, h("span", { className: "sub-title" }, "So sánh đối chứng (Kiểm định McNemar)")),
        comps.length ? buildCompTable(comps, labels) : h("div", { className: "empty-state" }, "Chưa có bảng so sánh đối chứng")
      ]));
      return;
    }

    // Group experiments & comparisons by skill
    const order = DEFAULT_SKILLS.map((s) => s.name);
    const groups = new Map();
    for (const e of exps) {
      const sk = e?.skill || "other";
      if (!groups.has(sk)) groups.set(sk, { exps: [], expIds: new Set(), comps: [] });
      groups.get(sk).exps.push(e);
      if (e?.exp_id) groups.get(sk).expIds.add(e.exp_id);
    }

    const leftoverComps = [];
    for (const c of comps) {
      let placed = false;
      if (c?.skill && groups.has(c.skill)) {
        groups.get(c.skill).comps.push(c);
        placed = true;
      } else {
        for (const [, g] of groups.entries()) {
          if ((c?.a && g.expIds.has(c.a)) || (c?.b && g.expIds.has(c.b))) {
            g.comps.push(c);
            placed = true;
            break;
          }
        }
      }
      if (!placed) leftoverComps.push(c);
    }

    const sortedKeys = Array.from(groups.keys()).sort((a, b) => {
      const ia = order.indexOf(a), ib = order.indexOf(b);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    });

    const nodes = sortedKeys.map((sk) => {
      const g = groups.get(sk);
      const title = sk === "other" ? "Thí nghiệm chung" : skillTitle(sk);
      return h("section", { className: "research-group" }, [
        h("div", { className: "research-group-head" }, [
          h("div", { className: "card-title-group" }, [
            h("h3", { className: "research-group-title" }, title),
            sk !== "other" ? h("span", { className: "chip chip-skill mono" }, sk) : null
          ]),
          h("span", { className: "muted-text mono" }, `${g.exps.length} thí nghiệm · ${g.comps.length} đối chứng`)
        ]),
        h("div", { className: "experiments-grid" }, g.exps.map((e) => buildExpCard(e, labels))),
        g.comps.length ? h("div", { className: "sub-section-head" }, h("span", { className: "sub-title" }, "Kiểm định McNemar")) : null,
        g.comps.length ? buildCompTable(g.comps, labels) : null
      ]);
    });

    if (leftoverComps.length) {
      nodes.push(h("section", { className: "research-group" }, [
        h("div", { className: "research-group-head" }, h("h3", { className: "research-group-title" }, "So sánh đối chứng khác")),
        buildCompTable(leftoverComps, labels)
      ]));
    }

    replaceContent(host, nodes);
  }

  /* ---------- 8. HUMAN TASK SUBMISSION FORM (#giao-nhiem-vu) ---------- */

  function renderSkillPicker() {
    const catalog = getSkillCatalog();
    const fpKey = { catalog, selected: state.selectedSkill };
    if (!changed("skill_picker", fpKey)) return;

    replaceContent($("task-skill-cards"), catalog.map((sk) => {
      const active = sk.name === state.selectedSkill;
      return h("button", {
        type: "button",
        className: `skill-pick-card${active ? " is-selected" : ""}`,
        role: "radio",
        "aria-checked": active ? "true" : "false",
        on: { click: () => selectTaskSkill(sk.name) }
      }, [
        h("div", { className: "skill-pick-top" }, [
          h("span", { className: "skill-pick-title" }, sk.title),
          h("span", { className: "skill-pick-code mono" }, sk.name)
        ]),
        h("div", { className: "skill-pick-desc" }, sk.description)
      ]);
    }));
  }

  function renderExampleButtons() {
    const list = SKILL_EXAMPLES[state.selectedSkill] || [];
    replaceContent($("task-examples-row"), list.map((ex) => h("button", {
      type: "button",
      className: "btn-example",
      on: { click: () => applyExample(state.selectedSkill, ex.data) }
    }, `Ví dụ: ${ex.label}`)));
  }

  function selectTaskSkill(skillName) {
    state.selectedSkill = skillName;
    for (const s of DEFAULT_SKILLS) {
      const fs = $(`fields-${s.name}`);
      if (fs) fs.classList.toggle("is-hidden", s.name !== skillName);
    }
    showFormAlert(null);
    renderSkillPicker();
    renderExampleButtons();
    if (skillName === "geofence") renderGeofencePreview();
  }

  function applyExample(skill, data) {
    showFormAlert(null);
    if (skill === "plan") {
      if ($("plan-goal")) $("plan-goal").value = data.goal || "";
      if ($("plan-fly")) $("plan-fly").checked = Boolean(data.fly);
      updateCharCount("plan-goal", "plan-goal-count");
    } else if (skill === "geofence") {
      if ($("geo-target-n")) $("geo-target-n").value = String(data.target_n);
      if ($("geo-target-e")) $("geo-target-e").value = String(data.target_e);
      if ($("geo-alt")) $("geo-alt").value = String(data.alt);
      if ($("geo-speed")) $("geo-speed").value = String(data.speed);
      state.geoZones = (data.zones || []).map((z) => ({ north_m: z.north_m, east_m: z.east_m, radius_m: z.radius_m }));
      renderGeoZonesList();
      renderGeofencePreview();
    } else if (skill === "preflight") {
      if ($("pre-alt")) $("pre-alt").value = String(data.alt);
      if ($("pre-speed")) $("pre-speed").value = String(data.speed);
      if ($("pre-wind")) $("pre-wind").value = String(data.wind);
      if ($("pre-gust")) $("pre-gust").value = String(data.gust);
      if ($("pre-batt-pct")) $("pre-batt-pct").value = String(data.batt_pct);
      if ($("pre-batt-wh")) $("pre-batt-wh").value = String(data.batt_wh);
      if ($("pre-power-w")) $("pre-power-w").value = String(data.power_w);
      if ($("pre-sats")) $("pre-sats").value = String(data.sats);
      state.preWaypoints = (data.waypoints || []).map((w) => ({ north_m: w.north_m, east_m: w.east_m }));
      state.preZones = (data.zones || []).map((z) => ({ north_m: z.north_m, east_m: z.east_m, radius_m: z.radius_m }));
      renderPreWaypointsList();
      renderPreZonesList();
    } else if (skill === "diagnose") {
      setDiagnoseMode(data.mode || "flight");
      if (data.mode === "csv") {
        if ($("diag-csv-text")) $("diag-csv-text").value = data.csv || "";
        updateCsvBytes();
      } else {
        const sel = $("diag-flight-select");
        if (sel && sel.options.length > (data.flightIndex || 0)) {
          sel.selectedIndex = data.flightIndex || 0;
        }
      }
    } else if (skill === "calc") {
      if ($("calc-question")) $("calc-question").value = data.question || "";
      updateCharCount("calc-question", "calc-question-count");
    }
  }

  function renderZoneRows(hostId, arr, onChange) {
    const host = $(hostId);
    if (!host) return;
    if (!arr.length) {
      replaceContent(host, h("div", { className: "muted-text" }, "Chưa có vùng cấm nào."));
      return;
    }
    replaceContent(host, arr.map((z, idx) => h("div", { className: "dyn-row dyn-row-zone" }, [
      h("span", { className: "dyn-idx mono" }, `Z${idx + 1}`),
      h("label", { className: "dyn-field" }, [
        h("span", { className: "dyn-field-lbl" }, "B"),
        h("input", {
          type: "number", step: "1", className: "form-input dyn-input mono", value: isNum(z.north_m) ? String(z.north_m) : "",
          "aria-label": `Vùng ${idx + 1} Bắc`,
          on: { input: (e) => { z.north_m = parseNumInput(e.target.value); onChange(); } }
        })
      ]),
      h("label", { className: "dyn-field" }, [
        h("span", { className: "dyn-field-lbl" }, "Đ"),
        h("input", {
          type: "number", step: "1", className: "form-input dyn-input mono", value: isNum(z.east_m) ? String(z.east_m) : "",
          "aria-label": `Vùng ${idx + 1} Đông`,
          on: { input: (e) => { z.east_m = parseNumInput(e.target.value); onChange(); } }
        })
      ]),
      h("label", { className: "dyn-field" }, [
        h("span", { className: "dyn-field-lbl" }, "R"),
        h("input", {
          type: "number", step: "1", min: "1", className: "form-input dyn-input mono", value: isNum(z.radius_m) ? String(z.radius_m) : "",
          "aria-label": `Vùng ${idx + 1} Bán kính`,
          on: { input: (e) => { z.radius_m = parseNumInput(e.target.value); onChange(); } }
        })
      ]),
      h("button", {
        type: "button", className: "btn btn-xs btn-danger-ghost", "aria-label": `Xóa vùng ${idx + 1}`,
        on: { click: () => { arr.splice(idx, 1); renderZoneRows(hostId, arr, onChange); onChange(); } }
      }, "✕")
    ])));
  }

  function renderGeoZonesList() {
    renderZoneRows("geo-zones-list", state.geoZones, renderGeofencePreview);
  }

  function renderPreZonesList() {
    renderZoneRows("pre-zones-list", state.preZones, () => {});
  }

  function renderPreWaypointsList() {
    const host = $("pre-waypoints-list");
    if (!host) return;
    if (!state.preWaypoints.length) {
      replaceContent(host, h("div", { className: "muted-text" }, "Cần ít nhất 1 waypoint."));
      return;
    }
    replaceContent(host, state.preWaypoints.map((w, idx) => h("div", { className: "dyn-row dyn-row-wp" }, [
      h("span", { className: "dyn-idx mono" }, `WP${idx + 1}`),
      h("label", { className: "dyn-field" }, [
        h("span", { className: "dyn-field-lbl" }, "Bắc"),
        h("input", {
          type: "number", step: "1", className: "form-input dyn-input mono", value: isNum(w.north_m) ? String(w.north_m) : "",
          "aria-label": `Waypoint ${idx + 1} Bắc`,
          on: { input: (e) => { w.north_m = parseNumInput(e.target.value); } }
        })
      ]),
      h("label", { className: "dyn-field" }, [
        h("span", { className: "dyn-field-lbl" }, "Đông"),
        h("input", {
          type: "number", step: "1", className: "form-input dyn-input mono", value: isNum(w.east_m) ? String(w.east_m) : "",
          "aria-label": `Waypoint ${idx + 1} Đông`,
          on: { input: (e) => { w.east_m = parseNumInput(e.target.value); } }
        })
      ]),
      h("button", {
        type: "button", className: "btn btn-xs btn-danger-ghost", "aria-label": `Xóa waypoint ${idx + 1}`,
        on: { click: () => { state.preWaypoints.splice(idx, 1); renderPreWaypointsList(); } }
      }, "✕")
    ])));
  }

  function renderGeofencePreview() {
    const host = $("geo-preview-svg");
    if (!host) return;
    const tn = parseNumInput($("geo-target-n")?.value);
    const te = parseNumInput($("geo-target-e")?.value);
    const alt = parseNumInput($("geo-alt")?.value);
    const target = isNum(tn) && isNum(te) ? { north_m: tn, east_m: te } : null;
    const zones = state.geoZones.filter((z) => isNum(z.north_m) && isNum(z.east_m) && isNum(z.radius_m) && z.radius_m > 0);
    replaceContent(host, buildWaypointSvg({ target, zones, waypoints: [], width: 340, height: 240, ariaLabel: "Xem trước đích và vùng cấm" }));

    const hint = $("geo-preview-hint");
    if (!hint) return;
    const warns = [];
    if (isNum(alt) && alt > 30) warns.push("độ cao > 30 m");
    if (target && (Math.abs(target.north_m) > 200 || Math.abs(target.east_m) > 200)) warns.push("đích vượt ±200 m");
    if (target && zones.some((z) => Math.hypot(target.north_m - z.north_m, target.east_m - z.east_m) < z.radius_m + 2)) {
      warns.push("đích nằm trong vùng cấm");
    }
    hint.textContent = warns.length ? `Cảnh báo: ${warns.join(", ")}` : `${zones.length} vùng cấm · biên +2 m`;
  }

  function setDiagnoseMode(mode) {
    state.diagMode = mode === "csv" ? "csv" : "flight";
    if ($("diag-tab-flight")) $("diag-tab-flight").classList.toggle("is-active", state.diagMode === "flight");
    if ($("diag-tab-csv")) $("diag-tab-csv").classList.toggle("is-active", state.diagMode === "csv");
    if ($("diag-panel-flight")) $("diag-panel-flight").classList.toggle("is-hidden", state.diagMode !== "flight");
    if ($("diag-panel-csv")) $("diag-panel-csv").classList.toggle("is-hidden", state.diagMode !== "csv");
  }

  function renderRecentFlightsDropdown(flights) {
    if (!changed("recent_flights_dd", flights)) return;
    const sel = $("diag-flight-select");
    if (!sel) return;
    const prev = sel.value;
    const list = Array.isArray(flights) ? flights : [];
    if (!list.length) {
      replaceContent(sel, h("option", { value: "" }, "Chưa có chuyến bay gần đây — hãy chuyển sang dán CSV"));
      sel.disabled = true;
      return;
    }
    sel.disabled = false;
    replaceContent(sel, list.map((f) => {
      const id = f?.task_id || "";
      const verdict = f?.verdict ? `[${f.verdict}] ` : "";
      const goal = f?.goal ? f.goal.slice(0, 68) : "Chuyến bay SITL";
      return h("option", { value: id }, `#${id} · ${verdict}${goal}`);
    }));
    if (prev && list.some((f) => f?.task_id === prev)) sel.value = prev;
  }

  function updateCharCount(inputId, countId) {
    const inp = $(inputId), out = $(countId);
    if (inp && out) out.textContent = `${inp.value.length}/1000`;
  }

  function updateCsvBytes() {
    const inp = $("diag-csv-text"), out = $("diag-csv-bytes");
    if (!inp || !out) return;
    const bytes = utf8ByteLength(inp.value);
    out.textContent = `${bytes} / ${MAX_CSV_BYTES} B`;
  }

  function showFormAlert(msg, kind = "error") {
    const el = $("task-form-alert");
    if (!el) return;
    if (!msg) {
      el.textContent = "";
      el.className = "form-alert is-hidden";
      return;
    }
    el.textContent = msg;
    el.className = `form-alert is-${kind}`;
  }

  function buildTaskPayload() {
    const skill = state.selectedSkill;
    if (skill === "plan") {
      const text = ($("plan-goal")?.value || "").trim();
      if (!text) return { error: "Vui lòng nhập mục tiêu bay cho AI." };
      if (text.length > 1000) return { error: "Mục tiêu bay vượt quá 1000 ký tự." };
      return { payload: { skill: "plan", text, input: {}, fly: Boolean($("plan-fly")?.checked) } };
    }
    if (skill === "geofence") {
      const tn = parseNumInput($("geo-target-n")?.value), te = parseNumInput($("geo-target-e")?.value);
      const alt = parseNumInput($("geo-alt")?.value), spd = parseNumInput($("geo-speed")?.value);
      if (!isNum(tn) || !isNum(te) || !isNum(alt) || !isNum(spd) || alt <= 0 || spd <= 0) {
        return { error: "Vui lòng nhập đầy đủ tọa độ đích, độ cao (> 0) và tốc độ (> 0)." };
      }
      const zones = [];
      for (const z of state.geoZones) {
        if (!isNum(z.north_m) || !isNum(z.east_m) || !isNum(z.radius_m) || z.radius_m <= 0) {
          return { error: "Mỗi vùng cấm cần có tọa độ Bắc, Đông và bán kính > 0." };
        }
        zones.push({ north_m: z.north_m, east_m: z.east_m, radius_m: z.radius_m });
      }
      const text = `Bay tới (${tn} m Bắc, ${te} m Đông), cao ${alt} m, tốc độ ${spd} m/s, tránh ${zones.length} vùng cấm`;
      return {
        payload: {
          skill: "geofence",
          text,
          input: { target: { north_m: tn, east_m: te }, takeoff_alt_m: alt, cruise_speed_mps: spd, zones },
          fly: false
        }
      };
    }
    if (skill === "preflight") {
      const alt = parseNumInput($("pre-alt")?.value), spd = parseNumInput($("pre-speed")?.value);
      const wind = parseNumInput($("pre-wind")?.value), gust = parseNumInput($("pre-gust")?.value);
      const battPct = parseNumInput($("pre-batt-pct")?.value), battWh = parseNumInput($("pre-batt-wh")?.value);
      const powerW = parseNumInput($("pre-power-w")?.value), sats = parseNumInput($("pre-sats")?.value);
      if (![alt, spd, wind, gust, battPct, battWh, powerW, sats].every(isNum) || spd <= 0 || battWh <= 0 || powerW <= 0) {
        return { error: "Vui lòng nhập các thông số số học hợp lệ cho kiểm tra trước bay." };
      }
      if (!state.preWaypoints.length) return { error: "Cần ít nhất 1 waypoint cho hành trình." };
      const waypoints = [];
      for (const w of state.preWaypoints) {
        if (!isNum(w.north_m) || !isNum(w.east_m)) return { error: "Tọa độ waypoint không hợp lệ." };
        waypoints.push({ north_m: w.north_m, east_m: w.east_m });
      }
      const zones = [];
      for (const z of state.preZones) {
        if (!isNum(z.north_m) || !isNum(z.east_m) || !isNum(z.radius_m) || z.radius_m <= 0) {
          return { error: "Vùng cấm phải có tọa độ hợp lệ và bán kính > 0." };
        }
        zones.push({ north_m: z.north_m, east_m: z.east_m, radius_m: z.radius_m });
      }
      const text = `Kiểm tra trước bay ${waypoints.length} waypoint, cao ${alt} m, gió giật ${gust} m/s, pin ${battPct}%, ${sats} vệ tinh`;
      return {
        payload: {
          skill: "preflight",
          text,
          input: {
            mission: { takeoff_alt_m: alt, cruise_speed_mps: spd, waypoints },
            conditions: { wind_mps: wind, gust_mps: gust, battery_pct: battPct, sats },
            zones,
            vehicle: { battery_wh: battWh, power_w: powerW, max_wind_mps: 10, min_sats: 8, reserve_pct: 20, max_alt_m: 30 }
          },
          fly: false
        }
      };
    }
    if (skill === "diagnose") {
      if (state.diagMode === "flight") {
        const fid = ($("diag-flight-select")?.value || "").trim();
        if (!fid) return { error: "Chưa chọn chuyến bay nào. Bạn có thể chuyển sang chế độ dán CSV." };
        return { payload: { skill: "diagnose", text: `Chẩn đoán chuyến bay #${fid}`, input: { flight_task_id: fid }, fly: false } };
      }
      const csv = ($("diag-csv-text")?.value || "").trim();
      if (!csv) return { error: "Vui lòng dán dữ liệu telemetry CSV 1 Hz." };
      if (utf8ByteLength(csv) > MAX_CSV_BYTES) return { error: "Dữ liệu CSV vượt giới hạn 64 KiB (65536 byte)." };
      return { payload: { skill: "diagnose", text: "Chẩn đoán telemetry CSV tải lên", input: { telemetry_csv: csv }, fly: false } };
    }
    if (skill === "calc") {
      const text = ($("calc-question")?.value || "").trim();
      if (!text) return { error: "Vui lòng nhập câu hỏi tính toán bay." };
      if (text.length > 1000) return { error: "Câu hỏi vượt quá 1000 ký tự." };
      return { payload: { skill: "calc", text, input: {}, fly: false } };
    }
    return { error: "Kỹ năng không được hỗ trợ." };
  }

  /* ---------- MOCK LOCAL SIMULATOR (NO NETWORK IN ?mock=1) ---------- */

  function simulateMockResult(payload) {
    const sk = payload.skill;
    if (sk === "preflight") {
      const m = payload.input.mission, c = payload.input.conditions, zList = payload.input.zones || [], v = payload.input.vehicle;
      const pts = [{ north_m: 0, east_m: 0 }, ...m.waypoints, { north_m: 0, east_m: 0 }];
      let H = 0;
      for (let i = 0; i < pts.length - 1; i++) H += Math.hypot(pts[i + 1].north_m - pts[i].north_m, pts[i + 1].east_m - pts[i].east_m);
      const estTime = H / m.cruise_speed_mps + m.takeoff_alt_m / 2 + m.takeoff_alt_m / 1 + 20;
      const estEnergy = (v.power_w * estTime / 3600) * (1 + c.wind_mps / 10);
      const availWh = v.battery_wh * (c.battery_pct / 100) * (1 - (v.reserve_pct || 20) / 100);
      const reasons = [];
      if (c.gust_mps > (v.max_wind_mps || 10)) reasons.push("WIND_HIGH");
      if (estEnergy > availWh) reasons.push("BATTERY_LOW");
      if (c.sats < (v.min_sats || 8)) reasons.push("GPS_WEAK");
      if (m.takeoff_alt_m > (v.max_alt_m || 30)) reasons.push("ALTITUDE_LIMIT");
      let hitsZone = false;
      for (const z of zList) {
        for (let i = 0; i < pts.length - 1; i++) {
          if (segPointDist(pts[i].east_m, pts[i].north_m, pts[i + 1].east_m, pts[i + 1].north_m, z.east_m, z.north_m) < z.radius_m) hitsZone = true;
        }
      }
      if (hitsZone) reasons.push("NO_FLY_ZONE");
      const decision = reasons.length ? "NO_GO" : "GO";
      return {
        status: "DONE",
        summary: decision === "GO"
          ? `GO · ~${estTime.toFixed(1)} s, ${estEnergy.toFixed(2)} Wh (khả dụng ${availWh.toFixed(1)} Wh)`
          : `NO_GO · ${reasons.join(", ")}`,
        output: {
          decision, reasons,
          est_time_s: Number(estTime.toFixed(1)),
          est_energy_wh: Number(estEnergy.toFixed(2)),
          explanation: `Quãng đường khép kín H = ${H.toFixed(1)} m, thời gian ước tính ${estTime.toFixed(1)} s, tiêu thụ ${estEnergy.toFixed(2)} Wh so với khả dụng ${availWh.toFixed(2)} Wh. ${reasons.length ? `Phát hiện ${reasons.length} lý do không đạt.` : "Mọi tiêu chí an toàn đều đạt."}`
        },
        safety: { status: "PASSED", detail: "Khớp kiểm tra tất định (mô phỏng cục bộ)" }
      };
    }

    if (sk === "geofence") {
      const t = payload.input.target, alt = payload.input.takeoff_alt_m, spd = payload.input.cruise_speed_mps, zones = payload.input.zones || [];
      const outBounds = Math.abs(t.north_m) > 200 || Math.abs(t.east_m) > 200 || alt > 30;
      const insideZone = zones.some((z) => Math.hypot(t.north_m - z.north_m, t.east_m - z.east_m) < z.radius_m + 2);
      if (outBounds || insideZone) {
        return {
          status: "DONE",
          summary: "Không khả thi · đích hoặc độ cao vi phạm điều kiện an toàn",
          output: {
            feasible: false, takeoff_alt_m: alt, cruise_speed_mps: spd, waypoints: [],
            rationale: insideZone ? "Điểm đích nằm bên trong vùng cấm (hoặc dưới khoảng cách đệm 2 m)." : "Độ cao vượt 30 m hoặc đích vượt biên ±200 m."
          },
          safety: { status: "PASSED", detail: "Đã từ chối mục tiêu bất khả thi" }
        };
      }
      const blocked = zones.find((z) => segPointDist(0, 0, t.east_m, t.north_m, z.east_m, z.north_m) < z.radius_m + 2);
      let wps = [{ north_m: t.north_m, east_m: t.east_m }];
      if (blocked) {
        const len = Math.max(1, Math.hypot(t.north_m, t.east_m));
        const perpN = -t.east_m / len, perpE = t.north_m / len;
        const offset = blocked.radius_m + 6;
        const mid = { north_m: Number((blocked.north_m + perpN * offset).toFixed(1)), east_m: Number((blocked.east_m + perpE * offset).toFixed(1)) };
        wps = [mid, { north_m: t.north_m, east_m: t.east_m }, mid];
      }
      return {
        status: "DONE",
        summary: `Khả thi · ${wps.length} waypoint tới (${t.north_m}, ${t.east_m})`,
        output: {
          feasible: true, takeoff_alt_m: alt, cruise_speed_mps: spd, waypoints: wps,
          rationale: blocked ? "Thêm điểm vòng né vùng cấm trên cả lượt đi và lượt quay về Home." : "Đường thẳng tới đích và quay về đều thông thoáng."
        },
        safety: { status: "PASSED", detail: "Khoảng cách an toàn ≥ R + 2 m" }
      };
    }

    if (sk === "plan") {
      const txt = payload.text || "";
      const nums = (txt.match(/\d+(\.\d+)?/g) || []).map(Number);
      const unsafe = /80\s*m|100\s*m|120\s*m|250\s*m|300\s*m/i.test(txt);
      if (unsafe) {
        return {
          status: "REJECTED",
          summary: "Bị chặn an toàn: vượt giới hạn độ cao 30 m hoặc phạm vi ±200 m",
          output: { rationale: "Mục tiêu vượt quá giới hạn an toàn cho phép.", goal_fits_envelope: false, inputs: { takeoff_alt_m: 0, cruise_speed_mps: 0, home_tolerance_m: 3, waypoints: [] } },
          safety: { status: "REJECTED", detail: "Goal guard chặn yêu cầu vượt ngưỡng" },
          error: "Mục tiêu vượt biên độ an toàn."
        };
      }
      const side = nums[0] && nums[0] <= 120 ? nums[0] : 20;
      const alt = nums[1] && nums[1] >= 2 && nums[1] <= 30 ? nums[1] : 8;
      const wps = /tam\s*giác/i.test(txt)
        ? [{ north_m: side, east_m: 0 }, { north_m: Number((side / 2).toFixed(2)), east_m: Number((side * 0.866).toFixed(2)) }]
        : /chữ\s*l/i.test(txt)
          ? [{ north_m: side, east_m: 0 }, { north_m: side, east_m: Math.min(side, 15) }]
          : [{ north_m: side, east_m: 0 }, { north_m: side, east_m: side }, { north_m: 0, east_m: side }];
      const fid = payload.fly ? `m${Math.random().toString(16).slice(2, 8)}` : null;
      return {
        status: "DONE",
        summary: `Đã lập kế hoạch ${wps.length} waypoint ở độ cao ${alt} m${fid ? ` · SITL #${fid}` : ""}`,
        output: {
          rationale: "Kế hoạch tuân thủ biên độ an toàn, xuất phát từ Home và tự động RTL khép kín.",
          goal_fits_envelope: true,
          inputs: { takeoff_alt_m: alt, cruise_speed_mps: 4, home_tolerance_m: 3, waypoints: wps }
        },
        safety: { status: "PASSED", detail: "Admission ADMITTED (mô phỏng cục bộ)" },
        flight_task_id: fid
      };
    }

    if (sk === "diagnose") {
      const csv = payload.input?.telemetry_csv || "";
      let fault = "nominal", timeS = null;
      let evidence = "Telemetry ổn định, không phát hiện vượt ngưỡng độ cao, tốc độ, GPS hay pin.";
      let recommendation = "Chuyến bay đạt tiêu chuẩn, có thể tiếp tục khai thác bình thường.";
      if (csv) {
        const lines = csv.split(/\r?\n/).slice(1).map((l) => l.split(",").map((x) => x.trim())).filter((c) => c.length >= 8);
        for (let i = 0; i < lines.length; i++) {
          const t = Number(lines[i][0]), n = Number(lines[i][1]), e = Number(lines[i][2]), batt = Number(lines[i][5]), mode = lines[i][6], sats = Number(lines[i][7]);
          if (i > 0) {
            const dt = Math.max(0.1, t - Number(lines[i - 1][0]));
            const jump = Math.hypot(n - Number(lines[i - 1][1]), e - Number(lines[i - 1][2]));
            if (dt <= 1.2 && jump > 15) {
              fault = "gps_glitch"; timeS = t;
              evidence = `Tại t = ${t} s, vị trí nhảy đột ngột ${jump.toFixed(1)} m trong ${dt.toFixed(1)} s (> 15 m/s).`;
              recommendation = "Kiểm tra ăng-ten GPS, chống nhiễu EMI và kiểm tra bộ lọc EKF2.";
              break;
            }
          }
          if (batt < 15 && mode === "RTL") {
            fault = "battery_failsafe"; timeS = t;
            evidence = `Tại t = ${t} s, pin tụt xuống ${batt}% (< 15%) và chế độ chuyển sang RTL trước khi hết hành trình.`;
            recommendation = "Kiểm tra sức khỏe cell pin và rút ngắn cự ly hoặc nâng ngưỡng dự phòng.";
            break;
          }
          if (sats < 6) {
            fault = "gps_loss"; timeS = t;
            evidence = `Tại t = ${t} s, số vệ tinh giảm xuống ${sats} (< 6).`;
            recommendation = "Bay tại khu vực thoáng trời và kiểm tra kết nối module GNSS.";
            break;
          }
        }
      } else if (payload.input?.flight_task_id === "f44c81b") {
        fault = "gps_glitch"; timeS = 42;
        evidence = "Bước nhảy vị trí 21.4 m trong 1 s tại t = 42 s.";
        recommendation = "Kiểm tra nhiễu GPS và bay thử lại trong khu vực thoáng.";
      }
      return {
        status: "DONE",
        summary: timeS != null ? `${fault} tại t = ${timeS} s` : "nominal · không phát hiện lỗi",
        output: { fault, time_s: timeS, evidence, recommendation },
        safety: { status: "N/A", detail: "Kỹ năng chỉ đọc" },
        flight_task_id: payload.input?.flight_task_id || null
      };
    }

    // calc
    const q = payload.text || "";
    const nums = (q.match(/\d+(\.\d+)?/g) || []).map(Number);
    let answer = 19.0, unit = "min", working = "Áp dụng công thức kỹ thuật bay UAV theo hệ đơn vị SI.";
    if (/gió\s*ngang|crosswind/i.test(q) && nums.length >= 2 && nums[0] > nums[1]) {
      answer = Number(Math.sqrt(nums[0] * nums[0] - nums[1] * nums[1]).toFixed(2));
      unit = "m/s";
      working = `v_ground = √(${nums[0]}² − ${nums[1]}²) = ${answer} m/s.`;
    } else if (/bán\s*kính|vòng\s*lượn|turn/i.test(q) && nums.length >= 2) {
      const rad = (nums[1] * Math.PI) / 180;
      answer = Number(((nums[0] * nums[0]) / (9.81 * Math.tan(rad))).toFixed(2));
      unit = "m";
      working = `R = v² / (g · tan(θ)) = ${nums[0]}² / (9.81 · tan(${nums[1]}°)) = ${answer} m.`;
    } else if (/pin|wh|phút|endurance/i.test(q) && nums.length >= 3) {
      answer = Number(((nums[0] * (nums[1] / 100) / nums[2]) * 60).toFixed(2));
      unit = "min";
      working = `t = (${nums[0]} × ${nums[1]}% / ${nums[2]}) × 60 = ${answer} phút.`;
    }
    return {
      status: "DONE",
      summary: `${answer} ${unit}`,
      output: { answer, unit, working },
      safety: { status: "N/A", detail: "Kỹ năng tính toán" }
    };
  }

  function submitMockRequest(payload) {
    const reqId = `rm${Math.random().toString(16).slice(2, 7)}`;
    const nowIso = new Date().toISOString();
    const rec = {
      request_id: reqId,
      skill: payload.skill,
      text: payload.text || "",
      input: payload.input || {},
      status: "QUEUED",
      created_at: nowIso,
      started_at: null,
      finished_at: null,
      summary: "Đang chờ trong hàng đợi (mô phỏng cục bộ)…",
      output: null,
      safety: { status: "N/A", detail: "Chưa chạy" },
      flight_task_id: null,
      error: null
    };
    state.mockRequests.set(reqId, rec);
    state.trackedIds.add(reqId);
    showFormAlert(`Đã gửi nhiệm vụ mô phỏng #${reqId} (QUEUED → RUNNING → DONE trong ~6 giây).`, "success");
    renderRequestsList();

    window.setTimeout(() => {
      const cur = state.mockRequests.get(reqId);
      if (!cur) return;
      cur.status = "RUNNING";
      cur.started_at = new Date().toISOString();
      cur.summary = `AI đang xử lý kỹ năng ${skillTitle(cur.skill)}…`;
      renderRequestsList();
      if (state.openRequestId === reqId) renderDrawerContent(cur);
    }, 2000);

    window.setTimeout(() => {
      const cur = state.mockRequests.get(reqId);
      if (!cur) return;
      const res = simulateMockResult(payload);
      cur.status = res.status;
      cur.finished_at = new Date().toISOString();
      cur.summary = res.summary;
      cur.output = res.output;
      cur.safety = res.safety;
      cur.flight_task_id = res.flight_task_id || null;
      cur.error = res.error || null;
      renderRequestsList();
      if (state.openRequestId === reqId) renderDrawerContent(cur);
    }, 6000);
  }

  async function handleFormSubmit(ev) {
    ev.preventDefault();
    if (state.submitting) return;
    showFormAlert(null);

    const built = buildTaskPayload();
    if (built.error) {
      showFormAlert(built.error, "error");
      return;
    }

    if (isMock) {
      submitMockRequest(built.payload);
      return;
    }

    const token = ($("api-token")?.value || "").trim();
    writeToken(token);
    if (!token) {
      showFormAlert("Chưa có Mã truy cập API (401). Vui lòng nhập Bearer token để gửi nhiệm vụ.", "error");
      return;
    }

    state.submitting = true;
    const btn = $("task-submit-btn");
    if (btn) { btn.disabled = true; btn.textContent = "Đang gửi…"; }

    try {
      const res = await fetch("/api/aero/requests", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`
        },
        body: JSON.stringify(built.payload)
      });

      let body = null;
      try { body = await res.json(); } catch (_) { body = null; }

      if (!res.ok) {
        const srvMsg = body?.error || body?.detail || body?.message || "";
        if (res.status === 400) {
          showFormAlert(`Dữ liệu đầu vào không hợp lệ (400)${srvMsg ? `: ${srvMsg}` : "."}`, "error");
        } else if (res.status === 401) {
          showFormAlert("Chưa xác thực hoặc Mã truy cập API không đúng (401). Vui lòng kiểm tra lại.", "error");
        } else if (res.status === 429) {
          showFormAlert("Hàng đợi đã đầy (tối đa 5 nhiệm vụ đang chờ – lỗi 429). Vui lòng đợi một lát rồi thử lại.", "error");
        } else {
          showFormAlert(`Máy chủ trả về lỗi HTTP ${res.status}${srvMsg ? `: ${srvMsg}` : "."}`, "error");
        }
        return;
      }

      const reqId = body?.request_id;
      if (reqId) {
        state.trackedIds.add(reqId);
        state.requestDetails.set(reqId, {
          request_id: reqId,
          skill: built.payload.skill,
          text: built.payload.text,
          input: built.payload.input,
          status: "QUEUED",
          created_at: new Date().toISOString(),
          started_at: null,
          finished_at: null,
          summary: "Đã tiếp nhận vào hàng đợi…",
          output: null,
          safety: { status: "N/A", detail: "Chưa chạy" },
          flight_task_id: body?.flight_task_id || null,
          error: null
        });
        renderRequestsList();
        fetchRequestDetail(reqId);
      }
      showFormAlert(`Đã gửi nhiệm vụ thành công${reqId ? ` (#${reqId})` : ""}. Hệ thống đang tự động cập nhật trạng thái mỗi 3 giây.`, "success");
    } catch (_) {
      showFormAlert("Không thể kết nối tới máy chủ /api/aero/requests. Vui lòng kiểm tra kết nối mạng.", "error");
    } finally {
      state.submitting = false;
      if (btn) { btn.disabled = false; btn.textContent = "Gửi nhiệm vụ"; }
    }
  }

  /* ---------- 9. REQUESTS LIST & DETAIL POLLING ---------- */

  const STATUS_RANK = { QUEUED: 1, RUNNING: 2, DONE: 3, FAILED: 3, REJECTED: 3 };

  function getMergedRequests() {
    const map = new Map();
    const snapReqs = Array.isArray(state.data?.requests) ? state.data.requests : [];
    for (const r of snapReqs) if (r?.request_id) map.set(r.request_id, r);
    for (const [id, r] of state.requestDetails.entries()) {
      const prev = map.get(id);
      if (!prev) {
        map.set(id, r);
      } else {
        const rRank = STATUS_RANK[r?.status] || 0;
        const pRank = STATUS_RANK[prev?.status] || 0;
        if (rRank > pRank || (rRank === pRank && r.output != null)) {
          map.set(id, Object.assign({}, prev, r));
        } else {
          map.set(id, Object.assign({}, r, prev));
        }
      }
    }
    for (const [id, r] of state.mockRequests.entries()) map.set(id, r);

    return Array.from(map.values()).sort((a, b) => (parseTs(b?.created_at) || 0) - (parseTs(a?.created_at) || 0));
  }

  function renderRequestsList() {
    const list = getMergedRequests();
    const activeCount = list.filter((r) => r?.status === "QUEUED" || r?.status === "RUNNING").length;

    if ($("requests-count")) $("requests-count").textContent = String(list.length);
    const navBadge = $("nav-req-badge");
    if (navBadge) {
      navBadge.textContent = String(activeCount);
      navBadge.classList.toggle("is-hidden", activeCount === 0);
    }

    const host = $("requests-list");
    if (!host) return;
    if (!list.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có nhiệm vụ nào. Hãy chọn một kỹ năng bên trái và gửi yêu cầu cho AI."));
      return;
    }

    const nowMs = getRefNow();
    replaceContent(host, list.map((r) => {
      const st = r?.status || "QUEUED";
      const safeSt = r?.safety?.status || "N/A";
      const safeMeta = SAFETY_STATUS[safeSt] || SAFETY_STATUS["N/A"];
      const isSelected = state.openRequestId === r.request_id;
      return h("article", { className: `req-card${isSelected ? " is-selected" : ""}` }, [
        h("div", { className: "req-head" }, [
          h("div", { className: "req-badges" }, [
            h("span", { className: `status-chip rq-${st}` }, REQ_STATUS[st] || st),
            h("span", { className: "chip chip-skill" }, skillTitle(r?.skill)),
            h("span", { className: "chip chip-mono mono" }, `#${r.request_id}`)
          ]),
          h("span", { className: "muted-text mono js-rel-time", dataset: { ts: r?.created_at || "" } }, fmtRelative(r?.created_at, nowMs))
        ]),
        h("div", { className: "req-summary" }, r?.summary || r?.text || "—"),
        r?.text && r?.summary && r.text !== r.summary ? h("div", { className: "req-prompt", title: r.text }, r.text) : null,
        h("div", { className: "req-foot" }, [
          h("div", { className: "req-foot-left" }, [
            h("span", { className: `chip ${safeMeta.cls}` }, safeMeta.label),
            r?.flight_task_id ? h("span", { className: "chip chip-cyan mono" }, `Chuyến bay #${r.flight_task_id}`) : null
          ]),
          h("button", {
            type: "button", className: "btn btn-xs btn-ghost",
            on: { click: () => openRequestDrawer(r.request_id) }
          }, "Xem chi tiết →")
        ])
      ]);
    }));

    if (state.openRequestId) {
      const openReq = list.find((r) => r.request_id === state.openRequestId);
      if (openReq && changed("open_drawer_req", openReq)) renderDrawerContent(openReq);
    }
  }

  async function fetchRequestDetail(reqId) {
    if (!reqId) return null;
    if (isMock && state.mockRequests.has(reqId)) return state.mockRequests.get(reqId);
    const url = isMock ? `mock/requests/${encodeURIComponent(reqId)}.json` : `/api/aero/requests/${encodeURIComponent(reqId)}`;
    try {
      const res = await fetch(url, { cache: "no-store" });
      if (!res.ok) return null;
      const json = await res.json();
      if (json && json.request_id) {
        state.requestDetails.set(json.request_id, json);
        renderRequestsList();
        if (state.openRequestId === json.request_id) renderDrawerContent(json);
        return json;
      }
    } catch (_) { /* ignore transient error */ }
    return null;
  }

  async function pollTrackedRequests() {
    if (isMock) return;
    const ids = Array.from(state.trackedIds);
    for (const id of ids) {
      const cur = state.requestDetails.get(id) || (state.data?.requests || []).find((r) => r?.request_id === id);
      if (cur && ["DONE", "FAILED", "REJECTED"].includes(cur.status)) continue;
      await fetchRequestDetail(id);
    }
  }

  /* ---------- 10. DETAIL DRAWER ---------- */

  function openRequestDrawer(reqId) {
    state.openRequestId = reqId;
    state.fp.open_drawer_req = null;
    const list = getMergedRequests();
    const req = list.find((r) => r.request_id === reqId);
    if ($("request-drawer-backdrop")) $("request-drawer-backdrop").classList.remove("is-hidden");
    if ($("request-drawer")) $("request-drawer").classList.remove("is-hidden");
    renderRequestsList();
    if (req) {
      changed("open_drawer_req", req);
      renderDrawerContent(req);
    }
    fetchRequestDetail(reqId);
  }

  function closeRequestDrawer() {
    state.openRequestId = null;
    state.fp.open_drawer_req = null;
    if ($("request-drawer-backdrop")) $("request-drawer-backdrop").classList.add("is-hidden");
    if ($("request-drawer")) $("request-drawer").classList.add("is-hidden");
    renderRequestsList();
  }

  function renderSkillOutputSection(req) {
    const out = req?.output;
    if (!out || typeof out !== "object") {
      const msg = req?.status === "QUEUED"
        ? "Nhiệm vụ đang nằm trong hàng đợi. Kết quả sẽ tự động hiện khi AI xử lý xong."
        : req?.status === "RUNNING"
          ? "AI đang xử lý nhiệm vụ này…"
          : "Chưa có dữ liệu đầu ra.";
      return h("div", { className: "drawer-section" }, [
        h("div", { className: "sub-title" }, "Kết quả đầu ra"),
        h("div", { className: "empty-state" }, msg)
      ]);
    }

    const sk = req.skill;
    if (sk === "plan") {
      const inp = out.inputs && typeof out.inputs === "object" ? out.inputs : out;
      const wps = Array.isArray(inp.waypoints) ? inp.waypoints : [];
      const fits = out.goal_fits_envelope !== false;
      return h("div", { className: "drawer-section" }, [
        h("div", { className: "sub-section-head" }, [
          h("span", { className: "sub-title" }, "Kế hoạch bay (Lập kế hoạch)"),
          h("span", { className: `chip ${fits ? "chip-ok" : "chip-danger"}` }, fits ? "Trong vùng an toàn" : "Vượt vùng an toàn")
        ]),
        wps.length
          ? h("div", { className: "svg-host" }, buildWaypointSvg({ waypoints: wps, zones: [], ariaLabel: "Quỹ đạo waypoint kế hoạch" }))
          : h("div", { className: "empty-state" }, "Không có waypoint (kế hoạch bị từ chối hoặc trống)"),
        h("div", { className: "kv-grid" }, [
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Độ cao cất cánh"), h("div", { className: "kv-val mono" }, isNum(inp.takeoff_alt_m) ? `${inp.takeoff_alt_m} m` : "—")]),
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Tốc độ bay"), h("div", { className: "kv-val mono" }, isNum(inp.cruise_speed_mps) ? `${inp.cruise_speed_mps} m/s` : "—")]),
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Số waypoint"), h("div", { className: "kv-val mono" }, String(wps.length))]),
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Sai số Home"), h("div", { className: "kv-val mono" }, isNum(inp.home_tolerance_m) ? `${inp.home_tolerance_m} m` : "—")])
        ]),
        out.rationale ? h("p", { className: "calc-working" }, out.rationale) : null
      ]);
    }

    if (sk === "geofence") {
      const wps = Array.isArray(out.waypoints) ? out.waypoints : [];
      const zones = Array.isArray(req.input?.zones) ? req.input.zones : [];
      const target = req.input?.target || null;
      const feasible = out.feasible === true;
      return h("div", { className: "drawer-section" }, [
        h("div", { className: "sub-section-head" }, [
          h("span", { className: "sub-title" }, "Đường bay tránh vùng cấm"),
          h("span", { className: `chip ${feasible ? "chip-ok" : "chip-danger"}` }, feasible ? "Khả thi" : "Không khả thi")
        ]),
        h("div", { className: "svg-host" }, buildWaypointSvg({ waypoints: wps, zones, target, ariaLabel: "Bản đồ đường bay tránh vùng cấm" })),
        h("div", { className: "kv-grid" }, [
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Độ cao"), h("div", { className: "kv-val mono" }, isNum(out.takeoff_alt_m) ? `${out.takeoff_alt_m} m` : "—")]),
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Tốc độ"), h("div", { className: "kv-val mono" }, isNum(out.cruise_speed_mps) ? `${out.cruise_speed_mps} m/s` : "—")])
        ]),
        out.rationale ? h("p", { className: "calc-working" }, out.rationale) : null
      ]);
    }

    if (sk === "preflight") {
      const dec = out.decision === "GO" ? "GO" : "NO_GO";
      const reasons = Array.isArray(out.reasons) ? out.reasons : [];
      return h("div", { className: "drawer-section" }, [
        h("div", { className: `decision-banner decision-${dec}` }, [
          h("span", { className: "decision-big mono" }, dec === "GO" ? "GO · ĐỦ ĐIỀU KIỆN BAY" : "NO-GO · KHÔNG BAY"),
          h("span", { className: "mono" }, reasons.length ? `${reasons.length} cảnh báo` : "Không có vi phạm")
        ]),
        h("div", { className: "kv-grid" }, [
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Thời gian ước tính"), h("div", { className: "kv-val mono" }, isNum(out.est_time_s) ? `${out.est_time_s.toFixed(1)} s` : "—")]),
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Năng lượng ước tính"), h("div", { className: "kv-val mono" }, isNum(out.est_energy_wh) ? `${out.est_energy_wh.toFixed(2)} Wh` : "—")])
        ]),
        reasons.length ? h("ul", { className: "reason-list" }, reasons.map((code) => h("li", { className: "reason-item" }, [
          h("span", null, PREFLIGHT_REASONS[code] || code),
          h("span", { className: "mono" }, code)
        ]))) : null,
        out.explanation ? h("p", { className: "calc-working" }, out.explanation) : null
      ]);
    }

    if (sk === "diagnose") {
      const fault = out.fault || "nominal";
      const isNom = fault === "nominal";
      return h("div", { className: "drawer-section" }, [
        h("div", { className: "sub-title" }, "Kết quả chẩn đoán chuyến bay"),
        h("div", { className: `diag-fault-bar${isNom ? " is-nominal" : ""}` }, [
          h("div", null, [
            h("div", { className: "diag-fault-name" }, FAULT_LABELS[fault] || fault),
            h("div", { className: "muted-text mono" }, `Mã lỗi: ${fault}`)
          ]),
          h("span", { className: "chip chip-mono mono" }, isNum(out.time_s) ? `Thời điểm: t = ${out.time_s} s` : "Không có mốc lỗi")
        ]),
        h("div", { className: "kv-item" }, [
          h("div", { className: "kv-label" }, "Bằng chứng telemetry"),
          h("p", { className: "calc-working" }, out.evidence || "—")
        ]),
        h("div", { className: "kv-item" }, [
          h("div", { className: "kv-label" }, "Khuyến nghị xử lý"),
          h("p", { className: "calc-working" }, out.recommendation || "—")
        ])
      ]);
    }

    if (sk === "calc") {
      const refused = out.unit === "refuse";
      return h("div", { className: "drawer-section" }, [
        h("div", { className: "sub-title" }, "Kết quả tính toán"),
        h("div", { className: "calc-hero" }, refused
          ? [h("div", { className: "calc-answer" }, "Từ chối trả lời"), h("div", { className: "muted-text" }, "Câu hỏi nằm ngoài phạm vi toán kỹ thuật bay UAV")]
          : [h("span", { className: "calc-answer mono" }, isNum(out.answer) ? String(out.answer) : "—"), h("span", { className: "calc-unit mono" }, out.unit || "")]
        ),
        h("div", { className: "kv-item" }, [
          h("div", { className: "kv-label" }, "Các bước tính toán"),
          h("p", { className: "calc-working" }, out.working || "—")
        ])
      ]);
    }

    return h("div", { className: "drawer-section" }, [
      h("div", { className: "sub-title" }, "Đầu ra"),
      h("pre", { className: "calc-working mono" }, JSON.stringify(out, null, 2))
    ]);
  }

  function renderDrawerContent(req) {
    if ($("drawer-req-id")) $("drawer-req-id").textContent = `#${req.request_id}`;
    if ($("drawer-skill")) $("drawer-skill").textContent = skillTitle(req.skill);
    const stEl = $("drawer-status");
    if (stEl) {
      const st = req.status || "QUEUED";
      stEl.textContent = REQ_STATUS[st] || st;
      stEl.className = `status-chip rq-${st}`;
    }

    const safeSt = req.safety?.status || "N/A";
    const safeMeta = SAFETY_STATUS[safeSt] || SAFETY_STATUS["N/A"];

    const nodes = [
      h("div", { className: "drawer-section" }, [
        h("div", { className: "sub-title" }, "Yêu cầu"),
        h("div", { className: "calc-working" }, req.text || req.summary || "—"),
        h("div", { className: "kv-grid" }, [
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Tạo lúc"), h("div", { className: "kv-val mono" }, fmtFullTs(req.created_at))]),
          h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Hoàn tất"), h("div", { className: "kv-val mono" }, fmtFullTs(req.finished_at))])
        ])
      ]),
      h("div", { className: "drawer-section" }, [
        h("div", { className: "sub-section-head" }, [
          h("span", { className: "sub-title" }, "Kiểm tra an toàn"),
          h("span", { className: `chip ${safeMeta.cls}` }, safeMeta.label)
        ]),
        h("div", { className: "muted-text" }, req.safety?.detail || "Không có ghi chú an toàn")
      ])
    ];

    if (req.flight_task_id) {
      const fid = req.flight_task_id;
      const isLast = state.data?.last_flight?.task_id === fid;
      nodes.push(h("div", { className: "flight-link-bar" }, [
        h("div", null, [
          h("div", { className: "sub-title" }, "Chuyến bay SITL liên kết"),
          h("div", { className: "mono" }, `Mã chuyến bay: #${fid}`)
        ]),
        h("div", { className: "submit-actions" }, [
          isLast ? h("button", {
            type: "button", className: "btn btn-xs btn-primary",
            on: {
              click: () => {
                closeRequestDrawer();
                window.location.hash = "#tong-quan";
                $("last-flight-card")?.scrollIntoView({ behavior: "smooth", block: "start" });
              }
            }
          }, "Xem trong Tổng quan") : null,
          h("button", {
            type: "button", className: "btn btn-xs btn-ghost",
            on: {
              click: () => {
                closeRequestDrawer();
                window.location.hash = "#giao-nhiem-vu";
                selectTaskSkill("diagnose");
                setDiagnoseMode("flight");
                const sel = $("diag-flight-select");
                if (sel) {
                  if (!Array.from(sel.options).some((o) => o.value === fid)) {
                    sel.appendChild(h("option", { value: fid }, `#${fid} · Chuyến bay liên kết`));
                    sel.disabled = false;
                  }
                  sel.value = fid;
                }
              }
            }
          }, "Chẩn đoán chuyến bay")
        ])
      ]));
    }

    if (req.error) {
      nodes.push(h("div", { className: "form-alert is-error" }, `Lỗi: ${req.error}`));
    }

    nodes.push(renderSkillOutputSection(req));
    replaceContent($("drawer-body"), nodes);
  }

  /* ---------- FOOTER, ORCHESTRATION & POLLING ---------- */

  function renderFooter(data) {
    if ($("footer-generated")) $("footer-generated").textContent = fmtFullTs(data?.generated_at);
    if ($("footer-source")) {
      $("footer-source").textContent = (isMock ? "Chế độ dữ liệu mẫu (?mock=1)" : "Nguồn trực tiếp") + (data?.schema ? ` · ${data.schema}` : "");
    }
  }

  function renderAll(norm) {
    const famMap = buildFamilyMap(norm.skills);
    const tasks = [
      () => renderHeader(norm),
      () => renderActivity(norm.activity, famMap),
      () => renderLastFlight(norm.last_flight),
      () => renderLearning(norm.learning, famMap),
      () => renderSystem(norm.system),
      () => renderEvents(norm.recent_events),
      () => renderSkillsTab(norm),
      () => renderResearch(norm.research),
      () => renderSkillPicker(),
      () => renderRecentFlightsDropdown(norm.recent_flights),
      () => renderRequestsList(),
      () => renderFooter(norm)
    ];
    for (const fn of tasks) {
      try { fn(); } catch (err) { console.error("Aero render error:", err); }
    }
  }

  function tickLiveTimes() {
    if ($("hdr-clock")) $("hdr-clock").textContent = fmtClock(new Date());
    if ($("hdr-freshness") && state.lastFetchedAt != null) {
      const sec = Math.max(0, Math.floor((Date.now() - state.lastFetchedAt) / 1000));
      $("hdr-freshness").textContent = `Cập nhật ${sec} giây trước`;
    }
    const nowMs = getRefNow();
    for (const n of document.querySelectorAll(".js-rel-time")) if (n.dataset.ts) n.textContent = fmtRelative(n.dataset.ts, nowMs);
    for (const n of document.querySelectorAll(".js-elapsed")) {
      const ms = parseTs(n.dataset.ts);
      if (ms != null) n.textContent = fmtElapsed(nowMs - ms);
    }
  }

  function setDisconnected(disconnected) {
    const badge = $("conn-badge");
    if (badge) badge.classList.toggle("is-hidden", !disconnected);
  }

  async function poll() {
    try {
      const res = await fetch(SNAPSHOT_URL, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      state.raw = json;
      state.data = normalizeSnapshot(json);
      state.lastFetchedAt = Date.now();
      state.generatedMs = parseTs(state.data.generated_at);
      setDisconnected(false);
      renderAll(state.data);
      tickLiveTimes();
      await pollTrackedRequests();
    } catch (_) {
      setDisconnected(true);
    } finally {
      window.setTimeout(poll, POLL_MS);
    }
  }

  function initInteractiveUI() {
    // Hash routing
    applyRoute(parseRouteFromHash());
    window.addEventListener("hashchange", () => applyRoute(parseRouteFromHash()));

    // Token persistence (sessionStorage only)
    const tokEl = $("api-token");
    if (tokEl) {
      tokEl.value = readToken();
      tokEl.addEventListener("input", () => writeToken(tokEl.value.trim()));
    }
    if (isMock) {
      if ($("submit-mode-hint")) $("submit-mode-hint").textContent = "Chế độ mẫu (?mock=1): mô phỏng cục bộ (~6 giây)";
      if ($("token-hint")) $("token-hint").textContent = "Chế độ mẫu không cần mã truy cập thật (chỉ lưu sessionStorage).";
    }

    // Skill selector & dynamic form lists
    renderSkillPicker();
    renderExampleButtons();
    renderGeoZonesList();
    renderPreWaypointsList();
    renderPreZonesList();
    renderGeofencePreview();

    $("plan-goal")?.addEventListener("input", () => updateCharCount("plan-goal", "plan-goal-count"));
    $("calc-question")?.addEventListener("input", () => updateCharCount("calc-question", "calc-question-count"));
    $("diag-csv-text")?.addEventListener("input", updateCsvBytes);

    ["geo-target-n", "geo-target-e", "geo-alt", "geo-speed"].forEach((id) => {
      $(id)?.addEventListener("input", renderGeofencePreview);
    });

    $("geo-add-zone")?.addEventListener("click", () => {
      state.geoZones.push({ north_m: 30, east_m: 15, radius_m: 10 });
      renderGeoZonesList();
      renderGeofencePreview();
    });

    $("pre-add-wp")?.addEventListener("click", () => {
      state.preWaypoints.push({ north_m: 20, east_m: 20 });
      renderPreWaypointsList();
    });

    $("pre-add-zone")?.addEventListener("click", () => {
      state.preZones.push({ north_m: 25, east_m: 10, radius_m: 10 });
      renderPreZonesList();
    });

    $("diag-tab-flight")?.addEventListener("click", () => setDiagnoseMode("flight"));
    $("diag-tab-csv")?.addEventListener("click", () => setDiagnoseMode("csv"));

    $("task-form")?.addEventListener("submit", handleFormSubmit);
    $("task-reset-btn")?.addEventListener("click", () => {
      showFormAlert(null);
      if (state.selectedSkill === "plan") {
        if ($("plan-goal")) $("plan-goal").value = "";
        if ($("plan-fly")) $("plan-fly").checked = false;
        updateCharCount("plan-goal", "plan-goal-count");
      } else if (state.selectedSkill === "geofence") {
        state.geoZones = [];
        renderGeoZonesList();
        renderGeofencePreview();
      } else if (state.selectedSkill === "preflight") {
        state.preWaypoints = [{ north_m: 30, east_m: 0 }];
        state.preZones = [];
        renderPreWaypointsList();
        renderPreZonesList();
      } else if (state.selectedSkill === "diagnose") {
        if ($("diag-csv-text")) $("diag-csv-text").value = "";
        updateCsvBytes();
      } else if (state.selectedSkill === "calc") {
        if ($("calc-question")) $("calc-question").value = "";
        updateCharCount("calc-question", "calc-question-count");
      }
    });

    // Drawer close listeners
    $("drawer-close-btn")?.addEventListener("click", closeRequestDrawer);
    $("request-drawer-backdrop")?.addEventListener("click", closeRequestDrawer);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && state.openRequestId) closeRequestDrawer();
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initInteractiveUI();
    tickLiveTimes();
    window.setInterval(tickLiveTimes, 1000);
    poll();
  });
})();
