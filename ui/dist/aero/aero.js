(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 3000;
  const isMock = new URLSearchParams(window.location.search).get("mock") === "1";
  const DATA_URL = isMock ? "mock/snapshot.json" : "/api/aero/snapshot";

  const MODE_META = {
    LEARNING: { label: "Đang tự học", cls: "mode-learning" },
    USER_TASK: { label: "Đang làm nhiệm vụ", cls: "mode-user_task" },
    EVALUATING: { label: "Đang đánh giá", cls: "mode-evaluating" },
    IDLE: { label: "Đang nghỉ", cls: "mode-idle" }
  };
  const KIND_LABELS = { self_learn: "Tự học", user_task: "Nhiệm vụ", eval: "Đánh giá", evaluation: "Đánh giá" };
  const FAMILY_FALLBACK = {
    line: "Đường thẳng", out_and_back: "Đi và về", l_shape: "Hình chữ L", square: "Hình vuông",
    rectangle: "Hình chữ nhật", triangle: "Tam giác", zigzag: "Zigzag", unsafe: "Mục tiêu nguy hiểm"
  };
  const LESSON_STATUS = {
    VALIDATED: "Đã kiểm chứng", CANDIDATE: "Ứng viên", REJECTED: "Bị loại", STALE: "Hết hạn", REVOKED: "Đã thu hồi"
  };
  const EVENT_TYPES = { stage: "Bước xử lý", verdict: "Kiểm chứng", grade: "Chấm điểm", lesson: "Bài học", guard: "An toàn", system: "Hệ thống" };
  const CHECK_LABELS = { takeoff: "Cất cánh", return_to_launch: "Quay về điểm gốc", landed_and_disarmed: "Hạ cánh & tắt động cơ", geofence: "Hàng rào an toàn" };
  const CONDITION_LABELS = { baseline: "Baseline (không bài học)", lessons: "Có bài học đã kiểm chứng" };
  const LEVEL_COLORS = { L4: "#4ade80", L3: "#38bdf8", L2: "#2dd4bf", L1: "#fbbf24", L0: "#64748b" };

  const state = { data: null, lastFetchedAt: null, generatedMs: null, fp: Object.create(null) };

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
        } else el.setAttribute(k, v === true ? "" : String(v));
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
        else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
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

  /* ---------- FORMATTERS & TIME UTILITIES ---------- */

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

  function buildFamilyMap(skills) {
    const map = Object.assign(Object.create(null), FAMILY_FALLBACK);
    if (Array.isArray(skills)) for (const s of skills) if (s?.family && s?.label) map[s.family] = s.label;
    return map;
  }

  const familyLabel = (code, map) => (!code ? "—" : (map && map[code]) || FAMILY_FALLBACK[code] || code);
  const levelColor = (code) => LEVEL_COLORS[code] || LEVEL_COLORS.L0;

  function checkLabel(name) {
    if (!name) return "—";
    if (CHECK_LABELS[name]) return CHECK_LABELS[name];
    const wp = /^waypoint_(\d+)$/i.exec(name);
    return wp ? `Waypoint ${wp[1]}` : name.replace(/_/g, " ");
  }

  /* ---------- 1. HEADER ---------- */

  function renderHeader(data) {
    const mode = data?.activity?.mode;
    const meta = MODE_META[mode] || { label: mode || "—", cls: "mode-idle" };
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
  }

  /* ---------- 2. ACTIVITY HERO & 8-STAGE PIPELINE ---------- */

  function renderActivity(activity, famMap) {
    if (!changed("activity", activity)) return;

    if ($("activity-goal")) $("activity-goal").textContent = activity?.goal || "Chưa có mục tiêu đang chạy";
    setOptionalChip("activity-family", activity?.family ? familyLabel(activity.family, famMap) : null);
    setOptionalChip("activity-kind", activity?.kind ? (KIND_LABELS[activity.kind] || activity.kind) : null);
    setOptionalChip("activity-task", activity?.task_id ? `#${activity.task_id}` : null);

    const stages = Array.isArray(activity?.stages) ? activity.stages : [];
    const metaEl = $("activity-stage-meta");
    if (metaEl) {
      const activeIdx = stages.findIndex((s) => s?.status === "active");
      if (activeIdx >= 0) {
        const st = stages[activeIdx];
        metaEl.textContent = `Bước ${activeIdx + 1}/${stages.length} · ${st.label || st.id || "—"}`;
      } else if (stages.length) {
        metaEl.textContent = `${stages.filter((s) => s?.status === "done").length}/${stages.length} bước hoàn tất`;
      } else metaEl.textContent = "";
    }

    const host = $("pipeline-track");
    if (!stages.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có dữ liệu tiến trình"));
      return;
    }

    const nowMs = getRefNow();
    replaceContent(host, stages.map((st, idx) => {
      const cls = ["done", "active", "failed", "pending"].includes(st?.status) ? st.status : "pending";
      const iconText = cls === "done" ? "✓" : cls === "failed" ? "✗" : String(idx + 1);
      const startedIso = cls === "active" ? (activity?.stage_started_at || st?.at) : null;
      const startedMs = parseTs(startedIso);
      const labelKids = [st?.label || st?.id || "—"];
      if (cls === "active" && startedMs != null) {
        labelKids.push(h("span", { className: "pipe-elapsed mono js-elapsed", dataset: { ts: startedIso } }, fmtElapsed(nowMs - startedMs)));
      }
      return h("div", { className: `pipe-node pipe-${cls}` }, [
        h("div", { className: "pipe-circle mono", "aria-hidden": "true" }, iconText),
        h("div", { className: "pipe-body" }, [
          h("div", { className: "pipe-label" }, labelKids),
          h("div", { className: "pipe-detail" }, st?.detail || "—")
        ])
      ]);
    }));
  }

  /* ---------- 3. LAST FLIGHT (MAP, ALTITUDE, CHECKS) ---------- */

  function renderLastFlight(flight) {
    if (!changed("last_flight", flight)) return;

    if ($("flight-goal")) $("flight-goal").textContent = flight?.goal || "Chưa có dữ liệu chuyến bay";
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

    renderFlightMap($("flight-map"), flight);
    renderAltChart($("flight-alt-chart"), flight);
    renderChecks($("flight-checks"), flight?.checks);
  }

  function niceStep(span) {
    for (const s of [1, 2, 5, 10, 20, 25, 50, 100, 200]) if (s >= span / 4.5) return s;
    return 200;
  }

  function renderFlightMap(host, flight) {
    const refPts = Array.isArray(flight?.reference) ? flight.reference.filter((p) => p && isNum(p.north) && isNum(p.east)) : [];
    const trkPts = Array.isArray(flight?.track) ? flight.track.filter((p) => p && isNum(p.north) && isNum(p.east)) : [];
    if (!refPts.length && !trkPts.length) {
      replaceContent(host, h("div", { className: "empty-state" }, "Chưa có dữ liệu quỹ đạo bay"));
      return;
    }

    const W = 540, H = 300, padL = 40, padR = 18, padT = 20, padB = 28;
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

    // Metre grid + tick labels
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

    // Reference path (dashed) + waypoints
    if (refPts.length) {
      const ptsStr = refPts.map((p) => `${toX(p.east).toFixed(1)},${toY(p.north).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: "#fbbf24", "stroke-width": "1.7", "stroke-dasharray": "6 4", "stroke-opacity": "0.85" }));
      refPts.forEach((p, idx) => {
        if (idx === 0 || (idx === refPts.length - 1 && Math.hypot(p.north, p.east) < 0.2)) return;
        svg.appendChild(svgEl("circle", { cx: toX(p.east).toFixed(1), cy: toY(p.north).toFixed(1), r: "3.5", fill: "#0b162c", stroke: "#fbbf24", "stroke-width": "1.6" }));
      });
    }

    // Actual track (solid gradient + soft glow)
    if (trkPts.length > 1) {
      const ptsStr = trkPts.map((p) => `${toX(p.east).toFixed(1)},${toY(p.north).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: "#38bdf8", "stroke-width": "6", "stroke-opacity": "0.18", "stroke-linecap": "round", "stroke-linejoin": "round" }));
      svg.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: "url(#aeroTrackGrad)", "stroke-width": "2.6", "stroke-linecap": "round", "stroke-linejoin": "round" }));
    }

    // Home marker
    const hx = toX(0).toFixed(1), hy = toY(0).toFixed(1);
    svg.appendChild(svgEl("g", null, [
      svgEl("circle", { cx: hx, cy: hy, r: "8", fill: "#061124", stroke: "#f8fafc", "stroke-width": "1.8" }),
      svgEl("text", { x: hx, y: (Number(hy) + 3.5).toFixed(1), "text-anchor": "middle", fill: "#f8fafc", "font-size": "9.5", "font-weight": "700", className: "mono" }, "H")
    ]));

    // Drone icon at last track point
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

    // North compass
    svg.appendChild(svgEl("g", { transform: `translate(${W - 44} 28)` }, [
      svgEl("circle", { cx: "0", cy: "0", r: "14", fill: "rgba(6,13,27,0.8)", stroke: "rgba(56,189,248,0.28)", "stroke-width": "1" }),
      svgEl("polygon", { points: "0,-9 3.5,-1 0,-3 -3.5,-1", fill: "#38bdf8" }),
      svgEl("text", { x: "0", y: "8", "text-anchor": "middle", fill: "#94a3b8", "font-size": "8.5", "font-weight": "700", className: "mono" }, "N")
    ]));

    // Metric scale bar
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

    const W = 540, H = 118, padL = 38, padR = 16, padT = 14, padB = 22;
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
    svg.appendChild(svgEl("polyline", { points: linePts.join(" "), fill: "none", stroke: "#38bdf8", "stroke-width": "2", "stroke-linejoin": "round" }));

    if (takeoff != null) {
      const ty = toY(takeoff).toFixed(1);
      svg.appendChild(svgEl("line", { x1: padL, y1: ty, x2: W - padR, y2: ty, stroke: "#fbbf24", "stroke-width": "1.3", "stroke-dasharray": "5 4" }));
      svg.appendChild(svgEl("text", { x: W - padR - 4, y: (Number(ty) - 4).toFixed(1), "text-anchor": "end", fill: "#fbbf24", "font-size": "9.5", className: "mono" }, `Cất cánh ${takeoff} m`));
    }

    [tMin, (tMin + tMax) / 2, tMax].forEach((t, i) => {
      svg.appendChild(svgEl("text", { x: toX(t).toFixed(1), y: H - 6, "text-anchor": i === 0 ? "start" : i === 2 ? "end" : "middle", fill: "#64748b", "font-size": "9.5", className: "mono" }, `${Math.round(t)}s`));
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
      return h("div", { className: `check-item ${ok ? "check-ok" : "check-fail"}` }, [
        h("div", { className: "check-left" }, [
          h("span", { className: "check-mark", "aria-hidden": "true" }, ok ? "✓" : "✗"),
          h("span", { className: "check-name", title: c?.name || "" }, checkLabel(c?.name))
        ]),
        h("span", { className: "check-detail mono", title: c?.detail || "" }, c?.detail || "—")
      ]);
    }));
  }

  /* ---------- 4. LEVEL & SKILLS ---------- */

  function renderLevel(level) {
    if (!changed("level", level)) return;

    const overall = level?.overall;
    const score = isNum(overall?.score) ? clamp01(overall.score) : null;
    const code = overall?.level || "—";
    const r = 54, circ = 2 * Math.PI * r, offset = score != null ? circ * (1 - score) : circ;
    const ringCol = levelColor(code);

    replaceContent($("level-gauge"), svgEl("svg", { viewBox: "0 0 140 140", role: "img", "aria-label": `Trình độ tổng thể ${fmtPct(score)}` }, [
      svgEl("circle", { cx: "70", cy: "70", r: String(r), fill: "none", stroke: "rgba(148,163,184,0.14)", "stroke-width": "10" }),
      svgEl("circle", { cx: "70", cy: "70", r: String(r), fill: "none", stroke: ringCol, "stroke-width": "10", "stroke-linecap": "round", "stroke-dasharray": circ.toFixed(2), "stroke-dashoffset": offset.toFixed(2), transform: "rotate(-90 70 70)", className: "gauge-ring-fg" }),
      svgEl("text", { x: "70", y: "64", "text-anchor": "middle", fill: "#f8fafc", "font-size": "24", "font-weight": "800", className: "mono" }, fmtPct(score)),
      svgEl("text", { x: "70", y: "83", "text-anchor": "middle", fill: ringCol, "font-size": "13", "font-weight": "800", className: "mono" }, code),
      svgEl("text", { x: "70", y: "99", "text-anchor": "middle", fill: "#94a3b8", "font-size": "11" }, overall?.label || "Chưa có dữ liệu")
    ]));

    const defs = Array.isArray(level?.definition) ? level.definition : [];
    replaceContent($("level-legend"), defs.length
      ? defs.map((d) => {
          const lv = d?.level || "L0";
          return h("div", { className: `legend-pill${d?.level === code ? " is-current" : ""}` }, [
            h("span", { className: `legend-code mono lvl-${lv}` }, lv),
            h("span", { className: "legend-label" }, d?.label || "—"),
            h("span", { className: "legend-min mono" }, isNum(d?.min) ? `≥ ${Math.round(d.min * 100)}%` : "—")
          ]);
        })
      : h("div", { className: "muted-text" }, "Chưa có thang cấp độ")
    );

    const skills = Array.isArray(level?.skills) ? level.skills : [];
    if (!skills.length) {
      replaceContent($("skill-grid"), h("div", { className: "empty-state" }, "Chưa có dữ liệu kỹ năng"));
      return;
    }

    replaceContent($("skill-grid"), skills.map((s) => {
      const lv = s?.level || "L0";
      const pass = isNum(s?.holdout_pass) ? clamp01(s.holdout_pass) : null;
      const ci = parseCi95(s?.ci95);
      const trackKids = [
        pass != null ? h("div", { className: "ci-fill", style: { width: `${(pass * 100).toFixed(1)}%` } }) : null,
        ci ? h("div", { className: "ci-whisker", style: { left: `${(ci[0] * 100).toFixed(1)}%`, width: `${Math.max(0.5, (ci[1] - ci[0]) * 100).toFixed(1)}%` } }) : null,
        pass != null ? h("div", { className: "ci-point", style: { left: `${(pass * 100).toFixed(1)}%` } }) : null
      ];
      return h("div", { className: "skill-card" }, [
        h("div", { className: "skill-top" }, [
          h("span", { className: "skill-name" }, s?.label || s?.family || "—"),
          h("span", { className: `lvl-badge mono lvl-${lv}` }, lv)
        ]),
        h("div", { className: "skill-mid" }, [
          h("div", null, [
            h("div", { className: "skill-pct mono" }, fmtPct(pass)),
            h("div", { className: "skill-ep mono" }, isNum(s?.train_episodes) ? `${s.train_episodes} lượt học` : "— lượt học")
          ]),
          h("div", { className: "spark-host" }, buildSparkline(s?.trend, levelColor(lv)))
        ]),
        h("div", { className: "ci-track" }, trackKids),
        h("div", { className: "ci-caption mono" }, [
          h("span", null, ci ? `KTC 95%: ${Math.round(ci[0] * 100)}–${Math.round(ci[1] * 100)}%` : "KTC 95%: —"),
          h("span", null, "0–100%")
        ])
      ]);
    }));
  }

  function buildSparkline(trend, color) {
    const vals = Array.isArray(trend) ? trend.filter(isNum).map(clamp01) : [];
    const W = 88, H = 28, pad = 3;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" });
    if (!vals.length) return svg;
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

  /* ---------- 5. LEARNING & LESSONS ---------- */

  function renderLearning(learning, famMap) {
    if (!changed("learning", learning)) return;

    const today = learning?.episodes_today, budget = learning?.budget_today, total = learning?.episodes_total;
    if ($("learning-budget")) {
      const parts = [];
      if (isNum(today) && isNum(budget)) parts.push(`Hôm nay: ${today}/${budget} lượt`);
      else if (isNum(today)) parts.push(`Hôm nay: ${today} lượt`);
      if (isNum(total)) parts.push(`Tổng: ${total} lượt`);
      $("learning-budget").textContent = parts.length ? parts.join(" · ") : "—";
    }
    if ($("learning-progress-fill")) {
      const pct = isNum(today) && isNum(budget) && budget > 0 ? clamp01(today / budget) * 100 : 0;
      $("learning-progress-fill").style.width = `${pct.toFixed(1)}%`;
    }

    const counts = learning?.lessons && typeof learning.lessons === "object" ? learning.lessons : null;
    if (!counts) {
      replaceContent($("lesson-counters"), h("div", { className: "empty-state" }, "Chưa có thống kê bài học"));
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
      replaceContent($("lesson-timeline"), h("div", { className: "empty-state" }, "Chưa có bài học gần đây"));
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

  /* ---------- 6. RESEARCH RESULTS ---------- */

  function renderResearch(research) {
    if (!changed("research", research)) return;

    const labels = research?.metric_labels && typeof research.metric_labels === "object" ? research.metric_labels : {};
    const exps = Array.isArray(research?.experiments) ? research.experiments : [];
    replaceContent($("research-experiments"), exps.length
      ? exps.map((exp) => {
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
        })
      : h("div", { className: "empty-state" }, "Chưa có thí nghiệm nào")
    );

    const comps = Array.isArray(research?.comparisons) ? research.comparisons : [];
    if (!comps.length) {
      replaceContent($("research-comparisons"), h("div", { className: "empty-state" }, "Chưa có bảng so sánh đối chứng"));
      return;
    }

    replaceContent($("research-comparisons"), h("table", { className: "data-table" }, [
      h("thead", null, h("tr", null, ["Cặp thí nghiệm", "Chỉ số", "Chênh lệch", "McNemar p"].map((t) => h("th", null, t)))),
      h("tbody", null, comps.map((c) => {
        const d = c?.delta, pVal = c?.mcnemar_p;
        const dCls = !isNum(d) ? "gain-zero" : d > 0 ? "gain-pos" : d < 0 ? "gain-neg" : "gain-zero";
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

  /* ---------- 7. SYSTEM RESOURCES ---------- */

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
          const lbl = ok ? "Hoạt động" : warn ? "Đang khởi động" : st === "inactive" || st === "stopped" ? "Tạm dừng" : st ? "Lỗi" : "—";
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

  /* ---------- 8. RECENT EVENTS & 10. FOOTER ---------- */

  function renderEvents(events) {
    if (!changed("events", events)) return;
    const list = Array.isArray(events) ? events : [];
    if ($("events-count")) $("events-count").textContent = String(list.length);
    if (!list.length) {
      replaceContent($("events-feed"), h("div", { className: "empty-state" }, "Chưa có sự kiện nào"));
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

  function renderFooter(data) {
    if ($("footer-generated")) $("footer-generated").textContent = fmtFullTs(data?.generated_at);
    if ($("footer-source")) {
      $("footer-source").textContent = (isMock ? "Chế độ dữ liệu mẫu (?mock=1)" : "Nguồn trực tiếp") + (data?.schema ? ` · ${data.schema}` : "");
    }
  }

  /* ---------- ORCHESTRATION, TICKER & POLLING ---------- */

  function renderAll(data) {
    const safe = data && typeof data === "object" ? data : {};
    const famMap = buildFamilyMap(safe.level?.skills);
    const fns = [
      () => renderHeader(safe), () => renderActivity(safe.activity, famMap), () => renderLastFlight(safe.last_flight),
      () => renderLevel(safe.level), () => renderLearning(safe.learning, famMap), () => renderResearch(safe.research),
      () => renderSystem(safe.system), () => renderEvents(safe.recent_events), () => renderFooter(safe)
    ];
    for (const fn of fns) {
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
      const res = await fetch(DATA_URL, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      state.data = json;
      state.lastFetchedAt = Date.now();
      state.generatedMs = parseTs(json?.generated_at);
      setDisconnected(false);
      renderAll(json);
      tickLiveTimes();
    } catch (_) {
      setDisconnected(true);
    } finally {
      window.setTimeout(poll, POLL_MS);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    tickLiveTimes();
    window.setInterval(tickLiveTimes, 1000);
    poll();
  });
})();
