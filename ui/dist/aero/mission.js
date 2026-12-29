"use strict";

window.openMission = function ({ $, h, svgEl, isMock, buildWaypointSvg, renderAltChart, pipeNode, fmtFullTs }) {
  if (window.showMission) return window.showMission();
  const el = id => $("mb-" + id);
  const list = value => Array.isArray(value) ? value.filter(Boolean) : [];
  const button = (label, click, attrs = {}) => h("button", { type: "button", ...attrs, on: { click } }, label);
  const line = (text, className = "") => h("p", { className }, text);
  const url = "/api/aero/requests";
  const defaults = { battery_pct: 100, sats: 12, wind_mps: 0, gust_mps: 0 };
  const status = { QUEUED: "Đang chờ", RUNNING: "Đang thực hiện", DONE: "Đã hoàn tất",
    REJECTED: "Từ chối bay", FAILED: "Đã dừng" };
  const people = { AI: "AI", core: "Bộ điều khiển bay", rule: "Quy tắc", "AI+rule": "AI và quy tắc" };
  const stages = [
    ["Kiểm tra giới hạn bay", "rule"], ["Hiểu yêu cầu", "AI"], ["Vạch đường bay", "AI"],
    ["Kiểm tra trước khi bay", "AI+rule"], ["Cho phép cất cánh", "rule"], ["Bay mô phỏng", "core"],
    ["Xử lý tình huống", "core"], ["Đọc nhật ký máy bay", "AI"], ["Viết báo cáo", "AI"]
  ];
  const faults = { NOMINAL: "Bay bình thường", GPS_LOSS: "Mất tín hiệu định vị",
    GPS_GLITCH: "Vị trí nhảy bất thường", LINK_LOSS: "Mất liên lạc", BATTERY_DROP: "Pin sụt đột ngột",
    NEW_ZONE: "Xuất hiện vùng cấm mới", AIRSPACE_CHANGE: "Thay đổi vùng bay" };
  const translated = text => String(text || "").replace(/\b[A-Z_]{3,}\b/g, code =>
    faults[code] || orders[code] || ({ PASS: "đạt", FAIL: "chưa đạt", GO: "được bay",
      NO_GO: "không được bay", NOMINAL: "bay bình thường" })[code] || code);
  const orders = { START: "Cất cánh", ARM: "Bật động cơ", UPLOAD_MISSION: "Gửi đường bay",
    SET_ZONES: "Cập nhật vùng cấm", HOLD: "Giữ vị trí", RTL: "Quay về", LAND: "Hạ cánh", REROUTE: "Đổi đường bay" };
  const fmt = n => Number.isFinite(n) ? n.toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : "—";
  let zones = [], projection, drag, version = 0, timer, frame, resultKey;

  for (const text of [
    "Bay ra 60 m phía bắc, tránh vùng cấm rồi quay về.",
    "Bay hình vuông cạnh 50 m, đi về phía bắc trước, rẽ trái.",
    "Bay 80 m về phía đông ở độ cao 15 m rồi về nhà.",
    "Bay hình chữ nhật 80 m × 40 m về phía nam, rẽ phải.",
    "Bay 40 m về phía tây với tốc độ 3 m/s rồi quay về."
  ]) el("examples").append(button(text, () => { el("text").value = text; el("text").focus(); }));

  function draw() {
    el("count").textContent = zones.length + "/8";
    el("add").disabled = zones.length >= 8;
    el("map").replaceChildren(buildWaypointSvg({ zones, width: 420, height: 210, extent: 70,
      ariaLabel: "Bản đồ vùng cấm theo mét, phía bắc ở trên", overlay: view => { projection = view; } }));
  }
  function coordinates() {
    el("zones").replaceChildren(...zones.map((zone, i) => {
      const field = (name, label, min, max) => h("label", {}, [label, h("input", {
        type: "number", step: "any", min, max, required: true, value: zone[name],
        on: { input: e => {
          if (e.target.validity.valid) { zone[name] = e.target.valueAsNumber; draw(); }
        } }
      })]);
      return h("div", { className: "mb-zone", role: "group", "aria-label": "Vùng " + (i + 1) }, [
        h("b", {}, String(i + 1)), field("north_m", "Bắc (m)", -1000, 1000),
        field("east_m", "Đông (m)", -1000, 1000), field("radius_m", "Bán kính (m)", 0.01, 500),
        button("Xóa", () => { zones.splice(i, 1); coordinates(); el("add").focus(); },
          { "aria-label": "Xóa vùng " + (i + 1) })
      ]);
    }));
    draw();
  }
  function add(point) {
    if (zones.length >= 8) return;
    zones.push({ ...point, radius_m: 10 });
    coordinates();
  }
  el("add").onclick = () => {
    add({ north_m: 30, east_m: 0 });
    el("zones").lastChild.querySelector("input").focus();
  };
  const map = el("map");
  function position(e, view) {
    const pt = new DOMPoint(e.clientX, e.clientY).matrixTransform(projection.svg.getScreenCTM().inverse());
    const metres = px => Math.max(-1000, Math.min(1000, Math.round(px / view.scale)));
    return { north_m: metres(view.toY(0) - pt.y), east_m: metres(pt.x - view.toX(0)) };
  }
  map.onpointerdown = e => {
    if (e.button !== 0 || !e.isPrimary) return;
    const point = position(e, projection);
    const zone = zones.findLast(z => Math.hypot(z.north_m - point.north_m, z.east_m - point.east_m)
      <= Math.max(z.radius_m, 10 / projection.scale));
    if (!zone) return add(point);
    drag = { zone, view: projection };
    map.setPointerCapture(e.pointerId);
  };
  map.onpointermove = e => {
    if (!drag || !map.hasPointerCapture(e.pointerId)) return;
    Object.assign(drag.zone, position(e, drag.view));
    coordinates();
  };
  map.onlostpointercapture = () => { drag = null; };

  function steps(data) {
    const saved = list(data.output?.steps);
    const ended = ["REJECTED", "FAILED", "DONE"].includes(data.status);
    const active = saved.find(s => s.state === "running");
    el("progress").textContent = active ? "Bước " + active.number + " / 9" : "";
    el("steps").replaceChildren(...stages.map(([title, owner], i) => {
      const s = saved.find(step => step.number === i + 1) || {};
      const cls = { running: "active", done: "done", refused: "failed", failed: "failed" }[s.state] ||
        (ended ? "skipped" : "pending");
      const detail = [cls === "skipped" ? "Không thực hiện" : s.sentence || "Chờ đến lượt."];
      if (s.repaired) detail.push(h("strong", {}, " AI đã sửa câu trả lời một lần theo quy tắc."));
      if ("second" in s) detail.push(h("strong", {}, s.second?.decision ?
        " AI kiểm tra lại độc lập lần hai và kết luận " + translated(s.second.decision) + "." :
        " Lần kiểm tra độc lập thứ hai không có kết quả hợp lệ."));
      if (s.replaced) detail.push(h("strong", {}, s.first?.decision === "GO" ?
        " Quy tắc đã thay quyết định cho bay của AI." : " Quy tắc đã thay quyết định của AI."));
      const who = s.who || owner;
      const label = [s.title || title, h("span", { className: "mb-who", dataset: { who } }, people[who] || "—")];
      if (cls === "active") label.push(h("span", { className: "mb-duration js-elapsed",
        dataset: { ts: s.started_at } }, "Đang làm"));
      else if (Number.isFinite(s.seconds) && cls !== "pending" && cls !== "skipped")
        label.push(h("span", { className: "mb-duration" }, s.seconds < .1 ? "< 0,1 s" : fmt(s.seconds) + " s"));
      return pipeNode(cls, i + 1, label, detail);
    }));
  }

  function replay(output, site) {
    const track = list(output.track).filter(p => [p.t, p.north, p.east, p.rel_alt].every(Number.isFinite));
    if (track.length < 2) return;
    const end = track.at(-1).t, event = output.incident;
    const commands = list(output.commands).filter(c => Number.isFinite(c.t));
    const chart = h("div", { className: "mb-plot" });
    const readout = h("output", { className: "mb-readout mono" });
    const slider = h("input", { type: "range", min: 0, max: end, step: .1, "aria-label": "Thời gian bay" });
    const speed = h("select", { "aria-label": "Tốc độ phát" },
      [1, 5, 20].map(rate => h("option", { value: rate }, rate + "×")));
    const marker = svgEl("circle", { r: 6, className: "mb-drone" });
    const cursor = svgEl("line", { className: "mb-cursor" });
    const path = svgEl("polyline", { fill: "none", className: "mb-path" });
    let view, timeX, playing = false, lastTick, t = end;
    function sample(time) {
      const i = track.findIndex(p => p.t >= time);
      if (i < 1) return i < 0 ? track.at(-1) : track[0];
      const a = track[i - 1], b = track[i], f = (time - a.t) / (b.t - a.t);
      const lerp = k => a[k] + f * (b[k] - a[k]);
      return { north: lerp("north"), east: lerp("east"), rel_alt: lerp("rel_alt"), battery: lerp("battery") };
    }
    const point = p => [view.toX(p.east), view.toY(p.north)];
    const flightMap = buildWaypointSvg({ track, waypoints: output.route?.waypoints,
      zones: [...list(site.zones), ...(event?.zone ? [event.zone] : [])], width: 420, height: 265,
      ariaLabel: "Đường dự kiến, đường đã bay và vùng cấm", overlay: v => {
        view = v;
        v.svg.append(path);
        if (Number.isFinite(event?.second)) {
          const [cx, cy] = point(sample(event.second));
          v.svg.append(svgEl("circle", { cx, cy, r: 10, className: "mb-event" }),
            svgEl("text", { x: cx, y: cy + 4, "text-anchor": "middle", fill: "white" }, "!"));
        }
        v.svg.append(marker);
      } });
    renderAltChart(chart, { track }, ({ svg, toX, top, bottom, right }) => {
      timeX = toX;
      svg.setAttribute("aria-label", "Độ cao, pin và lệnh từ mặt đất theo thời gian");
      const series = track.filter(p => Number.isFinite(p.battery));
      const y = pct => bottom - (bottom - top) * pct / 100;
      for (const pct of [0, 50, 100]) svg.append(svgEl("text", {
        x: right + 4, y: y(pct) + 3, className: "mb-pct" }, pct + "%"));
      svg.append(svgEl("polyline", { className: "mb-charge", fill: "none",
        points: series.map(p => [toX(p.t), y(p.battery)].join(",")).join(" ") }));
      commands.forEach((c, i) => svg.append(svgEl("circle", {
        cx: toX(c.t), cy: bottom - 5 - 9 * (i % 5), r: 3.8, className: "mb-command" },
      svgEl("title", {}, orders[c.command] || "Lệnh từ mặt đất"))));
      cursor.setAttribute("y1", top);
      cursor.setAttribute("y2", bottom);
      svg.append(cursor);
    });
    function seek(time) {
      t = Math.min(end, Math.max(0, time));
      slider.value = t;
      const p = sample(t), [x, y] = point(p);
      marker.setAttribute("cx", x);
      marker.setAttribute("cy", y);
      path.setAttribute("points", [...track.filter(r => r.t < t), p].map(point).join(" "));
      cursor.setAttribute("x1", timeX(t));
      cursor.setAttribute("x2", timeX(t));
      readout.textContent = fmt(t) + " / " + fmt(end) + " s  ·  Cao " + fmt(p.rel_alt) + " m  ·  Pin " + fmt(p.battery) + "%";
    }
    function pause() {
      cancelAnimationFrame(frame);
      playing = false;
      play.textContent = "Phát";
    }
    function tick(now) {
      seek(t + (now - lastTick) * Number(speed.value) / 1000);
      lastTick = now;
      if (t >= end) pause();
      else frame = requestAnimationFrame(tick);
    }
    const play = button("Phát", () => {
      if (playing) return pause();
      if (t >= end) seek(0);
      playing = true;
      play.textContent = "Dừng";
      lastTick = performance.now();
      frame = requestAnimationFrame(tick);
    });
    slider.oninput = () => { pause(); seek(slider.valueAsNumber); };
    const marks = commands.map(c => button(fmt(c.t) + " s · " + (orders[c.command] || "Lệnh từ mặt đất"),
      () => { pause(); seek(c.t); }));
    if (Number.isFinite(event?.second)) marks.push(button(fmt(event.second) + " s · Sự cố",
      () => { pause(); seek(event.second); }, { className: "mb-alert" }));
    el("replay").replaceChildren(
      h("div", { className: "mb-graphs" }, [
        h("div", {}, [h("div", { className: "mb-plot" }, flightMap),
          line([h("b", {}, "┄ Dự kiến"), h("b", {}, "━ Đã bay"), h("b", {}, "○ Vùng cấm")], "mb-key")]),
        h("div", {}, [chart, line([h("b", {}, "━ Độ cao"), h("b", {}, "━ Pin"), h("b", {}, "● Lệnh")], "mb-key")])
      ]), h("div", { className: "mb-controls" }, [play, slider, speed]), readout,
      h("div", { className: "mb-marks" }, marks));
    seek(end);
  }

  function condition(name = "") {
    const labels = {
      artifact_inventory: "Đủ tệp nhật ký", freshness: "Nhật ký còn mới", landing_and_coast: "Dừng sau hạ cánh",
      ceiling: "Trần bay", zones: "Khoảng cách đến vùng cấm", geofence: "Giới hạn khu vực bay",
      max_ground_speed_mps: "Tốc độ tối đa", local_braking: "Phanh khi hạ tại chỗ",
      max_route_distance_m: "Độ lệch khỏi đường bay", return_home: "Về đúng nơi xuất phát",
      event_sequence: "Trình tự chuyến bay", min_samples: "Đủ số lần đo", telemetry_monotonic: "Thứ tự thời gian",
      telemetry_rate: "Tần suất đo", telemetry_gaps: "Khoảng trống giữa các lần đo", event_timing: "Thời điểm các thao tác",
      home_position: "Vị trí xuất phát", position_coverage: "Đủ dữ liệu vị trí", max_altitude: "Độ cao tối đa",
      takeoff: "Cất cánh", return_to_launch: "Quay về", landed_and_disarmed: "Hạ cánh và tắt động cơ"
    };
    if (name.startsWith("integrity:")) {
      const files = { "telemetry.jsonl": "Số đo", "events.jsonl": "Diễn biến", "ground_truth.json": "Dữ liệu mô phỏng",
        "aerolink.jsonl": "Liên lạc", "incident.json": "Tình huống", "vehicle_log.csv": "Nhật ký máy bay",
        "commands.csv": "Lệnh từ mặt đất" };
      return (files[name.slice(10)] || "Nhật ký") + " nguyên vẹn";
    }
    if (/^(waypoint|remaining)_\d+$/.test(name)) return "Đến điểm bay " + name.split("_")[1];
    return labels[name] || "Kiểm tra an toàn";
  }

  function results(output) {
    const host = el("result"), review = output.review, event = output.incident;
    const checks = list(output.checks);
    if (output.verdict) {
      const pass = output.verdict === "PASS";
      const count = checks.filter(c => c.ok === true).length;
      const title = (pass ? "Đạt" : "Chưa đạt") + (checks.length ? ": " + count + " trên " +
        checks.length + " điều kiện" : "");
      host.append(h("details", {}, [h("summary", { className: pass ? "mb-pass" : "mb-alert" }, title),
        h("ol", {}, checks.map(c => h("li", {}, condition(c.name) + (c.ok ? " · Đạt" : " · Chưa đạt"))))]));
    }
    if (output.landed) {
      const describe = (kind, second) => (faults[kind] || "Chưa có kết luận") +
        (kind !== "NOMINAL" && Number.isFinite(second) ? " · " + fmt(second) + " s" : "");
      host.append(h("div", { className: "mb-pair" }, [
        h("div", {}, [h("b", {}, "AI đọc nhật ký"), line(describe(review?.label, review?.time_s)),
          line(translated(review?.evidence), "muted-text")]),
        h("div", {}, [h("b", {}, "Thực tế mô phỏng"), line(describe(event === null ? "NOMINAL" : event?.kind, event?.second)),
          line(review?.correct === true ? "AI nhận định đúng" : review?.correct === false ?
            "Nhận định của AI chưa khớp" : "Chưa thể đối chiếu", review?.correct ? "mb-pass" : "mb-alert")])
      ]));
    }
    if (output.report) {
      const report = list(output.steps).find(s => s.number === 9);
      host.append(h("h3", { className: "card-title" }, report?.replaced ?
        "Báo cáo theo mẫu thay cho câu trả lời của AI" : "Báo cáo chuyến bay"), line(translated(output.report)));
    }
  }

  async function get(path) {
    const response = await fetch(path, { cache: "no-store" });
    if (!response.ok) throw Error();
    return response.json();
  }
  async function history(id, turn) {
    try {
      const data = await get("/api/aero/missions");
      if (turn !== version) return;
      const items = list(data.missions).slice(0, 10).map(item =>
        h("a", { href: "#chi-huy-bay/" + encodeURIComponent(item.request_id),
          "aria-current": item.request_id === id ? "page" : null }, [
          item.text || "Chuyến bay", h("small", {}, (status[item.status] || "—") + " · " + fmtFullTs(item.created_at))
        ]));
      el("history").replaceChildren(...(items.length ? items : ["Chưa có chuyến bay nào."]));
    } catch {
      if (turn === version) el("history").textContent = "Chưa tải được danh sách chuyến bay.";
    }
  }
  function restore(data) {
    const site = data.input?.site || {};
    el("text").value = data.text || "";
    zones = list(site.zones).map(z => ({ ...z }));
    for (const key of Object.keys(defaults)) el(key).value = site[key] ?? defaults[key];
    el("incident").value = "none";
    el("seed").value = "";
    coordinates();
  }
  async function load(id, turn, initial) {
    try {
      const data = await get(url + "/" + encodeURIComponent(id));
      if (turn !== version) return;
      if (data.skill && data.skill !== "mission") throw Error();
      if (initial) {
        restore(data);
        if (matchMedia("(max-width: 810px)").matches) el("status").focus();
      }
      el("status").textContent = status[data.status] || "Chuyến bay";
      el("goal").textContent = data.text || "";
      steps(data);
      const output = data.output || {};
      if (output.landed && !el("replay").hasChildNodes()) replay(output, data.input?.site || {});
      const key = JSON.stringify([output.verdict, output.landed, output.review, output.report]);
      if (initial || key !== resultKey) {
        resultKey = key;
        el("result").replaceChildren();
        results(output);
      }
      if (["RUNNING", "QUEUED"].includes(data.status)) {
        timer = setTimeout(() => load(id, turn, false), 1250);
      } else {
        if (data.status !== "DONE" && data.summary) el("status").textContent = data.summary;
        history(id, turn);
      }
    } catch {
      if (turn === version) el("status").replaceChildren("Chưa tải được chuyến bay. ", button("Tải lại", window.showMission));
    }
  }
  window.closeMission = () => { version++; clearTimeout(timer); cancelAnimationFrame(frame); };
  window.showMission = () => {
    window.closeMission();
    const id = location.hash.split("/")[1];
    el("error").textContent = "";
    el("new").hidden = !id;
    el("status").textContent = id ? "Đang tải chuyến bay…" : "Chỉ huy bay";
    el("goal").textContent = id ? "" : "Nhập một câu để AERO AI lập đường bay và kiểm tra an toàn trước khi cất cánh.";
    el("replay").replaceChildren();
    el("result").replaceChildren();
    steps({});
    history(id, version);
    if (id) load(id, version, true);
    else restore({});
  };
  function access(message) {
    el("access").open = true;
    el("token").focus();
    el("error").textContent = message;
  }
  el("form").addEventListener("invalid", e => {
    if (e.target.closest("details")) el("conditions").open = true;
  }, true);
  el("form").onsubmit = async e => {
    e.preventDefault();
    const token = el("token").value.trim();
    if (isMock) return el("error").textContent = "Chế độ mẫu không gửi yêu cầu bay.";
    if (!token) return access("Nhập mã truy cập để bắt đầu.");
    const site = { zones };
    for (const key of Object.keys(defaults)) site[key] = el(key).valueAsNumber;
    if (site.gust_mps < site.wind_mps) {
      el("conditions").open = true;
      el("gust_mps").focus();
      return el("error").textContent = "Gió giật không thể thấp hơn gió trung bình.";
    }
    const input = { site, practice_incident: el("incident").value };
    if (el("seed").value) input.seed = el("seed").valueAsNumber;
    el("send").disabled = true;
    const turn = version;
    try {
      const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json",
        Authorization: "Bearer " + token }, body: JSON.stringify({ skill: "mission", text: el("text").value, input }) });
      if (turn !== version) return;
      if (response.status === 401) return access("Mã truy cập không đúng.");
      if (response.status === 429) return el("error").textContent = "Hàng đợi đã đầy. Hãy thử lại sau.";
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!data.request_id) throw Error();
      location.hash = "#chi-huy-bay/" + data.request_id;
      el("status").focus();
    } catch {
      el("error").textContent = "Không gửi được yêu cầu. Hãy kiểm tra câu lệnh và điều kiện bay.";
    } finally { el("send").disabled = false; }
  };
  window.showMission();
};
