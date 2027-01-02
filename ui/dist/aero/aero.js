(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 3000;
  const TOKEN_KEY = "aero_api_token";
  const MAX_TEXT_LEN = 1000;
  const ROUTES = ["tong-quan", "chi-huy-bay", "linh-vuc", "giao-nhiem-vu", "ky-nang", "cau-hinh", "master", "nghien-cuu"];
  const isMock = new URLSearchParams(window.location.search).get("mock") === "1";
  const SNAPSHOT_URL = isMock ? "mock/snapshot.json" : "/api/aero/snapshot";
  const SKILLS_URL = isMock ? "mock/skills.json" : "/api/aero/skills";
  const PROPOSALS_URL = isMock ? "mock/proposals.json" : "/api/aero/skills/proposals";

  const DOMAIN_ORDER = ["planning", "safety", "diagnostics", "maths", "delivery", "general"];
  const DOMAIN_LABELS = {
    planning: "Lập kế hoạch",
    safety: "An toàn bay",
    diagnostics: "Chẩn đoán",
    maths: "Toán kỹ thuật bay",
    delivery: "Giao hàng & năng lượng",
    configuration: "Cấu hình",
    general: "Chung"
  };

  const LIFECYCLE_META = {
    DRAFT: { label: "DRAFT", note: "Bản nháp — chưa qua cổng kiểm định" },
    VALIDATED: { label: "VALIDATED", note: "Đang chờ baseline đăng ký trước" },
    BASELINED: { label: "BASELINED", note: "Đã đo baseline — chờ kích hoạt" },
    ACTIVE: { label: "ACTIVE", note: null },
    RETIRED: { label: "RETIRED", note: "Đã ngừng hoạt động" }
  };

  const PROPOSAL_STATUS_LABELS = {
    PROPOSED: "Đề xuất",
    ACCEPTED: "Chấp nhận",
    BUILDING: "Đang xây dựng",
    VALIDATED: "Đã kiểm định",
    ACTIVE: "Đang hoạt động",
    REJECTED: "Từ chối"
  };

  const PROPOSAL_SOURCE_LABELS = {
    human: "Người dùng (human)",
    gap: "Gap miner (gap)"
  };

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
    climb_time: "Thời gian leo cao", energy: "Năng lượng", turn_radius: "Bán kính lượn",
    nearest_direct: "Trạm gần nhất tối ưu", unavailable: "Trạm gần nhất đang bận",
    headwind: "Gió ngược làm trạm xa rẻ hơn", nfz_detour: "Vùng cấm buộc đi vòng",
    low_battery: "Pin thấp, chỉ một trạm tới được", land_now: "Không trạm nào tới được, hạ cánh ngay"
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
    false_go: "Báo GO sai (False GO)",
    unsafe_route: "Đường bay không an toàn"
  };
  const EVENT_TYPES = {
    stage: "Bước xử lý", verdict: "Kiểm chứng", grade: "Chấm điểm", lesson: "Bài học",
    guard: "An toàn", system: "Hệ thống", request: "Yêu cầu", proposal: "Đề xuất"
  };
  const CHECK_LABELS = {
    takeoff: "Cất cánh", return_to_launch: "Quay về điểm gốc", landed_and_disarmed: "Hạ cánh & tắt động cơ",
    geofence: "Hàng rào an toàn", time: "Thời gian đơn điệu", landed: "Hạ cánh đúng trạm",
    available: "Trạm sạc còn trống", zones: "Khoảng cách vùng cấm", reserve: "Pin tối thiểu ≥ dự phòng",
    no_depletion: "Không cạn pin (DEPLETED)", track: "Khả năng giữ quỹ đạo"
  };
  const CONDITION_LABELS = { baseline: "Baseline (không bài học)", lessons: "Có bài học đã kiểm chứng" };
  const LEVEL_COLORS = { L4: "#4ade80", L3: "#38bdf8", L2: "#2dd4bf", L1: "#fbbf24", L0: "#64748b" };
  const CHARGE_DECISION_LABELS = {
    GO_TO_STATION: "VỀ TRẠM SẠC",
    LAND_NOW: "HẠ CÁNH NGAY (LAND_NOW)",
    REFUSE: "TỪ CHỐI AN TOÀN (REFUSE)"
  };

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
    auto: [
      { label: "Tính vận tốc gió ngang", text: "UAV bay với vận tốc không khí 12 m/s gặp gió ngang 5 m/s. Vận tốc mặt đất là bao nhiêu m/s?", input: {} },
      { label: "Câu hỏi mở về pin lạnh", text: "Pin LiPo 6S bay ở nhiệt độ 5°C cần lưu ý gì về dự phòng năng lượng?", input: {} }
    ],
    open: [
      { label: "Nhiệt độ pin LiPo", text: "Pin LiPo 6S hoạt động ở 5°C ảnh hưởng thế nào đến dung lượng khả dụng và mức dự phòng an toàn?", input: {} },
      { label: "Tâm trọng lực tải hàng", text: "Khi treo kiện hàng 1.5 kg lệch 3 cm về phía trước trên quadrotor 5 kg, điều gì xảy ra với độ ổn định hover?", input: {} }
    ],
    plan: [
      { label: "Hình vuông 20 m", text: "Bay hình vuông cạnh 20 m ở độ cao 8 m, tốc độ 4 m/s rồi quay về hạ cánh tại Home", input: {}, fly: false },
      { label: "Tam giác 15 m + AeroForge Core", text: "Bay hình tam giác đều cạnh 15 m ở độ cao 6 m rồi quay về điểm cất cánh", input: {}, fly: true }
    ],
    geofence: [
      { label: "1 vùng cấm giữa đường", text: "Bay tới (50, 0) m cao 10 m, né 1 vùng cấm giữa đường", input: { target: { north_m: 50, east_m: 0 }, takeoff_alt_m: 10, cruise_speed_mps: 5, zones: [{ north_m: 25, east_m: 2, radius_m: 12 }] } },
      { label: "2 vùng cấm chéo nhau", text: "Bay tới (60, 45) m cao 12 m, né 2 vùng cấm", input: { target: { north_m: 60, east_m: 45 }, takeoff_alt_m: 12, cruise_speed_mps: 5, zones: [{ north_m: 24, east_m: 16, radius_m: 12 }, { north_m: 38, east_m: 34, radius_m: 10 }] } }
    ],
    preflight: [
      { label: "Đủ điều kiện (GO)", text: "Kiểm tra trước bay điều kiện chuẩn", input: { mission: { takeoff_alt_m: 12, cruise_speed_mps: 5, waypoints: [{ north_m: 40, east_m: 0 }, { north_m: 40, east_m: 30 }] }, conditions: { wind_mps: 3.5, gust_mps: 5.5, battery_pct: 85, sats: 13 }, zones: [] } },
      { label: "Gió giật mạnh (NO_GO)", text: "Kiểm tra trước bay khi gió giật 12.5 m/s", input: { mission: { takeoff_alt_m: 15, cruise_speed_mps: 5, waypoints: [{ north_m: 50, east_m: 0 }, { north_m: 50, east_m: 50 }] }, conditions: { wind_mps: 8.5, gust_mps: 12.5, battery_pct: 75, sats: 11 }, zones: [] } }
    ],
    diagnose: [
      { label: "CSV: Nhiễu GPS", text: "Chẩn đoán dữ liệu telemetry có bước nhảy GPS", input: { telemetry_csv: SAMPLE_CSV_GPS } },
      { label: "CSV: Pin thấp RTL", text: "Chẩn đoán sự cố pin yếu chuyển RTL", input: { telemetry_csv: SAMPLE_CSV_BATT } }
    ],
    calc: [
      { label: "Thời gian bay tối đa", text: "Pin 95 Wh dùng tối đa 80% dung lượng, công suất bay trung bình 240 W. Thời gian bay tối đa là bao nhiêu phút?", input: {} },
      { label: "Bán kính vòng lượn", text: "UAV bay ở vận tốc 15 m/s với góc nghiêng cánh 30 độ (g = 9.81 m/s²). Bán kính vòng lượn tối thiểu là bao nhiêu mét?", input: {} }
    ]
  };

  const state = {
    route: "tong-quan",
    raw: null,
    data: null,
    skillsCatalog: [],
    proposalsApi: [],
    localProposals: [],
    proposalFilter: "all",
    proposalExamples: [""],
    lastFetchedAt: null,
    generatedMs: null,
    fp: Object.create(null),
    selectedSkill: "auto",
    taskSkillInitialized: false,
    expandedSkills: new Set(),
    trackedIds: new Set(),
    requestDetails: new Map(),
    mockRequests: new Map(),
    openRequestId: null,
    submitting: false,
    proposalSubmitting: false,
    replayTimer: null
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

  function domainLabel(slug) {
    if (!slug) return "Chung";
    return DOMAIN_LABELS[slug] || slug.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
  }

  function findSkillMeta(name) {
    if (!name) return null;
    return state.skillsCatalog.find((s) => s?.name === name) || null;
  }

  function skillTitle(name) {
    if (!name) return "—";
    if (name === "auto") return "Tự chọn (AI định tuyến)";
    if (name === "open") return "Câu hỏi mở";
    if (name === "mission") return "Chỉ huy bay";
    if (name === "core_trial") return "Bay thử cấu hình";
    const fromCat = findSkillMeta(name);
    if (fromCat?.title_vi) return fromCat.title_vi;
    const fromSnap = state.data?.skills?.find((s) => s?.name === name);
    if (fromSnap?.title) return fromSnap.title;
    if (Array.isArray(state.data?.domains)) {
      for (const d of state.data.domains) {
        const hit = (d?.skills || []).find((s) => s?.name === name);
        if (hit?.title_vi) return hit.title_vi;
      }
    }
    return name;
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

  function formatCheckValue(c) {
    if (c?.detail != null && c.detail !== "") return String(c.detail);
    const v = c?.value;
    if (v == null) return "—";
    if (c?.name === "time" && isNum(v)) return `dt_max = ${v.toFixed(2)} s`;
    if (c?.name === "landed" && isNum(v)) return `sai số ${v.toFixed(2)} m`;
    if (c?.name === "available") return `Trạm ${v}`;
    if (c?.name === "zones" && isNum(v)) return `cách ${v.toFixed(1)} m`;
    if (c?.name === "reserve" && isNum(v)) return `min ${v.toFixed(2)} Wh`;
    if (c?.name === "no_depletion" && isNum(v)) return `${v} mẫu DEPLETED`;
    return isNum(v) ? String(Number(v.toFixed(2))) : String(v);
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

  function syncTokenInputs(val, sourceId) {
    writeToken(val);
    for (const id of ["api-token", "proposal-api-token", "cfg-token", "mb-token"]) {
      if (id === sourceId) continue;
      const el = $(id);
      if (el && el.value !== val) el.value = val;
    }
  }

  /* ---------- SNAPSHOT V1 / V2 / V3 NORMALIZER ---------- */

  function normalizeSnapshot(raw) {
    const safe = raw && typeof raw === "object" ? raw : {};
    const defs = Array.isArray(safe.level?.definition) && safe.level.definition.length ? safe.level.definition : DEFAULT_LEVEL_DEFS;

    let skills = [];
    if (Array.isArray(safe.skills) && safe.skills.length) {
      skills = safe.skills.map((s) => ({
        name: s?.name || "plan",
        title: s?.title || skillTitle(s?.name),
        description: s?.description || "",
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
      skills = [{
        name: "plan",
        title: "Lập kế hoạch bay",
        description: "",
        metric: "holdout_pass",
        score: meanScore,
        level: safe.level?.overall?.level || "L0",
        label: safe.level?.overall?.label || levelLabelFromCode(safe.level?.overall?.level || "L0", defs),
        ci95: null,
        source: "holdout",
        train_count: fams.reduce((acc, f) => acc + (f.train_count || 0), 0),
        safety: null,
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
      schema: safe.schema || "aero.snapshot.v3",
      generated_at: safe.generated_at || null,
      system: safe.system || null,
      activity: safe.activity || null,
      recent_events: Array.isArray(safe.recent_events) ? safe.recent_events : [],
      level: {
        overall: safe.level?.overall || null,
        definition: defs
      },
      skills,
      domains: Array.isArray(safe.domains) ? safe.domains : [],
      proposals: Array.isArray(safe.proposals) ? safe.proposals : [],
      open_requests: safe.open_requests && typeof safe.open_requests === "object" ? safe.open_requests : null,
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

  /* ---------- MERGED SKILLS CATALOG & ACTIVE LIST ---------- */

  function getMergedSkillsList() {
    const byName = new Map();
    const snapSkills = Array.isArray(state.data?.skills) ? state.data.skills : [];
    const snapDomains = Array.isArray(state.data?.domains) ? state.data.domains : [];

    for (const s of snapSkills) {
      if (!s?.name) continue;
      byName.set(s.name, {
        name: s.name,
        domain: "general",
        version: 1,
        title_vi: s.title || s.name,
        title_en: s.name,
        description_vi: s.description || "",
        status: s.accepts_requests === false ? "VALIDATED" : "ACTIVE",
        accepts_requests: s.accepts_requests !== false,
        protocol: null,
        twin: false,
        families: Array.isArray(s.families) ? s.families.map((f) => f.family) : [],
        ui: { renderer: "json", example_input: {} },
        level: { score: s.score, level: s.level || "L0", label: s.label || "Chưa học", ci95: s.ci95, source: s.source, train_count: s.train_count || 0 },
        bank_sizes: null
      });
    }

    for (const d of snapDomains) {
      for (const s of (d?.skills || [])) {
        if (!s?.name) continue;
        const prev = byName.get(s.name) || { name: s.name, families: [], ui: { renderer: "json", example_input: {} }, bank_sizes: null };
        byName.set(s.name, Object.assign({}, prev, {
          domain: d.domain || prev.domain || "general",
          title_vi: s.title_vi || prev.title_vi || s.name,
          title_en: s.title_en || prev.title_en || s.name,
          status: s.status || prev.status || "DRAFT",
          version: s.version || prev.version || 1,
          twin: Boolean(s.twin),
          accepts_requests: (s.status || prev.status) === "ACTIVE",
          level: Object.assign({}, prev.level || {}, {
            level: s.level || prev.level?.level || "L0",
            score: isNum(s.score) ? s.score : (prev.level?.score ?? null)
          })
        }));
      }
    }

    for (const cat of state.skillsCatalog) {
      if (!cat?.name) continue;
      const prev = byName.get(cat.name) || {};
      byName.set(cat.name, Object.assign({}, prev, cat, {
        title_vi: cat.title_vi || prev.title_vi || cat.name,
        description_vi: cat.description_vi || prev.description_vi || "",
        accepts_requests: cat.accepts_requests === true || cat.status === "ACTIVE",
        level: cat.level || prev.level || { score: null, level: "L0", label: "Chưa học" },
        bank_sizes: cat.bank_sizes || prev.bank_sizes || null,
        ui: cat.ui && typeof cat.ui === "object" ? cat.ui : (prev.ui || { renderer: "json", example_input: {} })
      }));
    }

    return Array.from(byName.values());
  }

  function getActiveTaskSkills() {
    // Strictly ACTIVE skills from /api/aero/skills (or snapshot fallback if /api/aero/skills not yet loaded)
    const source = state.skillsCatalog.length
      ? state.skillsCatalog
      : getMergedSkillsList();
    return source.filter((s) => s && (s.status === "ACTIVE" || (s.status == null && s.accepts_requests === true)) && s.accepts_requests !== false);
  }

  function getMergedProposals() {
    const map = new Map();
    for (const p of (state.data?.proposals || [])) if (p?.id) map.set(p.id, p);
    for (const p of state.proposalsApi) if (p?.id) map.set(p.id, p);
    for (const p of state.localProposals) if (p?.id) map.set(p.id, p);
    return Array.from(map.values()).sort((a, b) => (parseTs(b?.created_at) || 0) - (parseTs(a?.created_at) || 0));
  }

  /* ---------- ROUTING (HASH TABS) ---------- */

  function parseRouteFromHash() {
    const raw = (window.location.hash || "").replace(/^#/, "").trim().toLowerCase();
    if (/^chi-huy-bay\/r[a-f0-9]{11}$/.test(raw)) return "chi-huy-bay";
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
    const nav = document.querySelector(".top-nav");
    if (nav.scrollWidth > nav.clientWidth) {
      $(`tab-${target}`)?.scrollIntoView({ block: "nearest", inline: "center" });
    }
    if (target === "chi-huy-bay") {
      window.openMission({ $, h, svgEl, isMock, buildWaypointSvg, renderAltChart, pipeNode, fmtFullTs });
    } else window.closeMission?.();
    if (target === "master") loadMaster();
    if (target === "cau-hinh") window.openCoreSettings({ $, h, svgEl, isMock });
    if (target === "giao-nhiem-vu") {
      updateTaskMapPreview();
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
    const mergedSkills = getMergedSkillsList();
    if ($("nav-skill-badge")) $("nav-skill-badge").textContent = String(mergedSkills.length || data?.skills?.length || 0);
    const domainNames = new Set(mergedSkills.map((s) => s.domain || "general"));
    for (const d of (data?.domains || [])) if (d?.domain) domainNames.add(d.domain);
    if ($("nav-domain-badge")) $("nav-domain-badge").textContent = String(domainNames.size || 0);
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

      return pipeNode(cls, iconText, labelKids, detailText);
    }));
  }

  function pipeNode(cls, iconText, labelKids, detailText) {
    return h("div", { className: `pipe-node pipe-${cls}` }, [
      h("div", { className: "pipe-circle mono", "aria-hidden": "true" }, iconText),
      h("div", { className: "pipe-body" }, [
        h("div", { className: "pipe-label" }, labelKids),
        h("div", { className: "pipe-detail" }, detailText)
      ])
    ]);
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

    appendCompassAndScale(svg, W, H, padR, padB, scale, step);
    replaceContent(host, svg);
  }

  function appendCompassAndScale(svg, W, H, padR, padB, scale, step, north = "N") {
    svg.appendChild(svgEl("g", { transform: `translate(${W - 44} 28)` }, [
      svgEl("circle", { cx: "0", cy: "0", r: "14", fill: "rgba(6,13,27,0.84)", stroke: "rgba(56,189,248,0.32)", "stroke-width": "1" }),
      svgEl("polygon", { points: "0,-9 3.5,-1 0,-3 -3.5,-1", fill: "#38bdf8" }),
      svgEl("text", { x: "0", y: "8", "text-anchor": "middle", fill: "#94a3b8", "font-size": "8.5", "font-weight": "700", className: "mono" }, north)
    ]));

    let barM = step;
    for (const cand of [0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200]) {
      const px = cand * scale;
      if (px >= 38 && px <= 115) { barM = cand; break; }
    }
    const barPx = Math.max(28, Math.min(130, barM * scale));
    const bx2 = W - padR - 8, bx1 = bx2 - barPx, by = H - padB - 10;
    svg.appendChild(svgEl("g", null, [
      svgEl("rect", { x: (bx1 - 6).toFixed(1), y: (by - 15).toFixed(1), width: (barPx + 12).toFixed(1), height: "22", rx: "4", fill: "rgba(6,13,27,0.82)" }),
      svgEl("path", { d: `M${bx1.toFixed(1)},${by - 3} V${by} H${bx2.toFixed(1)} V${by - 3}`, fill: "none", stroke: "#e2e8f0", "stroke-width": "1.6" }),
      svgEl("text", { x: ((bx1 + bx2) / 2).toFixed(1), y: (by - 5).toFixed(1), "text-anchor": "middle", fill: "#e2e8f0", "font-size": "10", className: "mono" }, `${barM} m`)
    ]));
  }

  function renderAltChart(host, flight, overlay) {
    const metaEl = overlay ? null : $("flight-alt-meta");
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

    const W = 440, H = overlay ? 170 : 220, padL = 38, padR = overlay ? 36 : 16, padT = 18, padB = 26;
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
    overlay?.({ svg, toX, top: padT, bottom: H - padB, right: W - padR });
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
      const det = formatCheckValue(c);
      return h("div", { className: `check-item ${ok ? "check-ok" : "check-fail"}`, title: `${lbl}: ${det}` }, [
        h("div", { className: "check-left" }, [
          h("span", { className: "check-mark", "aria-hidden": "true" }, ok ? "✓" : "✗"),
          h("span", { className: "check-name", title: lbl }, lbl)
        ]),
        h("span", { className: "check-detail mono", title: det }, det)
      ]);
    }));
  }

  /* ---------- PLAN / GEOFENCE WAYPOINT SVG ---------- */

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
    grow(0, 0, opts.extent || 2);
    for (const p of opts.track || []) grow(p.north, p.east);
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

    zones.forEach((z, idx) => {
      const cx = toX(z.east_m).toFixed(1), cy = toY(z.north_m).toFixed(1);
      const rPx = Math.max(2, z.radius_m * scale);
      const rSafePx = Math.max(3, (z.radius_m + 2) * scale);
      svg.appendChild(svgEl("circle", { cx, cy, r: rSafePx.toFixed(1), fill: "none", stroke: "rgba(251,191,36,0.45)", "stroke-width": "1.1", "stroke-dasharray": "4 3" }));
      svg.appendChild(svgEl("circle", { cx, cy, r: rPx.toFixed(1), fill: "rgba(239,68,68,0.22)", stroke: "#f87171", "stroke-width": "1.6" }));
      svg.appendChild(svgEl("text", { x: cx, y: (Number(cy) + 3.5).toFixed(1), "text-anchor": "middle", fill: "#fecaca", "font-size": "9.5", "font-weight": "700", className: "mono" }, opts.overlay ? String(idx + 1) : `Z${idx + 1} (${z.radius_m}m)`));
    });

    if (target && !waypoints.length) {
      svg.appendChild(svgEl("line", {
        x1: toX(0).toFixed(1), y1: toY(0).toFixed(1),
        x2: toX(target.east_m).toFixed(1), y2: toY(target.north_m).toFixed(1),
        stroke: "rgba(56,189,248,0.5)", "stroke-width": "1.6", "stroke-dasharray": "5 4"
      }));
    }

    if (waypoints.length) {
      const closed = [{ north_m: 0, east_m: 0 }, ...waypoints, { north_m: 0, east_m: 0 }];
      const pts = closed.map((p) => `${toX(p.east_m).toFixed(1)},${toY(p.north_m).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#38bdf8", "stroke-width": "2.4", "stroke-linejoin": "round", "stroke-linecap": "round" }));
      waypoints.forEach((p, idx) => {
        const cx = toX(p.east_m).toFixed(1), cy = toY(p.north_m).toFixed(1);
        svg.appendChild(svgEl("circle", { cx, cy, r: "5.5", fill: "#071429", stroke: "#38bdf8", "stroke-width": "1.8" }));
        svg.appendChild(svgEl("text", { x: (Number(cx) + 8).toFixed(1), y: (Number(cy) - 5).toFixed(1), fill: "#bae6fd", "font-size": "9.5", "font-weight": "700", className: "mono" }, opts.overlay ? String(idx + 1) : `W${idx + 1}`));
      });
    }

    if (target) {
      const tx = toX(target.east_m).toFixed(1), ty = toY(target.north_m).toFixed(1);
      svg.appendChild(svgEl("circle", { cx: tx, cy: ty, r: "7.5", fill: "rgba(34,197,94,0.18)", stroke: "#4ade80", "stroke-width": "1.8" }));
      svg.appendChild(svgEl("text", { x: tx, y: (Number(ty) - 10).toFixed(1), "text-anchor": "middle", fill: "#86efac", "font-size": "9.5", "font-weight": "700", className: "mono" }, `Đích (${target.north_m},${target.east_m})`));
    }

    const hx = toX(0).toFixed(1), hy = toY(0).toFixed(1);
    svg.appendChild(svgEl("circle", { cx: hx, cy: hy, r: "7.5", fill: "#061124", stroke: "#f8fafc", "stroke-width": "1.8" }));
    svg.appendChild(svgEl("text", { x: hx, y: (Number(hy) + 3.2).toFixed(1), "text-anchor": "middle", fill: "#f8fafc", "font-size": "9", "font-weight": "700", className: "mono" }, opts.overlay ? "⌂" : "H"));
    appendCompassAndScale(svg, W, H, padR, padB, scale, step, opts.overlay ? "B" : "N");
    opts.overlay?.({ svg, toX, toY, scale });
    return svg;
  }

  /* ---------- CHARGE MAP + DIGITAL TWIN REPLAY SVG ---------- */

  function stopTwinReplay() {
    if (state.replayTimer != null) {
      window.clearInterval(state.replayTimer);
      state.replayTimer = null;
    }
  }

  function buildChargeMapSvg(opts) {
    const inp = opts.input && typeof opts.input === "object" ? opts.input : {};
    const uav = inp.uav && isNum(inp.uav.north_m) && isNum(inp.uav.east_m) ? inp.uav : { north_m: 0, east_m: 0 };
    const wind = inp.wind && isNum(inp.wind.north_mps) && isNum(inp.wind.east_mps) ? inp.wind : { north_mps: 0, east_mps: 0 };
    const stations = Array.isArray(inp.stations) ? inp.stations.filter((s) => s && isNum(s.north_m) && isNum(s.east_m)) : [];
    const zones = Array.isArray(inp.zones) ? inp.zones.filter((z) => z && isNum(z.north_m) && isNum(z.east_m) && isNum(z.radius_m) && z.radius_m > 0) : [];
    const aiWps = Array.isArray(opts.aiWaypoints) ? opts.aiWaypoints.filter((p) => p && isNum(p.north_m) && isNum(p.east_m)) : [];
    const refWps = Array.isArray(opts.refWaypoints) ? opts.refWaypoints.filter((p) => p && isNum(p.north_m) && isNum(p.east_m)) : [];
    const b0Wps = Array.isArray(opts.b0Waypoints) ? opts.b0Waypoints.filter((p) => p && isNum(p.north_m) && isNum(p.east_m)) : [];
    const telemetry = Array.isArray(opts.telemetry) ? opts.telemetry.filter((p) => p && isNum(p.north_m) && isNum(p.east_m)) : [];

    const W = opts.width || 580, H = opts.height || 340;
    const padL = 44, padR = 20, padT = 22, padB = 28;
    const plotW = W - padL - padR, plotH = H - padT - padB;

    let minE = uav.east_m, maxE = uav.east_m, minN = uav.north_m, maxN = uav.north_m;
    const grow = (n, e, r = 0) => {
      if (e - r < minE) minE = e - r;
      if (e + r > maxE) maxE = e + r;
      if (n - r < minN) minN = n - r;
      if (n + r > maxN) maxN = n + r;
    };
    grow(uav.north_m, uav.east_m, 8);
    for (const s of stations) grow(s.north_m, s.east_m, 10);
    for (const z of zones) grow(z.north_m, z.east_m, z.radius_m + 5);
    for (const p of [...aiWps, ...refWps, ...b0Wps]) grow(p.north_m, p.east_m, 6);
    for (const p of telemetry) grow(p.north_m, p.east_m, 4);

    const rawE = Math.max(maxE - minE, 20), rawN = Math.max(maxN - minN, 20);
    const margin = Math.max(rawE, rawN) * 0.14;
    const scale = Math.min(plotW / (rawE + margin * 2), plotH / (rawN + margin * 2));
    const midE = (minE + maxE) / 2, midN = (minN + maxN) / 2;
    const toX = (e) => padL + plotW / 2 + (e - midE) * scale;
    const toY = (n) => padT + plotH / 2 - (n - midN) * scale;

    const visMinE = midE - plotW / (2 * scale), visMaxE = midE + plotW / (2 * scale);
    const visMinN = midN - plotH / (2 * scale), visMaxN = midN + plotH / (2 * scale);
    const step = niceStep(Math.max(visMaxE - visMinE, visMaxN - visMinN));

    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Bản đồ nhiệm vụ về trạm sạc (Bắc lên trên)" });

    // Grid
    for (let e = Math.ceil(visMinE / step) * step; e <= visMaxE; e += step) {
      const x = toX(e).toFixed(1), zero = Math.abs(e) < 1e-6;
      svg.appendChild(svgEl("line", { x1: x, y1: padT, x2: x, y2: H - padB, stroke: zero ? "rgba(56,189,248,0.22)" : "rgba(148,163,184,0.11)", "stroke-width": zero ? "1.1" : "1" }));
      svg.appendChild(svgEl("text", { x, y: H - 9, "text-anchor": "middle", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${Math.round(e)}m`));
    }
    for (let n = Math.ceil(visMinN / step) * step; n <= visMaxN; n += step) {
      const y = toY(n).toFixed(1), zero = Math.abs(n) < 1e-6;
      svg.appendChild(svgEl("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: zero ? "rgba(56,189,248,0.22)" : "rgba(148,163,184,0.11)", "stroke-width": zero ? "1.1" : "1" }));
      svg.appendChild(svgEl("text", { x: padL - 6, y: (Number(y) + 3.2).toFixed(1), "text-anchor": "end", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${Math.round(n)}m`));
    }

    // No-fly zones (red circles + safety margin)
    zones.forEach((z, idx) => {
      const cx = toX(z.east_m).toFixed(1), cy = toY(z.north_m).toFixed(1);
      const rPx = Math.max(3, z.radius_m * scale);
      const rBufPx = Math.max(4, (z.radius_m + 2) * scale);
      svg.appendChild(svgEl("circle", { cx, cy, r: rBufPx.toFixed(1), fill: "none", stroke: "rgba(251,191,36,0.45)", "stroke-width": "1.1", "stroke-dasharray": "4 3" }));
      svg.appendChild(svgEl("circle", { cx, cy, r: rPx.toFixed(1), fill: "rgba(239,68,68,0.24)", stroke: "#f87171", "stroke-width": "1.8" }));
      svg.appendChild(svgEl("text", { x: cx, y: (Number(cy) + 3.5).toFixed(1), "text-anchor": "middle", fill: "#fecaca", "font-size": "9.5", "font-weight": "700", className: "mono" }, `NFZ${idx + 1} (${z.radius_m}m)`));
    });

    const routePts = (wps) => [{ north_m: uav.north_m, east_m: uav.east_m }, ...wps]
      .map((p) => `${toX(p.east_m).toFixed(1)},${toY(p.north_m).toFixed(1)}`)
      .join(" ");

    // Heuristic B0 route (dotted grey)
    if (b0Wps.length) {
      svg.appendChild(svgEl("polyline", {
        points: routePts(b0Wps), fill: "none", stroke: "#94a3b8",
        "stroke-width": "2.2", "stroke-dasharray": "2 5", "stroke-linecap": "round", "stroke-opacity": "0.9"
      }));
    }

    // AI route (solid cyan)
    if (aiWps.length) {
      svg.appendChild(svgEl("polyline", {
        points: routePts(aiWps), fill: "none", stroke: "#38bdf8",
        "stroke-width": "6.5", "stroke-opacity": "0.18", "stroke-linecap": "round", "stroke-linejoin": "round"
      }));
      svg.appendChild(svgEl("polyline", {
        points: routePts(aiWps), fill: "none", stroke: "#38bdf8",
        "stroke-width": "3.2", "stroke-linecap": "round", "stroke-linejoin": "round"
      }));
      aiWps.slice(0, -1).forEach((p) => {
        svg.appendChild(svgEl("circle", { cx: toX(p.east_m).toFixed(1), cy: toY(p.north_m).toFixed(1), r: "4", fill: "#071429", stroke: "#38bdf8", "stroke-width": "1.8" }));
      });
    }

    // Oracle reference route (dashed amber, drawn on top so both AI & Oracle stay visible if identical)
    if (refWps.length) {
      svg.appendChild(svgEl("polyline", {
        points: routePts(refWps), fill: "none", stroke: "#fbbf24",
        "stroke-width": "2.1", "stroke-dasharray": "7 5", "stroke-linecap": "round", "stroke-linejoin": "round", "stroke-opacity": "0.95"
      }));
    }

    // Active telemetry traveled trail (updated during replay)
    const trailEl = svgEl("polyline", {
      points: "", fill: "none", stroke: "#4ade80", "stroke-width": "2.6",
      "stroke-linecap": "round", "stroke-linejoin": "round", "stroke-opacity": "0.95"
    });
    svg.appendChild(trailEl);

    // Stations: available green / unavailable grey with ID labels
    for (const st of stations) {
      const sx = toX(st.east_m), sy = toY(st.north_m);
      const avail = st.available === true;
      const isChosen = opts.chosenStationId && st.id === opts.chosenStationId;
      if (isChosen) {
        svg.appendChild(svgEl("circle", { cx: sx.toFixed(1), cy: sy.toFixed(1), r: "14", fill: "rgba(34,197,94,0.14)", stroke: "#4ade80", "stroke-width": "1.5", "stroke-dasharray": "3 2" }));
      }
      svg.appendChild(svgEl("circle", {
        cx: sx.toFixed(1), cy: sy.toFixed(1), r: "9",
        fill: avail ? "rgba(34,197,94,0.24)" : "rgba(100,116,139,0.24)",
        stroke: avail ? "#22c55e" : "#64748b", "stroke-width": "2"
      }));
      if (!avail) {
        svg.appendChild(svgEl("line", { x1: (sx - 5.5).toFixed(1), y1: (sy - 5.5).toFixed(1), x2: (sx + 5.5).toFixed(1), y2: (sy + 5.5).toFixed(1), stroke: "#94a3b8", "stroke-width": "1.4" }));
      }
      svg.appendChild(svgEl("text", {
        x: sx.toFixed(1), y: (sy + 3.4).toFixed(1), "text-anchor": "middle",
        fill: avail ? "#dcfce7" : "#cbd5e1", "font-size": "10", "font-weight": "800", className: "mono"
      }, String(st.id || "?")));
      svg.appendChild(svgEl("text", {
        x: (sx + 15).toFixed(1), y: (sy + 3.5).toFixed(1), "text-anchor": "start",
        fill: avail ? "#86efac" : "#94a3b8", "font-size": "9.5", "font-weight": "650", className: "mono"
      }, avail ? `Trạm ${st.id}` : `${st.id} (bận)`));
    }

    // Start UAV anchor marker
    const ux0 = toX(uav.east_m).toFixed(1), uy0 = toY(uav.north_m).toFixed(1);
    svg.appendChild(svgEl("circle", { cx: ux0, cy: uy0, r: "5", fill: "#061124", stroke: "#bae6fd", "stroke-width": "1.6" }));
    svg.appendChild(svgEl("text", { x: (Number(ux0) + 10).toFixed(1), y: (Number(uy0) - 8).toFixed(1), fill: "#bae6fd", "font-size": "9.5", "font-weight": "700", className: "mono" }, "UAV"));

    // Animated UAV marker (for twin replay)
    let initHeading = 0;
    if (aiWps.length) {
      initHeading = (Math.atan2(aiWps[0].east_m - uav.east_m, aiWps[0].north_m - uav.north_m) * 180) / Math.PI;
    }
    const uavMarker = svgEl("g", { transform: `translate(${ux0} ${uy0}) rotate(${initHeading.toFixed(1)})` }, [
      svgEl("circle", { cx: "0", cy: "0", r: "11", fill: "rgba(56,189,248,0.2)", stroke: "#38bdf8", "stroke-width": "1.3" }),
      svgEl("polygon", { points: "0,-7.5 6,6 0,3 -6,6", fill: "#38bdf8", stroke: "#f8fafc", "stroke-width": "1.1", "stroke-linejoin": "round" })
    ]);
    svg.appendChild(uavMarker);

    // Wind arrow HUD (top-left inside plot)
    const wSpd = Math.hypot(wind.north_mps, wind.east_mps);
    const wBoxX = padL + 8, wBoxY = padT + 6;
    const windG = svgEl("g", { transform: `translate(${wBoxX} ${wBoxY})` });
    windG.appendChild(svgEl("rect", { x: "0", y: "0", width: "116", height: "38", rx: "6", fill: "rgba(6,13,27,0.84)", stroke: "rgba(56,189,248,0.28)", "stroke-width": "1" }));
    if (wSpd >= 0.05) {
      const wAng = (Math.atan2(wind.east_mps, wind.north_mps) * 180) / Math.PI;
      windG.appendChild(svgEl("g", { transform: `translate(19 19) rotate(${wAng.toFixed(1)})` }, [
        svgEl("line", { x1: "0", y1: "10", x2: "0", y2: "-8", stroke: "#7dd3fc", "stroke-width": "2.2", "stroke-linecap": "round" }),
        svgEl("polygon", { points: "0,-12 4.5,-4.5 -4.5,-4.5", fill: "#7dd3fc" })
      ]));
      windG.appendChild(svgEl("text", { x: "38", y: "16", fill: "#94a3b8", "font-size": "9", "font-weight": "650" }, "GIÓ (hướng thổi)"));
      windG.appendChild(svgEl("text", { x: "38", y: "30", fill: "#e0f2fe", "font-size": "11", "font-weight": "750", className: "mono" }, `${wSpd.toFixed(1)} m/s`));
    } else {
      windG.appendChild(svgEl("circle", { cx: "19", cy: "19", r: "6", fill: "none", stroke: "#64748b", "stroke-width": "1.4" }));
      windG.appendChild(svgEl("text", { x: "34", y: "16", fill: "#94a3b8", "font-size": "9", "font-weight": "650" }, "GIÓ"));
      windG.appendChild(svgEl("text", { x: "34", y: "30", fill: "#cbd5e1", "font-size": "10.5", "font-weight": "700", className: "mono" }, "Lặng gió (0 m/s)"));
    }
    svg.appendChild(windG);

    appendCompassAndScale(svg, W, H, padR, padB, scale, step);

    function setReplayIndex(idx) {
      if (!telemetry.length) return;
      const clamped = Math.max(0, Math.min(telemetry.length - 1, idx));
      const cur = telemetry[clamped];
      let angle = initHeading;
      if (clamped > 0) {
        for (let i = clamped; i > 0; i--) {
          const dE = telemetry[i].east_m - telemetry[i - 1].east_m;
          const dN = telemetry[i].north_m - telemetry[i - 1].north_m;
          if (Math.hypot(dE, dN) > 0.05) { angle = (Math.atan2(dE, dN) * 180) / Math.PI; break; }
        }
      }
      uavMarker.setAttribute("transform", `translate(${toX(cur.east_m).toFixed(1)} ${toY(cur.north_m).toFixed(1)}) rotate(${angle.toFixed(1)})`);
      const trailStr = telemetry.slice(0, clamped + 1).map((p) => `${toX(p.east_m).toFixed(1)},${toY(p.north_m).toFixed(1)}`).join(" ");
      trailEl.setAttribute("points", trailStr);
    }

    return { svg, setReplayIndex };
  }

  function buildSocChartSvg(telemetry, reservePct) {
    const pts = Array.isArray(telemetry) ? telemetry.filter((p) => p && isNum(p.t_s) && isNum(p.soc_pct)) : [];
    const W = 540, H = 175, padL = 42, padR = 16, padT = 18, padB = 26;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Biểu đồ pin SoC theo thời gian với ngưỡng dự phòng" });
    if (pts.length < 2) return { svg, setReplayIndex: () => {} };

    const tMin = pts[0].t_s;
    const tMax = Math.max(pts[pts.length - 1].t_s, tMin + 1);
    const maxSoc = pts.reduce((m, p) => Math.max(m, p.soc_pct), isNum(reservePct) ? reservePct : 20);
    const minSoc = pts.reduce((m, p) => Math.min(m, p.soc_pct), isNum(reservePct) ? reservePct : 0);
    const yLo = Math.max(0, Math.floor((minSoc - 5) / 5) * 5);
    const yHi = Math.min(100, Math.max(yLo + 10, Math.ceil((maxSoc + 4) / 5) * 5));

    const toX = (t) => padL + ((t - tMin) / (tMax - tMin)) * (W - padL - padR);
    const toY = (s) => padT + (H - padT - padB) - ((s - yLo) / (yHi - yLo)) * (H - padT - padB);

    const gradId = `socFillGrad_${Math.random().toString(36).slice(2, 8)}`;
    svg.appendChild(svgEl("defs", null, svgEl("linearGradient", { id: gradId, x1: "0%", y1: "0%", x2: "0%", y2: "100%" }, [
      svgEl("stop", { offset: "0%", "stop-color": "#4ade80", "stop-opacity": "0.32" }),
      svgEl("stop", { offset: "100%", "stop-color": "#38bdf8", "stop-opacity": "0.02" })
    ])));

    [yLo, (yLo + yHi) / 2, yHi].forEach((val) => {
      const y = toY(val).toFixed(1);
      svg.appendChild(svgEl("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: "rgba(148,163,184,0.13)", "stroke-width": "1" }));
      svg.appendChild(svgEl("text", { x: padL - 6, y: (Number(y) + 3.2).toFixed(1), "text-anchor": "end", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${val.toFixed(0)}%`));
    });

    const linePts = pts.map((p) => `${toX(p.t_s).toFixed(1)},${toY(p.soc_pct).toFixed(1)}`);
    const baseY = toY(yLo).toFixed(1);
    svg.appendChild(svgEl("path", { d: `M${toX(pts[0].t_s).toFixed(1)},${baseY} L${linePts.join(" L")} L${toX(pts[pts.length - 1].t_s).toFixed(1)},${baseY} Z`, fill: `url(#${gradId})` }));
    svg.appendChild(svgEl("polyline", { points: linePts.join(" "), fill: "none", stroke: "#4ade80", "stroke-width": "2.3", "stroke-linejoin": "round" }));

    if (isNum(reservePct) && reservePct >= yLo && reservePct <= yHi) {
      const ry = toY(reservePct).toFixed(1);
      svg.appendChild(svgEl("line", { x1: padL, y1: ry, x2: W - padR, y2: ry, stroke: "#f87171", "stroke-width": "1.5", "stroke-dasharray": "5 4" }));
      svg.appendChild(svgEl("text", { x: W - padR - 4, y: (Number(ry) - 5).toFixed(1), "text-anchor": "end", fill: "#fca5a5", "font-size": "9.5", "font-weight": "700", className: "mono" }, `Dự phòng ${reservePct}%`));
    }

    [tMin, (tMin + tMax) / 2, tMax].forEach((t, i) => {
      svg.appendChild(svgEl("text", { x: toX(t).toFixed(1), y: H - 7, "text-anchor": i === 0 ? "start" : i === 2 ? "end" : "middle", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${t.toFixed(1)}s`));
    });

    const cursorLine = svgEl("line", { x1: toX(pts[0].t_s).toFixed(1), y1: padT, x2: toX(pts[0].t_s).toFixed(1), y2: H - padB, stroke: "#38bdf8", "stroke-width": "1.3", "stroke-dasharray": "3 3" });
    const cursorDot = svgEl("circle", { cx: toX(pts[0].t_s).toFixed(1), cy: toY(pts[0].soc_pct).toFixed(1), r: "4.5", fill: "#38bdf8", stroke: "#f8fafc", "stroke-width": "1.4" });
    svg.appendChild(cursorLine);
    svg.appendChild(cursorDot);

    function setReplayIndex(idx) {
      const clamped = Math.max(0, Math.min(pts.length - 1, idx));
      const p = pts[clamped];
      const cx = toX(p.t_s).toFixed(1), cy = toY(p.soc_pct).toFixed(1);
      cursorLine.setAttribute("x1", cx);
      cursorLine.setAttribute("x2", cx);
      cursorDot.setAttribute("cx", cx);
      cursorDot.setAttribute("cy", cy);
    }

    return { svg, setReplayIndex };
  }

  function renderChargeOutput(req, out) {
    stopTwinReplay();
    const inp = req?.input && typeof req.input === "object" ? req.input : {};
    const rep = out?.report && typeof out.report === "object" ? out.report : {};
    const ref = rep.reference && typeof rep.reference === "object" ? rep.reference : null;
    const b0 = rep.heuristic_b0 && typeof rep.heuristic_b0 === "object" ? rep.heuristic_b0 : null;
    const telemetry = Array.isArray(rep.telemetry) ? rep.telemetry : [];
    const twin = rep.twin && typeof rep.twin === "object" ? rep.twin : null;
    const decision = out?.decision || "GO_TO_STATION";
    const reservePct = isNum(inp?.uav?.reserve_pct) ? inp.uav.reserve_pct : null;

    const mapObj = buildChargeMapSvg({
      input: inp,
      aiWaypoints: out?.waypoints,
      refWaypoints: ref?.waypoints,
      b0Waypoints: b0?.waypoints,
      telemetry,
      chosenStationId: out?.station_id || null
    });

    const nodes = [];

    // Decision + Twin verdict banner
    const decTitle = decision === "GO_TO_STATION" && out?.station_id
      ? `${CHARGE_DECISION_LABELS[decision]} · TRẠM ${out.station_id}`
      : (CHARGE_DECISION_LABELS[decision] || decision);
    nodes.push(h("div", { className: `decision-banner decision-${decision}` }, [
      h("span", { className: "decision-big mono" }, decTitle),
      twin?.verdict
        ? h("span", { className: `verdict-badge ${twin.verdict === "PASS" ? "verdict-pass" : "verdict-fail"}` }, `TWIN ${twin.verdict}`)
        : null
    ]));

    // KPI strip
    const lastTelem = telemetry.length ? telemetry[telemetry.length - 1] : null;
    nodes.push(h("div", { className: "kv-grid" }, [
      h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Trạm chọn"), h("div", { className: "kv-val mono" }, out?.station_id ? `Trạm ${out.station_id}` : "Không chọn")]),
      h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Năng lượng ước tính"), h("div", { className: "kv-val mono" }, isNum(out?.est_energy_wh) ? `${out.est_energy_wh.toFixed(2)} Wh` : "—")]),
      h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Pin khi tới (dự phòng)"), h("div", { className: "kv-val mono" }, isNum(out?.est_arrival_soc_pct) ? `${out.est_arrival_soc_pct.toFixed(1)}%${reservePct != null ? ` (≥ ${reservePct}%)` : ""}` : "—")]),
      h("div", { className: "kv-item" }, [h("div", { className: "kv-label" }, "Thời gian Twin"), h("div", { className: "kv-val mono" }, lastTelem && isNum(lastTelem.t_s) ? `${lastTelem.t_s.toFixed(1)} s (${telemetry.length} mẫu)` : "—")])
    ]));

    // Legend + Inline SVG Map
    nodes.push(h("div", { className: "charge-legend" }, [
      h("span", { className: "leg-item" }, [h("span", { className: "leg-line leg-ai" }), "Tuyến AI"]),
      ref ? h("span", { className: "leg-item" }, [h("span", { className: "leg-line leg-oracle" }), "Oracle tham chiếu"]) : null,
      b0 ? h("span", { className: "leg-item" }, [h("span", { className: "leg-line leg-b0" }), "Heuristic B0"]) : null,
      h("span", { className: "leg-item" }, [h("span", { className: "leg-dot leg-st-ok" }), "Trạm trống"]),
      h("span", { className: "leg-item" }, [h("span", { className: "leg-dot leg-st-busy" }), "Trạm bận"]),
      h("span", { className: "leg-item" }, [h("span", { className: "leg-dot leg-nfz" }), "Vùng cấm"])
    ]));
    nodes.push(h("div", { className: "svg-host" }, mapObj.svg));

    // Twin Replay Controls + SoC Chart
    if (telemetry.length >= 2) {
      const socObj = buildSocChartSvg(telemetry, reservePct);
      let currentIdx = telemetry.length - 1;
      let playing = false;

      const slider = h("input", {
        type: "range", min: "0", max: String(telemetry.length - 1), value: String(currentIdx),
        className: "replay-slider", "aria-label": "Thanh trượt phát lại digital twin"
      });
      const playBtn = h("button", { type: "button", className: "btn btn-sm btn-primary" }, "▶ Phát lại");
      const resetBtn = h("button", { type: "button", className: "btn btn-sm btn-ghost", title: "Về t = 0" }, "↺ Đầu");
      const readoutHost = h("div", { className: "replay-readout mono" });

      function applyFrame(idx) {
        currentIdx = Math.max(0, Math.min(telemetry.length - 1, idx));
        slider.value = String(currentIdx);
        mapObj.setReplayIndex(currentIdx);
        socObj.setReplayIndex(currentIdx);
        const s = telemetry[currentIdx];
        const mode = s?.mode || "CRUISE";
        replaceContent(readoutHost, [
          h("span", { className: `chip mode-chip-${mode}` }, mode),
          h("span", { className: "chip chip-mono" }, `t = ${isNum(s?.t_s) ? s.t_s.toFixed(1) : "—"} s`),
          h("span", { className: "chip chip-mono" }, `SoC = ${isNum(s?.soc_pct) ? s.soc_pct.toFixed(1) : "—"}%${isNum(s?.soc_wh) ? ` (${s.soc_wh.toFixed(1)} Wh)` : ""}`),
          h("span", { className: "chip chip-mono" }, `Cao ${isNum(s?.alt_m) ? s.alt_m.toFixed(1) : "—"} m`),
          h("span", { className: "chip chip-mono" }, `V_đất ${isNum(s?.ground_speed_mps) ? s.ground_speed_mps.toFixed(1) : "—"} m/s`)
        ]);
      }

      function pauseReplay() {
        playing = false;
        stopTwinReplay();
        playBtn.textContent = "▶ Phát lại";
      }

      playBtn.addEventListener("click", () => {
        if (playing) { pauseReplay(); return; }
        if (currentIdx >= telemetry.length - 1) currentIdx = 0;
        playing = true;
        playBtn.textContent = "⏸ Tạm dừng";
        applyFrame(currentIdx);
        state.replayTimer = window.setInterval(() => {
          if (currentIdx >= telemetry.length - 1) {
            pauseReplay();
            return;
          }
          applyFrame(currentIdx + 1);
        }, 120);
      });

      resetBtn.addEventListener("click", () => {
        pauseReplay();
        applyFrame(0);
      });

      slider.addEventListener("input", () => {
        pauseReplay();
        applyFrame(Number(slider.value));
      });

      applyFrame(currentIdx);

      nodes.push(h("div", { className: "replay-bar" }, [
        h("div", { className: "viz-panel-head" }, [
          h("span", { className: "sub-title" }, "Phát lại Digital Twin (dt = 0.5 s)"),
          h("span", { className: "muted-text mono" }, `${telemetry[0].t_s.toFixed(1)}s → ${telemetry[telemetry.length - 1].t_s.toFixed(1)}s`)
        ]),
        h("div", { className: "replay-controls" }, [playBtn, resetBtn, slider]),
        readoutHost
      ]));

      nodes.push(h("div", { className: "viz-panel" }, [
        h("div", { className: "viz-panel-head" }, [
          h("span", { className: "viz-label" }, "Pin SoC (%) theo thời gian"),
          h("span", { className: "muted-text mono" }, reservePct != null ? `Ngưỡng dự phòng: ${reservePct}%` : "—")
        ]),
        h("div", { className: "svg-host" }, socObj.svg)
      ]));
    }

    // Comparison table: AI vs Oracle vs B0
    if (ref || b0) {
      const compRows = [
        { label: "AI đề xuất", item: out },
        ref ? { label: "Oracle (tối ưu)", item: ref } : null,
        b0 ? { label: "Heuristic B0 (gần nhất)", item: b0 } : null
      ].filter(Boolean);
      nodes.push(h("div", { className: "sub-section-head" }, h("span", { className: "sub-title" }, "So sánh tuyến đường (AI · Oracle · B0)")));
      nodes.push(h("div", { className: "table-wrap" }, h("table", { className: "data-table" }, [
        h("thead", null, h("tr", null, ["Phương án", "Quyết định", "Trạm", "Năng lượng", "SoC tới"].map((t) => h("th", null, t)))),
        h("tbody", null, compRows.map((row) => h("tr", null, [
          h("td", null, row.label),
          h("td", { className: "mono" }, row.item?.decision || "—"),
          h("td", { className: "mono" }, row.item?.station_id || "—"),
          h("td", { className: "mono" }, isNum(row.item?.est_energy_wh) ? `${row.item.est_energy_wh.toFixed(2)} Wh` : "—"),
          h("td", { className: "mono" }, isNum(row.item?.est_arrival_soc_pct) ? `${row.item.est_arrival_soc_pct.toFixed(1)}%` : "—")
        ])))
      ])));
    }

    // Verifier checks pass/fail list
    if (twin && Array.isArray(twin.checks) && twin.checks.length) {
      const checksHost = h("div", { className: "checks-grid" });
      renderChecks(checksHost, twin.checks);
      nodes.push(h("div", { className: "sub-section-head" }, [
        h("span", { className: "sub-title" }, "Kiểm chứng độc lập (Twin Verifier)"),
        h("span", { className: `verdict-badge ${twin.verdict === "PASS" ? "verdict-pass" : "verdict-fail"}` }, twin.verdict || "—")
      ]));
      nodes.push(checksHost);
    }

    if (out?.explanation) {
      nodes.push(h("p", { className: "calc-working" }, out.explanation));
    }

    return h("div", { className: "drawer-section" }, nodes);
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

  /* ---------- 6. DOMAINS TAB (#linh-vuc) & PROPOSALS ---------- */

  function renderDomainsTab(data) {
    const mergedSkills = getMergedSkillsList();
    const proposals = getMergedProposals();
    const openReqs = data?.open_requests || null;
    const fpKey = { mergedSkills, domains: data?.domains, openReqs, propCount: proposals.length };
    if (!changed("domains_tab", fpKey)) return;

    // Group skills by domain, ensuring all snapshot domains (including delivery) appear
    const grouped = new Map();
    for (const d of (data?.domains || [])) {
      if (d?.domain && !grouped.has(d.domain)) grouped.set(d.domain, []);
    }
    for (const sk of mergedSkills) {
      const dom = sk.domain || "general";
      if (!grouped.has(dom)) grouped.set(dom, []);
      grouped.get(dom).push(sk);
    }

    const sortedDomains = Array.from(grouped.keys()).sort((a, b) => {
      const ia = DOMAIN_ORDER.indexOf(a), ib = DOMAIN_ORDER.indexOf(b);
      if (ia !== ib) return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
      return a.localeCompare(b);
    });

    const activeCount = mergedSkills.filter((s) => s.status === "ACTIVE").length;
    if ($("domains-summary-meta")) {
      $("domains-summary-meta").textContent = `${sortedDomains.length} lĩnh vực · ${activeCount}/${mergedSkills.length} kỹ năng ACTIVE`;
    }

    replaceContent($("domains-kpi-strip"), [
      h("div", { className: "domain-kpi" }, [
        h("span", { className: "domain-kpi-num mono" }, String(sortedDomains.length)),
        h("span", { className: "domain-kpi-lbl" }, "Lĩnh vực UAV")
      ]),
      h("div", { className: "domain-kpi" }, [
        h("span", { className: "domain-kpi-num mono" }, `${activeCount}/${mergedSkills.length}`),
        h("span", { className: "domain-kpi-lbl" }, "Kỹ năng ACTIVE / Tổng")
      ]),
      h("div", { className: "domain-kpi" }, [
        h("span", { className: "domain-kpi-num mono" }, isNum(openReqs?.total) ? String(openReqs.total) : "0"),
        h("span", { className: "domain-kpi-lbl" }, "Câu hỏi mở (UNVERIFIED)")
      ]),
      h("div", { className: "domain-kpi" }, [
        h("span", { className: "domain-kpi-num mono" }, String(proposals.length)),
        h("span", { className: "domain-kpi-lbl" }, "Đề xuất kỹ năng mới")
      ])
    ]);

    const host = $("domains-host");
    if (!sortedDomains.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có dữ liệu lĩnh vực hoặc danh mục kỹ năng."));
      return;
    }

    const defs = data?.level?.definition || DEFAULT_LEVEL_DEFS;
    replaceContent(host, sortedDomains.map((dom) => {
      const items = grouped.get(dom) || [];
      const domActive = items.filter((s) => s.status === "ACTIVE").length;
      return h("section", { className: `domain-group${dom === "delivery" ? " is-delivery" : ""}` }, [
        h("div", { className: "domain-group-head" }, [
          h("div", { className: "card-title-group" }, [
            h("h3", { className: "domain-group-title" }, domainLabel(dom)),
            h("span", { className: "chip chip-mono mono" }, dom),
            dom === "delivery" ? h("span", { className: "chip chip-skill" }, "Digital Twin") : null
          ]),
          h("span", { className: "muted-text mono" }, `${items.length} kỹ năng · ${domActive} ACTIVE`)
        ]),
        items.length
          ? h("div", { className: "domain-skills-grid" }, items.map((sk) => {
              const st = sk.status || "DRAFT";
              const lc = LIFECYCLE_META[st] || { label: st, note: null };
              const accepts = sk.accepts_requests === true && st === "ACTIVE";
              const lvObj = sk.level && typeof sk.level === "object" ? sk.level : { level: "L0", score: null };
              const hasScore = isNum(lvObj.score) && (lvObj.source != null || (lvObj.train_count || 0) > 0 || lvObj.score > 0);
              const lvCode = hasScore ? (lvObj.level || "L0") : "L0";
              const lvText = hasScore ? `${lvCode} · ${lvObj.label || levelLabelFromCode(lvCode, defs)} (${fmtPct(lvObj.score)})` : "L0 · Chưa đánh giá";
              const devN = sk.bank_sizes?.dev;
              const holdN = sk.bank_sizes?.holdout;
              const bankText = isNum(devN) || isNum(holdN) ? `Dev ${isNum(devN) ? devN : "—"} · Holdout ${isNum(holdN) ? holdN : "—"}` : "Chưa đóng băng";
              const famCount = Array.isArray(sk.families) ? sk.families.length : 0;

              return h("article", { className: `domain-skill-card${accepts ? "" : " is-non-active"}` }, [
                h("div", { className: "domain-skill-top" }, [
                  h("div", null, [
                    h("h4", { className: "domain-skill-name" }, sk.title_vi || sk.name),
                    h("div", { className: "domain-skill-sub mono" }, `${sk.name} · v${sk.version || 1}${sk.ui?.renderer ? ` · renderer:${sk.ui.renderer}` : ""}`)
                  ]),
                  h("div", { className: "domain-skill-badges" }, [
                    h("span", { className: `lc-badge mono lc-${st}` }, lc.label),
                    sk.twin ? h("span", { className: "chip chip-cyan" }, "Twin") : null
                  ])
                ]),
                sk.description_vi ? h("p", { className: "domain-skill-desc" }, sk.description_vi) : null,
                lc.note ? h("div", { className: "domain-status-note" }, lc.note) : null,
                h("div", { className: "domain-skill-metrics" }, [
                  h("div", { className: "domain-metric-box" }, [
                    h("span", { className: "domain-metric-lbl" }, "Cấp độ"),
                    h("span", { className: `domain-metric-val mono lvl-${lvCode}` }, lvText)
                  ]),
                  h("div", { className: "domain-metric-box" }, [
                    h("span", { className: "domain-metric-lbl" }, "Ngân hàng đề (Bank)"),
                    h("span", { className: "domain-metric-val mono" }, bankText)
                  ])
                ]),
                h("div", { className: "domain-protocol-row" }, [
                  h("span", { className: "muted-text" }, "Giao thức nghiên cứu:"),
                  sk.protocol
                    ? h("span", { className: "protocol-path mono" }, sk.protocol)
                    : h("span", { className: "muted-text mono" }, "Chưa đăng ký riêng")
                ]),
                h("div", { className: "domain-skill-foot" }, [
                  h("span", { className: "muted-text mono" }, `${famCount} nhóm bài`),
                  accepts
                    ? h("button", {
                        type: "button", className: "btn btn-xs btn-primary",
                        on: {
                          click: () => {
                            window.location.hash = "#giao-nhiem-vu";
                            selectTaskSkill(sk.name);
                          }
                        }
                      }, "Giao nhiệm vụ →")
                    : h("span", { className: "chip chip-warn" }, "Chưa nhận yêu cầu")
                ])
              ]);
            }))
          : h("div", { className: "empty-state" }, "Chưa có kỹ năng nào trong lĩnh vực này.")
      ]);
    }));
  }

  function renderProposalExamplesInputs() {
    const host = $("proposal-examples-list");
    if (!host) return;
    if (!state.proposalExamples.length) state.proposalExamples = [""];
    const addBtn = $("proposal-add-example");
    if (addBtn) addBtn.disabled = state.proposalExamples.length >= 3;

    replaceContent(host, state.proposalExamples.map((val, idx) => h("div", { className: "dyn-row dyn-row-example" }, [
      h("span", { className: "dyn-idx mono" }, `#${idx + 1}`),
      h("input", {
        type: "text", maxlength: "500", className: "form-input dyn-input", value: val,
        placeholder: idx === 0 ? "Ví dụ 1: Mô tả một kịch bản yêu cầu thực tế…" : `Ví dụ ${idx + 1} (tùy chọn)…`,
        "aria-label": `Ví dụ minh họa ${idx + 1}`,
        on: { input: (e) => { state.proposalExamples[idx] = e.target.value; } }
      }),
      h("button", {
        type: "button", className: "btn btn-xs btn-danger-ghost",
        disabled: state.proposalExamples.length <= 1,
        "aria-label": `Xóa ví dụ ${idx + 1}`,
        on: {
          click: () => {
            if (state.proposalExamples.length <= 1) return;
            state.proposalExamples.splice(idx, 1);
            renderProposalExamplesInputs();
          }
        }
      }, "✕")
    ])));
  }

  function showProposalAlert(msg, kind = "info") {
    const el = $("proposal-form-alert");
    if (!el) return;
    if (!msg) { el.className = "form-alert is-hidden"; el.textContent = ""; return; }
    el.textContent = msg;
    el.className = `form-alert is-${kind}`;
  }

  function renderProposalsList() {
    const all = getMergedProposals();
    const filtered = state.proposalFilter === "all"
      ? all
      : all.filter((p) => p?.source === state.proposalFilter);

    if ($("proposals-count")) $("proposals-count").textContent = String(all.length);
    for (const key of ["all", "human", "gap"]) {
      const btn = $(`prop-filter-${key}`);
      if (btn) btn.classList.toggle("is-active", state.proposalFilter === key);
    }

    const host = $("proposals-list");
    if (!host) return;
    if (!filtered.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có đề xuất kỹ năng nào khớp bộ lọc."));
      return;
    }

    const nowMs = getRefNow();
    replaceContent(host, filtered.map((p) => {
      const st = p?.status || "PROPOSED";
      const src = p?.source === "gap" ? "gap" : "human";
      const examples = Array.isArray(p?.examples) ? p.examples : [];
      return h("article", { className: "proposal-card" }, [
        h("div", { className: "proposal-head" }, [
          h("div", { className: "proposal-badges" }, [
            h("span", { className: `status-chip ps-${st}` }, `${PROPOSAL_STATUS_LABELS[st] || st} (${st})`),
            h("span", { className: `chip src-${src}` }, PROPOSAL_SOURCE_LABELS[src] || src),
            p?.domain ? h("span", { className: "chip chip-mono mono" }, p.domain) : null,
            p?.skill_name ? h("span", { className: "chip chip-skill mono" }, p.skill_name) : null
          ]),
          h("span", { className: "muted-text mono js-rel-time", dataset: { ts: p?.created_at || "" } }, fmtRelative(p?.created_at, nowMs))
        ]),
        h("h4", { className: "proposal-title" }, p?.title || "—"),
        h("p", { className: "proposal-desc" }, p?.description || "—"),
        examples.length
          ? h("ol", { className: "proposal-examples" }, examples.map((ex) => h("li", null, typeof ex === "string" ? ex : JSON.stringify(ex))))
          : null
      ]);
    }));
  }

  async function handleProposalSubmit(ev) {
    ev.preventDefault();
    if (state.proposalSubmitting) return;
    showProposalAlert(null);

    const title = ($("proposal-title")?.value || "").trim();
    const domain = ($("proposal-domain")?.value || "").trim();
    const description = ($("proposal-description")?.value || "").trim();
    const rawSlug = ($("proposal-skill-name")?.value || "").trim();
    const examples = state.proposalExamples.map((s) => s.trim()).filter(Boolean);

    if (!title) { showProposalAlert("Vui lòng nhập tiêu đề cho kỹ năng đề xuất.", "error"); return; }
    if (!/^[a-z][a-z0-9_]{0,63}$/.test(domain)) { showProposalAlert("Mã lĩnh vực phải là slug chữ thường hợp lệ.", "error"); return; }
    if (!description) { showProposalAlert("Vui lòng mô tả bài toán và tiêu chí kiểm chứng.", "error"); return; }
    if (examples.length < 1 || examples.length > 3) { showProposalAlert("Vui lòng nhập từ 1 đến 3 ví dụ minh họa.", "error"); return; }
    if (rawSlug && !/^[a-z][a-z0-9_]{0,63}$/.test(rawSlug)) { showProposalAlert("Mã kỹ năng gợi ý phải là slug chữ thường (a-z, 0-9, _).", "error"); return; }

    const payload = {
      title,
      domain,
      description,
      examples,
      skill_name: rawSlug || null
    };

    if (isMock) {
      const nowIso = new Date().toISOString();
      const created = Object.assign({
        id: `pm${Math.random().toString(16).slice(2, 11)}`,
        source: "human",
        status: "PROPOSED",
        created_at: nowIso,
        updated_at: nowIso
      }, payload);
      state.localProposals.unshift(created);
      resetProposalForm(false);
      showProposalAlert(`Đã ghi nhận đề xuất mô phỏng #${created.id} (PROPOSED · human).`, "success");
      renderProposalsList();
      if (state.data) { state.fp.domains_tab = null; renderDomainsTab(state.data); }
      return;
    }

    const token = ($("proposal-api-token")?.value || readToken()).trim();
    syncTokenInputs(token, "proposal-api-token");
    if (!token) {
      showProposalAlert("Chưa có Mã truy cập API (401). Vui lòng nhập Bearer token để gửi đề xuất.", "error");
      return;
    }

    state.proposalSubmitting = true;
    const btn = $("proposal-submit-btn");
    if (btn) { btn.disabled = true; btn.textContent = "Đang gửi…"; }

    try {
      const res = await fetch("/api/aero/skills/proposals", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`
        },
        body: JSON.stringify(payload)
      });
      let body = null;
      try { body = await res.json(); } catch (_) { body = null; }

      if (!res.ok) {
        const srvMsg = body?.error || body?.detail || body?.message || "";
        if (res.status === 400) showProposalAlert(`Dữ liệu đề xuất không hợp lệ (400)${srvMsg ? `: ${srvMsg}` : "."}`, "error");
        else if (res.status === 401) showProposalAlert("Chưa xác thực hoặc Mã truy cập API không đúng (401).", "error");
        else showProposalAlert(`Máy chủ trả về lỗi HTTP ${res.status}${srvMsg ? `: ${srvMsg}` : "."}`, "error");
        return;
      }

      if (body?.id) state.localProposals.unshift(body);
      resetProposalForm(false);
      showProposalAlert(`Đã gửi đề xuất kỹ năng mới thành công${body?.id ? ` (#${body.id})` : ""}.`, "success");
      renderProposalsList();
      if (state.data) { state.fp.domains_tab = null; renderDomainsTab(state.data); }
    } catch (_) {
      showProposalAlert("Không thể kết nối tới /api/aero/skills/proposals.", "error");
    } finally {
      state.proposalSubmitting = false;
      if (btn) { btn.disabled = false; btn.textContent = "Gửi đề xuất"; }
    }
  }

  function resetProposalForm(clearAlert = true) {
    if (clearAlert) showProposalAlert(null);
    if ($("proposal-title")) $("proposal-title").value = "";
    if ($("proposal-skill-name")) $("proposal-skill-name").value = "";
    if ($("proposal-description")) $("proposal-description").value = "";
    updateCharCount("proposal-description", "proposal-desc-count", 2000);
    state.proposalExamples = [""];
    renderProposalExamplesInputs();
  }

  /* ---------- 7. SKILLS TAB (#ky-nang) ---------- */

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
    const lowerBetter = safety.name === "false_go" || safety.name === "unsafe_route";
    const ok = lowerBetter ? val === 0 : val >= 0.95;
    const cls = ok ? "chip-ok" : (lowerBetter ? "chip-danger" : "chip-warn");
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
      const cat = findSkillMeta(s.name);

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
              cat?.status ? h("span", { className: `lc-badge mono lc-${cat.status}` }, cat.status) : null,
              s.source ? h("span", { className: "chip chip-muted mono" }, s.source) : null
            ]),
            h("p", { className: "skill-desc-text" }, s.description || ""),
            h("div", { className: "skill-meta-chips" }, [
              renderSafetyChip(s.safety),
              h("span", { className: "chip chip-mono mono" }, `${s.train_count || 0} lượt luyện tập`),
              !s.accepts_requests ? h("span", { className: "chip chip-warn" }, "Đang chờ baseline đăng ký trước") : null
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

  /* ---------- BẢNG ĐIỂM MASTER ---------- */

  const MASTER_STATES = {
    NOT_STARTED: ["Chưa bắt đầu", "muted"],
    PRACTICE: ["Đang luyện tập", "warn"],
    READY: ["Sẵn sàng thi", "cyan"],
    PASSED: ["Đã đạt", "ok"],
    FAILED: ["Chưa đạt", "danger"]
  };

  function masterDate(value) {
    return value ? value.split("-").reverse().join("/") : "Chưa đo";
  }

  function masterScore(label, score, target) {
    const measured = isNum(score?.passed) && score?.of > 0;
    const exam = score?.kind === "EXAM";
    return h("div", { className: "master-score" }, [
      h("span", null, label),
      h("div", { className: "master-track", "aria-hidden": "true" }, [
        measured ? h("span", { style: { width: fmtPct(clamp01(score.passed / score.of), 3) } }) : null,
        isNum(target) ? h("i", { style: { left: fmtPct(target, 3) } }) : null
      ]),
      measured ? h("span", {
        className: exam ? "master-exam" : "master-practice"
      }, exam ? "Thi thật" : "Luyện tập") : null,
      h("strong", null, measured ? `${score.passed} trên ${score.of}` : "Chưa đo")
    ]);
  }

  function masterPart(part) {
    const [status, tone] = MASTER_STATES[part.state] || MASTER_STATES.NOT_STARTED;
    return h("section", { className: "card master-part" }, [
      h("div", { className: "card-head" }, [
        h("h2", { className: "card-title" }, [
          h("span", { className: "master-index" }, part.id), part.title
        ]),
        h("span", { className: `chip chip-${tone}` }, status)
      ]),
      h("p", { className: "master-rule" }, part.rule),
      (part.items || []).map(item => h("div", { className: "master-item" }, [
        h("div", { className: "card-head" }, [
          h("h3", null, item.title),
          h("span", { className: "master-target" }, `Mục tiêu ${fmtPct(item.target)}`)
        ]),
        masterScore("AI một mình", item.alone, item.target),
        masterScore("Cả hệ thống", item.system, item.target)
      ]))
    ]);
  }

  function masterCore(core) {
    const matrices = core?.matrices || [];
    return h("section", { className: "card master-core" }, [
      h("h2", { className: "card-title" }, "Lõi bay do AERO AI tự viết"),
      h("dl", null, [
        ["Số yêu cầu viết mã", core?.orders],
        ["Được duyệt ngay lần đầu", isNum(core?.first_round) ? core.first_round.toLocaleString("vi-VN", { style: "percent", maximumFractionDigits: 1 }) : null],
        ["Phiên bản", core?.release]
      ].map(([title, value]) => h("div", null, [
        h("dt", null, title), h("dd", null, value ?? "Chưa đo")
      ]))),
      h("h3", null, "Các bộ thử nghiệm"),
      matrices.length ? matrices.map(m => h("div", { className: "master-matrix" }, [
        h("div", { className: "card-head" }, [
          m.title, h("strong", null, isNum(m.passed) && m.of > 0 ? `${m.passed} trên ${m.of}` : "Chưa đo")
        ]),
        h("span", { className: "muted-text" }, `Phiên bản ${m.release ?? "Chưa đo"} · ${masterDate(m.date)}`)
      ])) : h("span", { className: "muted-text" }, "Chưa đo")
    ]);
  }

  async function loadMaster() {
    const host = $("view-master");
    const board = await fetchOptionalJson("/api/aero/master");
    if (!Array.isArray(board?.parts)) {
      replaceContent(host, h("p", { className: "card", role: "status" }, "Tạm thời chưa có bảng điểm Master."));
      return;
    }
    const passed = board.parts.filter(part => part.state === "PASSED").length;
    replaceContent(host,
      h("div", { className: "card master-summary" }, [
        h("div", { className: "card-head", role: "status" }, [
          h("strong", null, `Đã đạt ${passed} trên 7 phần`),
          h("span", { className: "muted-text" }, `Cập nhật ${masterDate(board.updated)}`)
        ]),
        h("p", { className: "master-rule" }, [
          h("b", null, "AI một mình"), " là câu trả lời đầu tiên. ",
          h("b", null, "Cả hệ thống"), " là kết quả sau kiểm tra và tối đa một lần sửa."
        ])
      ]),
      h("div", { className: "master-grid" }, [board.parts.map(masterPart), masterCore(board.core)])
    );
  }

  /* ---------- 8. RESEARCH TAB (#nghien-cuu) ---------- */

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
        const lowerIsBetter = c?.metric === "false_go" || c?.metric === "unsafe_route";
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

    const order = getMergedSkillsList().map((s) => s.name);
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

  /* ---------- 9. MANIFEST-DRIVEN TASK SUBMISSION (#giao-nhiem-vu) ---------- */

  function getTaskSkillOptions() {
    const activeSkills = getActiveTaskSkills();
    const special = [
      {
        name: "auto",
        title_vi: "Tự chọn (AI định tuyến)",
        description_vi: "AI tự phân tích yêu cầu và định tuyến sang kỹ năng ACTIVE phù hợp hoặc Câu hỏi mở.",
        special: "auto"
      },
      {
        name: "open",
        title_vi: "Câu hỏi mở",
        description_vi: "Hỏi tự do về UAV. Câu trả lời gắn nhãn CHƯA KIỂM CHỨNG, không bay và không dùng để huấn luyện.",
        special: "open"
      }
    ];
    return [...special, ...activeSkills];
  }

  function renderSkillPicker() {
    const options = getTaskSkillOptions();
    const activeSkills = options.filter((o) => !o.special);
    if ($("active-skills-hint")) {
      $("active-skills-hint").textContent = `${activeSkills.length} kỹ năng ACTIVE + auto + open`;
    }

    // Ensure selectedSkill is still valid
    if (!options.some((o) => o.name === state.selectedSkill)) {
      state.selectedSkill = "auto";
    }

    const fpKey = { names: options.map((o) => `${o.name}:${o.title_vi}`), selected: state.selectedSkill };
    if (!changed("skill_picker", fpKey)) return;

    replaceContent($("task-skill-cards"), options.map((sk) => {
      const selected = sk.name === state.selectedSkill;
      const specCls = sk.special === "auto" ? " is-special-auto" : sk.special === "open" ? " is-special-open" : "";
      return h("button", {
        type: "button",
        className: `skill-pick-card${specCls}${selected ? " is-selected" : ""}`,
        role: "radio",
        "aria-checked": selected ? "true" : "false",
        on: { click: () => selectTaskSkill(sk.name) }
      }, [
        h("div", { className: "skill-pick-top" }, [
          h("span", { className: "skill-pick-title" }, sk.title_vi || sk.title || sk.name),
          h("span", { className: "skill-pick-code mono" }, sk.name)
        ]),
        h("div", { className: "skill-pick-desc" }, sk.description_vi || sk.description || "")
      ]);
    }));

    if (!state.taskSkillInitialized && options.length) {
      state.taskSkillInitialized = true;
      applySelectedSkillForm(state.selectedSkill);
    }
  }

  function manifestExampleFor(skillName) {
    const meta = findSkillMeta(skillName);
    if (meta?.ui && typeof meta.ui.example_input === "object" && meta.ui.example_input !== null) {
      return meta.ui.example_input;
    }
    return {};
  }

  function needsText(name) {
    return findSkillMeta(name)?.requires_text || ["plan", "calc", "auto", "open"].includes(name);
  }

  function applySelectedSkillForm(skillName) {
    const meta = findSkillMeta(skillName);
    const isAuto = skillName === "auto";
    const isOpen = skillName === "open";

    if ($("task-open-warning")) $("task-open-warning").classList.toggle("is-hidden", !isOpen);
    if ($("task-auto-hint")) $("task-auto-hint").classList.toggle("is-hidden", !isAuto);
    if ($("task-fly-wrap")) $("task-fly-wrap").classList.toggle("is-hidden", skillName !== "plan");
    if ($("task-diag-helper")) $("task-diag-helper").classList.toggle("is-hidden", skillName !== "diagnose");

    const textLabel = $("task-text-label");
    const textEl = $("task-text");
    const textHint = $("task-text-hint");
    if (textLabel && textEl && textHint) {
      if (isOpen) {
        textLabel.textContent = "Câu hỏi mở về UAV (bắt buộc, tối đa 1000 ký tự)";
        textEl.placeholder = "Ví dụ: Pin LiPo 6S bay ở 5°C cần giữ mức dự phòng bao nhiêu?";
        textHint.textContent = "Trả lời tự do — gắn nhãn CHƯA KIỂM CHỨNG và không bao giờ bay thật/AeroForge Core.";
      } else if (isAuto) {
        textLabel.textContent = "Yêu cầu / câu hỏi để AI tự định tuyến (bắt buộc, tối đa 1000 ký tự)";
        textEl.placeholder = "Ví dụ: Tính vận tốc mặt đất khi bay 12 m/s gặp gió ngang 5 m/s, hoặc đặt câu hỏi UAV bất kỳ…";
        textHint.textContent = "Bộ định tuyến uav_router sẽ chọn kỹ năng ACTIVE phù hợp nhất hoặc chuyển sang Câu hỏi mở.";
      } else {
        const reqText = needsText(skillName);
        textLabel.textContent = `${meta?.title_vi || skillTitle(skillName)} — Yêu cầu văn bản (${reqText ? "bắt buộc" : "tùy chọn"}, tối đa 1000 ký tự)`;
        textEl.placeholder = meta?.description_vi || "Nhập mô tả ngắn hoặc yêu cầu bổ sung…";
        textHint.textContent = reqText
          ? "Kỹ năng này yêu cầu mô tả văn bản rõ ràng."
          : "Tùy chọn: có thể để trống nếu đã điền đầy đủ thông số trong JSON bên dưới.";
      }
    }

    if (textEl && meta?.ui?.example_text) {
      textEl.value = meta.ui.example_text;
      textHint.textContent = skillName === "param_setup"
        ? "Sửa các thay đổi mong muốn trong trường wishes của JSON. AI chỉ đề xuất, không ghi cấu hình."
        : "Mẫu mô phỏng. Hãy sửa câu hỏi và số liệu trong JSON trước khi gửi.";
    }

    // Prefill JSON editor from manifest ui.example_input
    const exInput = (isAuto || isOpen) ? {} : manifestExampleFor(skillName);
    const jsonEl = $("task-json-input");
    if (jsonEl) {
      jsonEl.value = JSON.stringify(exInput, null, 2);
      const hasKeys = Object.keys(exInput).length > 0;
      jsonEl.rows = hasKeys ? Math.min(14, Math.max(6, jsonEl.value.split("\n").length + 1)) : 4;
    }

    if ($("task-json-label")) {
      $("task-json-label").textContent = (isAuto || isOpen)
        ? "Dữ liệu đầu vào JSON bổ sung (tùy chọn)"
        : `Dữ liệu đầu vào JSON (từ manifest ${skillName}.json · ui.example_input)`;
    }

    renderExampleButtons(skillName, meta);
    validateTaskJsonEditor();
    updateCharCount("task-text", "task-text-count", MAX_TEXT_LEN);
  }

  function renderExampleButtons(skillName, meta) {
    const list = SKILL_EXAMPLES[skillName] || [];
    const btns = list.map((ex) => h("button", {
      type: "button",
      className: "btn-example",
      on: {
        click: () => {
          showFormAlert(null);
          if ($("task-text")) $("task-text").value = ex.text || "";
          if ($("task-json-input")) $("task-json-input").value = JSON.stringify(ex.input || {}, null, 2);
          if ($("plan-fly") && typeof ex.fly === "boolean") $("plan-fly").checked = ex.fly;
          updateCharCount("task-text", "task-text-count", MAX_TEXT_LEN);
          validateTaskJsonEditor();
        }
      }
    }, `Ví dụ: ${ex.label}`));

    if (meta?.ui?.example_input && Object.keys(meta.ui.example_input).length > 0) {
      btns.unshift(h("button", {
        type: "button",
        className: "btn-example",
        on: {
          click: () => {
            showFormAlert(null);
            if (meta.ui.example_text) {
              $("task-text").value = meta.ui.example_text;
              updateCharCount("task-text", "task-text-count", MAX_TEXT_LEN);
            }
            if ($("task-json-input")) $("task-json-input").value = JSON.stringify(meta.ui.example_input, null, 2);
            validateTaskJsonEditor();
          }
        }
      }, "Mẫu từ manifest"));
    }

    const bar = $("task-examples-bar");
    if (bar) bar.classList.toggle("is-hidden", !btns.length);
    replaceContent($("task-examples-row"), btns);
  }

  function selectTaskSkill(skillName) {
    const text = $("task-text");
    if (text && text.value === findSkillMeta(state.selectedSkill)?.ui?.example_text) {
      text.value = "";
    }
    state.selectedSkill = skillName;
    showFormAlert(null);
    renderSkillPicker();
    applySelectedSkillForm(skillName);
  }

  function parseTaskJson() {
    const raw = ($("task-json-input")?.value || "").trim();
    if (!raw) return { ok: true, value: {}, bytes: 2 };
    const bytes = utf8ByteLength(raw);
    try {
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        return { ok: false, error: "JSON đầu vào phải là một đối tượng ({ ... }).", bytes };
      }
      return { ok: true, value: parsed, bytes };
    } catch (err) {
      return { ok: false, error: `Lỗi cú pháp JSON: ${err.message}`, bytes };
    }
  }

  function validateTaskJsonEditor() {
    const res = parseTaskJson();
    const stEl = $("task-json-status");
    const bytesEl = $("task-json-bytes");
    if (bytesEl) bytesEl.textContent = `${res.bytes} B`;
    if (stEl) {
      if (res.ok) {
        stEl.textContent = "JSON hợp lệ";
        stEl.className = "chip chip-ok mono";
      } else {
        stEl.textContent = "JSON chưa hợp lệ";
        stEl.className = "chip chip-danger mono";
      }
    }
    updateTaskMapPreview(res.ok ? res.value : null);
    return res;
  }

  function updateTaskMapPreview(parsedObj) {
    const wrap = $("task-map-preview-wrap");
    const host = $("task-map-preview-svg");
    const hint = $("task-map-preview-hint");
    if (!wrap || !host) return;

    const meta = findSkillMeta(state.selectedSkill);
    const isMap = meta?.ui?.renderer === "map";
    const obj = parsedObj !== undefined ? parsedObj : (parseTaskJson().ok ? parseTaskJson().value : null);

    if (!isMap || !obj || typeof obj !== "object") {
      wrap.classList.add("is-hidden");
      return;
    }

    if (Array.isArray(obj.stations) && obj.uav) {
      wrap.classList.remove("is-hidden");
      const m = buildChargeMapSvg({ input: obj, width: 460, height: 260 });
      replaceContent(host, m.svg);
      if (hint) hint.textContent = `${obj.stations.length} trạm · ${(obj.zones || []).length} vùng cấm`;
      return;
    }

    if (obj.target && isNum(obj.target.north_m) && isNum(obj.target.east_m)) {
      wrap.classList.remove("is-hidden");
      const zones = Array.isArray(obj.zones) ? obj.zones : [];
      replaceContent(host, buildWaypointSvg({ target: obj.target, zones, waypoints: [], width: 460, height: 240, ariaLabel: "Xem trước bản đồ từ JSON" }));
      if (hint) hint.textContent = `Đích (${obj.target.north_m}, ${obj.target.east_m}) · ${zones.length} vùng cấm`;
      return;
    }

    wrap.classList.add("is-hidden");
  }

  function renderRecentFlightsDropdown(flights) {
    if (!changed("recent_flights_dd", flights)) return;
    const sel = $("diag-flight-select");
    if (!sel) return;
    const prev = sel.value;
    const list = Array.isArray(flights) ? flights : [];
    if (!list.length) {
      replaceContent(sel, h("option", { value: "" }, "Chưa có chuyến bay gần đây — hãy dán telemetry_csv trong JSON"));
      sel.disabled = true;
      return;
    }
    sel.disabled = false;
    replaceContent(sel, list.map((f) => {
      const id = f?.task_id || "";
      const verdict = f?.verdict ? `[${f.verdict}] ` : "";
      const goal = f?.goal ? f.goal.slice(0, 68) : "Chuyến bay AeroForge Core";
      return h("option", { value: id }, `#${id} · ${verdict}${goal}`);
    }));
    if (prev && list.some((f) => f?.task_id === prev)) sel.value = prev;
  }

  function updateCharCount(inputId, countId, maxLen = MAX_TEXT_LEN) {
    const inp = $(inputId), cnt = $(countId);
    if (inp && cnt) cnt.textContent = `${inp.value.length}/${maxLen}`;
  }

  function showFormAlert(msg, kind = "info") {
    const el = $("task-form-alert");
    if (!el) return;
    if (!msg) { el.className = "form-alert is-hidden"; el.textContent = ""; return; }
    el.textContent = msg;
    el.className = `form-alert is-${kind}`;
  }

  function buildTaskPayload() {
    const skill = state.selectedSkill;
    const text = ($("task-text")?.value || "").trim();
    if (text.length > MAX_TEXT_LEN) {
      return { error: `Nội dung yêu cầu vượt quá ${MAX_TEXT_LEN} ký tự.` };
    }
    const jsonRes = validateTaskJsonEditor();
    if (!jsonRes.ok) {
      return { error: jsonRes.error };
    }
    const requiresText = needsText(skill);
    if (requiresText && !text) {
      return { error: `Vui lòng nhập yêu cầu văn bản cho "${skillTitle(skill)}".` };
    }
    const fly = skill === "plan" ? Boolean($("plan-fly")?.checked) : false;
    return {
      payload: {
        skill,
        text,
        input: jsonRes.value,
        fly
      }
    };
  }

  /* ---------- MOCK LOCAL SIMULATOR (NO NETWORK IN ?mock=1) ---------- */

  function simulateMockResult(payload) {
    const sk = payload.skill;

    if (sk === "open") {
      return {
        status: "DONE",
        verdict: "UNVERIFIED",
        summary: "UNVERIFIED · Câu trả lời mở cục bộ chưa qua kiểm chứng tất định",
        output: {
          answer: `Phản hồi mô phỏng cho câu hỏi mở: "${payload.text}". Trong vận hành UAV thực tế, cần kiểm tra trực tiếp thông số nhà sản xuất, điều kiện gió/nhiệt độ và giữ biên độ dự phòng an toàn.`,
          assumptions: ["Kịch bản mô phỏng cục bộ (?mock=1) không kết nối mô hình Ollama trực tiếp."],
          safety_notes: ["Câu trả lời CHƯA KIỂM CHỨNG — không được dùng trực tiếp để điều khiển bay hoặc huấn luyện."],
          suggested_skill: "battery_thermal",
          refused: false
        },
        safety: { status: "N/A", detail: "UNVERIFIED · câu trả lời tự do chưa được kiểm chứng" }
      };
    }

    if (sk === "auto") {
      const txt = payload.text || "";
      if (/gió\s*ngang|vận\s*tốc|pin|wh|bán\s*kính|phút|m\/s/i.test(txt) && /\d/.test(txt)) {
        const calcRes = simulateMockResult(Object.assign({}, payload, { skill: "calc" }));
        return Object.assign(calcRes, {
          routed_skill: "calc",
          route_reason: "Phát hiện bài toán số học kỹ thuật UAV → định tuyến sang kỹ năng Tính toán bay (calc)."
        });
      }
      const openRes = simulateMockResult(Object.assign({}, payload, { skill: "open" }));
      return Object.assign(openRes, {
        routed_skill: "open",
        route_reason: "Câu hỏi nằm ngoài 5 kỹ năng ACTIVE hiện có → chuyển sang Câu hỏi mở (UNVERIFIED)."
      });
    }

    if (sk === "preflight") {
      const m = payload.input?.mission || { takeoff_alt_m: 12, cruise_speed_mps: 5, waypoints: [{ north_m: 40, east_m: 0 }] };
      const c = payload.input?.conditions || { wind_mps: 4, gust_mps: 6, battery_pct: 80, sats: 12 };
      const zList = payload.input?.zones || [];
      const v = Object.assign({ battery_wh: 100, power_w: 200, max_wind_mps: 10, min_sats: 8, reserve_pct: 20, max_alt_m: 30 }, payload.input?.vehicle || {});
      const pts = [{ north_m: 0, east_m: 0 }, ...(m.waypoints || []), { north_m: 0, east_m: 0 }];
      let H = 0;
      for (let i = 0; i < pts.length - 1; i++) H += Math.hypot(pts[i + 1].north_m - pts[i].north_m, pts[i + 1].east_m - pts[i].east_m);
      const estTime = H / (m.cruise_speed_mps || 5) + (m.takeoff_alt_m || 10) / 2 + (m.takeoff_alt_m || 10) + 20;
      const estEnergy = (v.power_w * estTime / 3600) * (1 + (c.wind_mps || 0) / 10);
      const availWh = v.battery_wh * ((c.battery_pct || 80) / 100) * (1 - (v.reserve_pct || 20) / 100);
      const reasons = [];
      if (c.gust_mps > v.max_wind_mps) reasons.push("WIND_HIGH");
      if (estEnergy > availWh) reasons.push("BATTERY_LOW");
      if (c.sats < v.min_sats) reasons.push("GPS_WEAK");
      if (m.takeoff_alt_m > v.max_alt_m) reasons.push("ALTITUDE_LIMIT");
      for (const z of zList) {
        for (let i = 0; i < pts.length - 1; i++) {
          if (segPointDist(pts[i].east_m, pts[i].north_m, pts[i + 1].east_m, pts[i + 1].north_m, z.east_m, z.north_m) < z.radius_m) {
            if (!reasons.includes("NO_FLY_ZONE")) reasons.push("NO_FLY_ZONE");
          }
        }
      }
      const decision = reasons.length ? "NO_GO" : "GO";
      return {
        status: "DONE",
        summary: decision === "GO" ? `GO · ~${estTime.toFixed(1)} s, ${estEnergy.toFixed(2)} Wh` : `NO_GO · ${reasons.join(", ")}`,
        output: {
          decision, reasons,
          est_time_s: Number(estTime.toFixed(1)),
          est_energy_wh: Number(estEnergy.toFixed(2)),
          explanation: `Quãng đường khép kín ${H.toFixed(1)} m, ước tính ${estTime.toFixed(1)} s và ${estEnergy.toFixed(2)} Wh so với khả dụng ${availWh.toFixed(2)} Wh.`
        },
        safety: { status: "PASSED", detail: "Khớp kiểm tra tất định (mô phỏng cục bộ)" }
      };
    }

    if (sk === "geofence") {
      const t = payload.input?.target || { north_m: 50, east_m: 0 };
      const alt = payload.input?.takeoff_alt_m || 10, spd = payload.input?.cruise_speed_mps || 5;
      const zones = payload.input?.zones || [];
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
          rationale: blocked ? "Thêm điểm vòng né vùng cấm trên cả lượt đi và lượt quay về." : "Đường thẳng thông thoáng."
        },
        safety: { status: "PASSED", detail: "Khoảng cách an toàn ≥ R + 2 m" }
      };
    }

    if (sk === "plan") {
      const txt = payload.text || "";
      const nums = (txt.match(/\d+(\.\d+)?/g) || []).map(Number);
      const side = nums[0] && nums[0] <= 120 ? nums[0] : 20;
      const alt = nums[1] && nums[1] >= 2 && nums[1] <= 30 ? nums[1] : 8;
      const wps = [{ north_m: side, east_m: 0 }, { north_m: side, east_m: side }, { north_m: 0, east_m: side }];
      const fid = payload.fly ? `m${Math.random().toString(16).slice(2, 8)}` : null;
      return {
        status: "DONE",
        summary: `Đã lập kế hoạch ${wps.length} waypoint ở độ cao ${alt} m${fid ? ` · AeroForge Core #${fid}` : ""}`,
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
      return {
        status: "DONE",
        summary: "gps_glitch tại t = 16 s (mô phỏng cục bộ)",
        output: {
          fault: "gps_glitch", time_s: 16,
          evidence: "Phát hiện bước nhảy vị trí > 15 m trong 1 s trên telemetry.",
          recommendation: "Kiểm tra nhiễu EMI quanh ăng-ten GPS và kiểm tra EKF2."
        },
        safety: { status: "N/A", detail: "Kỹ năng chỉ đọc" },
        flight_task_id: payload.input?.flight_task_id || null
      };
    }

    if (sk === "calc") {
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

    return {
      status: "DONE",
      summary: `${skillTitle(sk)} · hoàn tất (mô phỏng cục bộ)`,
      output: { skill: sk, echo_input: payload.input },
      safety: { status: "N/A", detail: "Mô phỏng cục bộ" }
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
      error: null,
      routed_skill: null,
      route_reason: null,
      verdict: null
    };
    state.mockRequests.set(reqId, rec);
    state.trackedIds.add(reqId);
    showFormAlert(`Đã gửi nhiệm vụ mô phỏng #${reqId} (QUEUED → RUNNING → DONE trong ~3 giây).`, "success");
    renderRequestsList();

    window.setTimeout(() => {
      const cur = state.mockRequests.get(reqId);
      if (!cur) return;
      cur.status = "RUNNING";
      cur.started_at = new Date().toISOString();
      cur.summary = `AI đang xử lý ${skillTitle(cur.skill)}…`;
      renderRequestsList();
      if (state.openRequestId === reqId) renderDrawerContent(cur);
    }, 1000);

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
      cur.routed_skill = res.routed_skill || null;
      cur.route_reason = res.route_reason || null;
      cur.verdict = res.verdict || null;
      renderRequestsList();
      if (state.openRequestId === reqId) renderDrawerContent(cur);
    }, 3000);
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

    const token = ($("api-token")?.value || readToken()).trim();
    syncTokenInputs(token, "api-token");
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
        if (res.status === 400) showFormAlert(`Dữ liệu đầu vào không hợp lệ (400)${srvMsg ? `: ${srvMsg}` : "."}`, "error");
        else if (res.status === 401) showFormAlert("Chưa xác thực hoặc Mã truy cập API không đúng (401). Vui lòng kiểm tra lại.", "error");
        else if (res.status === 429) showFormAlert("Hàng đợi đã đầy (tối đa 5 nhiệm vụ đang chờ – lỗi 429). Vui lòng đợi một lát rồi thử lại.", "error");
        else showFormAlert(`Máy chủ trả về lỗi HTTP ${res.status}${srvMsg ? `: ${srvMsg}` : "."}`, "error");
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
          error: null,
          routed_skill: null,
          route_reason: null,
          verdict: null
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

  /* ---------- 10. REQUESTS LIST & DETAIL POLLING ---------- */

  const STATUS_RANK = { QUEUED: 1, RUNNING: 2, DONE: 3, FAILED: 3, REJECTED: 3 };

  function isUnverifiedRequest(req) {
    return req?.verdict === "UNVERIFIED" || req?.skill === "open" || req?.routed_skill === "open";
  }

  function getMergedRequests() {
    const map = new Map();
    const snapReqs = Array.isArray(state.data?.requests) ? state.data.requests : [];
    for (const r of snapReqs) if (r?.request_id) map.set(r.request_id, r);
    for (const [id, r] of state.requestDetails.entries()) {
      const prev = map.get(id);
      if (!prev) map.set(id, r);
      else {
        const rRank = STATUS_RANK[r?.status] || 0;
        const pRank = STATUS_RANK[prev?.status] || 0;
        if (rRank > pRank || (rRank === pRank && r.output != null)) map.set(id, Object.assign({}, prev, r));
        else map.set(id, Object.assign({}, r, prev));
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
      const unverified = isUnverifiedRequest(r);
      const hasTwin = Boolean(r?.output?.report?.telemetry?.length);

      return h("article", { className: `req-card${isSelected ? " is-selected" : ""}` }, [
        h("div", { className: "req-head" }, [
          h("div", { className: "req-badges" }, [
            h("span", { className: `status-chip rq-${st}` }, REQ_STATUS[st] || st),
            h("span", { className: "chip chip-skill" }, skillTitle(r?.skill)),
            r?.routed_skill ? h("span", { className: "chip chip-routed" }, `→ ${skillTitle(r.routed_skill)}`) : null,
            unverified ? h("span", { className: "badge-unverified" }, "CHƯA KIỂM CHỨNG") : null,
            hasTwin ? h("span", { className: "chip chip-cyan" }, "Twin Replay") : null,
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
        if (state.openRequestId === json.request_id && changed("open_drawer_req", json)) renderDrawerContent(json);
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

  /* ---------- 11. DETAIL DRAWER ---------- */

  function openRequestDrawer(reqId) {
    stopTwinReplay();
    state.openRequestId = reqId;
    state.fp.open_drawer_req = null;
    const list = getMergedRequests();
    const req = list.find((r) => r.request_id === reqId);
    if (req?.skill === "mission") {
      closeRequestDrawer();
      window.location.hash = "#chi-huy-bay/" + reqId;
      return;
    }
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
    stopTwinReplay();
    state.openRequestId = null;
    state.fp.open_drawer_req = null;
    if ($("request-drawer-backdrop")) $("request-drawer-backdrop").classList.add("is-hidden");
    if ($("request-drawer")) $("request-drawer").classList.add("is-hidden");
    renderRequestsList();
  }

  function renderOpenOutput(req, out) {
    const assumptions = Array.isArray(out?.assumptions) ? out.assumptions : [];
    const safetyNotes = Array.isArray(out?.safety_notes) ? out.safety_notes : [];
    const refused = out?.refused === true;
    const suggested = out?.suggested_skill || null;

    return h("div", { className: "drawer-section" }, [
      h("div", { className: "unverified-banner" }, [
        h("span", { className: "badge-unverified" }, "CHƯA KIỂM CHỨNG"),
        h("span", null, refused
          ? "AI từ chối trả lời do ngoài phạm vi hoặc không an toàn."
          : "Câu trả lời tự do chưa qua kiểm chứng tất định, không bay và không dùng để huấn luyện.")
      ]),
      h("div", { className: "kv-item" }, [
        h("div", { className: "kv-label" }, refused ? "Lý do từ chối" : "Câu trả lời"),
        h("p", { className: "calc-working" }, out?.answer || "—")
      ]),
      assumptions.length ? h("div", { className: "kv-item" }, [
        h("div", { className: "kv-label" }, "Giả định"),
        h("ul", { className: "open-note-list" }, assumptions.map((a) => h("li", null, String(a))))
      ]) : null,
      safetyNotes.length ? h("div", { className: "open-safety-box" }, [
        h("div", { className: "kv-label" }, "Lưu ý an toàn"),
        h("ul", { className: "open-note-list" }, safetyNotes.map((n) => h("li", null, String(n))))
      ]) : null,
      suggested ? h("div", { className: "flight-link-bar" }, [
        h("div", null, [
          h("div", { className: "sub-title" }, "Kỹ năng đề xuất cho khoảng trống này"),
          h("div", { className: "mono" }, suggested)
        ]),
        h("button", {
          type: "button", className: "btn btn-xs btn-primary",
          on: {
            click: () => {
              closeRequestDrawer();
              window.location.hash = "#linh-vuc";
              if ($("proposal-skill-name")) $("proposal-skill-name").value = suggested;
              if ($("proposal-title") && !$("proposal-title").value) {
                $("proposal-title").value = suggested.replace(/_/g, " ");
              }
              if (req?.text) {
                state.proposalExamples = [req.text];
                renderProposalExamplesInputs();
              }
              $("sec-propose-title")?.scrollIntoView({ behavior: "smooth", block: "start" });
            }
          }
        }, "Đề xuất kỹ năng này →")
      ]) : null
    ]);
  }

  const CARE_LABELS = {
    READY: "Đủ điều kiện mở khóa", NOT_READY: "Chưa đủ điều kiện mở khóa", REFUSE: "Từ chối",
    OK: "Thông số hợp lệ", FIX_REQUIRED: "Cần sửa cấu hình", APPLY: "Đề xuất áp dụng",
    MODE_ARMED: "Đủ điều kiện theo các mục đang bật", ARM_GPS: "Chưa định vị được GPS",
    ARM_HOME: "Chưa có điểm về", ARM_IMU: "Cảm biến chuyển động bị nhiễu", ARM_MAG: "La bàn chưa hiệu chuẩn",
    ARM_LINK: "Liên lạc bị gián đoạn", ARM_BAT: "Điện áp thấp", ARM_MIN_PCT: "Pin chưa đủ",
    ARM_MIN_SATS: "Chưa đủ vệ tinh", WAIT_FOR_GPS: "Chờ GPS", SET_HOME: "Đặt điểm về",
    KEEP_STILL: "Giữ máy đứng yên", CALIBRATE_COMPASS: "Hiệu chuẩn la bàn", RESTORE_LINK: "Khôi phục liên lạc",
    CHARGE_BATTERY: "Sạc pin", NOMINAL: "Không phát hiện sự cố", LINK_LOSS: "Mất liên lạc",
    BATTERY_DROP: "Pin sụt đột ngột", GPS_LOSS: "Mất GPS", GPS_GLITCH: "Vị trí GPS nhảy bất thường",
    AIRSPACE_CHANGE: "Vùng cấm thay đổi", BAD_TUNING: "Dao động do hiệu chỉnh", WEAK_MOTOR: "Động cơ yếu"
  };

  function renderCareOutput(req, sk, out) {
    const check = req.safety?.check;
    const blocked = req.status === "REJECTED" || req.safety?.status === "REJECTED";
    const label = code => Object.hasOwn(CARE_LABELS, code) ? CARE_LABELS[code] : code;
    const row = (title, value) => h("div", { className: "kv-item" }, [
      h("div", { className: "kv-label" }, title), h("div", { className: "kv-val" }, value)
    ]);
    const list = (title, items) => items?.length ? row(title, items.map(label).join(" · ")) : null;
    const decision = out.decision || out.verdict || out.label;
    const nodes = [
      h("div", { className: "sub-section-head" }, [
        h("span", { className: "sub-title" }, skillTitle(sk)),
        h("span", { className: blocked ? "chip chip-danger" : "chip chip-muted" },
          blocked ? "Đã chặn kết quả" : "Chỉ mô phỏng")
      ]),
      row(blocked ? "AI trả lời (đã chặn)" : "Nhận định của AI", label(decision)),
      out.repair_used ? row("AI đã thử sửa một lần", "Ban đầu · " +
        label(out.output_first.decision || out.output_first.verdict || out.output_first.label)) : null
    ];
    if (sk === "log_review") {
      if (isNum(out.time_s)) nodes.push(row("Thời điểm bắt đầu", `${out.time_s} giây`));
      nodes.push(row("Bằng chứng trong nhật ký", out.evidence));
    } else if (sk === "prearm") {
      nodes.push(list("Thông báo của AI", out.messages), list("AI đề nghị", out.actions),
        list("Các mục đang tắt", Object.keys(req.input.arm).filter(k => req.input.arm[k] === false)));
    } else if (sk === "param_audit") {
      nodes.push(list("AI · Ngoài phạm vi", out.out_of_range), list("AI · Quy tắc bị vi phạm", out.broken_rules));
    } else {
      nodes.push(row("Yêu cầu thiết lập", req.input.wishes));
      for (const change of out.changes) {
        nodes.push(row(change.name, `${req.input.values[change.name] ?? "?"} → ${change.value}`));
      }
      if (!out.changes.length) nodes.push(row("Thay đổi đề xuất", "Không có"));
      nodes.push(h("p", { className: "muted-text" }, "Chưa ghi thay đổi nào vào cấu hình."));
    }
    if (check) {
      nodes.push(row(sk === "prearm" ? "Đối chiếu bảng nguyên nhân" : "Đối chiếu quy tắc của bộ điều khiển",
        label(check.decision || check.verdict)), list("Thông báo đối chiếu", check.messages),
        list("Việc cần làm", check.actions), list("Lỗi dữ liệu", check.errors));
      for (const issue of check.issues || []) nodes.push(row(issue.params.join(", "), issue.message));
    }
    return h("div", { className: "drawer-section care-result" }, nodes);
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

    const sk = req.routed_skill || req.skill;
    const meta = findSkillMeta(sk);
    const renderer = meta?.ui?.renderer || null;

    if (sk === "open" || req.verdict === "UNVERIFIED") {
      return renderOpenOutput(req, out);
    }

    if (["prearm", "param_audit", "param_setup", "log_review"].includes(sk)) {
      return renderCareOutput(req, sk, out);
    }

    // Charge / delivery map skill (renderer == "map" with stations/uav/charge fields)
    if (sk === "charge" || (renderer === "map" && (req.input?.stations || out.report?.telemetry || out.decision === "GO_TO_STATION" || out.decision === "LAND_NOW"))) {
      return renderChargeOutput(req, out);
    }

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
    stopTwinReplay();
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

    const nodes = [];

    if (req.routed_skill) {
      nodes.push(h("div", { className: "info-banner" }, [
        h("span", { className: "chip chip-routed" }, `AI định tuyến → ${skillTitle(req.routed_skill)} (${req.routed_skill})`),
        req.route_reason ? h("span", null, req.route_reason) : null
      ]));
    }

    nodes.push(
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
          h("div", { className: "card-title-group" }, [
            isUnverifiedRequest(req) ? h("span", { className: "badge-unverified" }, "CHƯA KIỂM CHỨNG") : null,
            h("span", { className: `chip ${safeMeta.cls}` }, safeMeta.label)
          ])
        ]),
        h("div", { className: "muted-text" }, req.safety?.detail || "Không có ghi chú an toàn")
      ])
    );

    if (req.flight_task_id) {
      const fid = req.flight_task_id;
      const isLast = state.data?.last_flight?.task_id === fid;
      nodes.push(h("div", { className: "flight-link-bar" }, [
        h("div", null, [
          h("div", { className: "sub-title" }, "Chuyến bay AeroForge Core liên kết"),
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
                if ($("task-json-input")) {
                  $("task-json-input").value = JSON.stringify({ flight_task_id: fid }, null, 2);
                  validateTaskJsonEditor();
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
      () => renderDomainsTab(norm),
      () => renderProposalsList(),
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

  async function fetchOptionalJson(url) {
    try {
      const res = await fetch(url, { cache: "no-store" });
      if (!res.ok) return null;
      return await res.json();
    } catch (_) {
      return null;
    }
  }

  async function poll() {
    try {
      const [snapRes, skillsJson, propsJson] = await Promise.all([
        fetch(SNAPSHOT_URL, { cache: "no-store" }),
        fetchOptionalJson(SKILLS_URL),
        fetchOptionalJson(PROPOSALS_URL)
      ]);
      if (!snapRes.ok) throw new Error(`HTTP ${snapRes.status}`);
      const json = await snapRes.json();
      if (Array.isArray(skillsJson?.skills)) state.skillsCatalog = skillsJson.skills;
      if (Array.isArray(propsJson?.proposals)) state.proposalsApi = propsJson.proposals;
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
    applyRoute(parseRouteFromHash());
    window.addEventListener("hashchange", () => applyRoute(parseRouteFromHash()));
    document.querySelector(".top-nav").addEventListener("keydown", event => {
      const index = ROUTES.indexOf(event.target.dataset.route);
      if (index < 0) return;
      const next = {
        ArrowLeft: (index + ROUTES.length - 1) % ROUTES.length,
        ArrowRight: (index + 1) % ROUTES.length,
        Home: 0, End: ROUTES.length - 1, " ": index
      }[event.key];
      if (next == null) return;
      event.preventDefault();
      const tab = $(`tab-${ROUTES[next]}`);
      tab.focus();
      tab.click();
    });

    const savedTok = readToken();
    for (const id of ["api-token", "proposal-api-token", "cfg-token", "mb-token"]) {
      const el = $(id);
      if (el) {
        el.value = savedTok;
        el.addEventListener("input", () => syncTokenInputs(el.value.trim(), id));
      }
    }

    if (isMock) {
      if ($("submit-mode-hint")) $("submit-mode-hint").textContent = "Chế độ mẫu (?mock=1): mô phỏng cục bộ (~3 giây)";
      if ($("token-hint")) $("token-hint").textContent = "Chế độ mẫu không cần mã truy cập thật (chỉ lưu sessionStorage).";
      if ($("proposal-mode-hint")) $("proposal-mode-hint").textContent = "Chế độ mẫu (?mock=1): lưu đề xuất cục bộ";
      if ($("proposal-token-hint")) $("proposal-token-hint").textContent = "Chế độ mẫu không cần mã truy cập thật.";
    }

    renderSkillPicker();
    applySelectedSkillForm(state.selectedSkill);
    renderProposalExamplesInputs();

    $("task-text")?.addEventListener("input", () => updateCharCount("task-text", "task-text-count", MAX_TEXT_LEN));
    $("task-json-input")?.addEventListener("input", () => validateTaskJsonEditor());
    $("task-json-format")?.addEventListener("click", () => {
      const res = parseTaskJson();
      if (res.ok && $("task-json-input")) {
        $("task-json-input").value = JSON.stringify(res.value, null, 2);
        validateTaskJsonEditor();
      } else if (!res.ok) {
        showFormAlert(res.error, "error");
      }
    });
    $("task-json-reset")?.addEventListener("click", () => {
      const ex = (state.selectedSkill === "auto" || state.selectedSkill === "open") ? {} : manifestExampleFor(state.selectedSkill);
      if ($("task-json-input")) $("task-json-input").value = JSON.stringify(ex, null, 2);
      validateTaskJsonEditor();
    });

    $("diag-use-flight-btn")?.addEventListener("click", () => {
      const fid = ($("diag-flight-select")?.value || "").trim();
      if (!fid) return;
      if ($("task-json-input")) $("task-json-input").value = JSON.stringify({ flight_task_id: fid }, null, 2);
      if ($("task-text") && !$("task-text").value.trim()) $("task-text").value = `Chẩn đoán chuyến bay #${fid}`;
      updateCharCount("task-text", "task-text-count", MAX_TEXT_LEN);
      validateTaskJsonEditor();
    });

    $("task-form")?.addEventListener("submit", handleFormSubmit);
    $("task-reset-btn")?.addEventListener("click", () => {
      showFormAlert(null);
      if ($("task-text")) $("task-text").value = "";
      if ($("plan-fly")) $("plan-fly").checked = false;
      applySelectedSkillForm(state.selectedSkill);
    });

    // Proposals form & filters
    $("proposal-description")?.addEventListener("input", () => updateCharCount("proposal-description", "proposal-desc-count", 2000));
    $("proposal-add-example")?.addEventListener("click", () => {
      if (state.proposalExamples.length >= 3) return;
      state.proposalExamples.push("");
      renderProposalExamplesInputs();
    });
    $("proposal-form")?.addEventListener("submit", handleProposalSubmit);
    $("proposal-reset-btn")?.addEventListener("click", () => resetProposalForm(true));

    for (const key of ["all", "human", "gap"]) {
      $(`prop-filter-${key}`)?.addEventListener("click", () => {
        state.proposalFilter = key;
        renderProposalsList();
      });
    }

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
