"use strict";

window.openCoreSettings = async function ({ $, h, svgEl, isMock }) {
  const el = id => $("cfg-" + id);
  const loading = el("loading");
  if (loading.hidden || loading.dataset.busy) return;
  const base = "/api/aero/core/params";
  const say = text => { el("status").textContent = text; };
  const button = (text, click, attrs = {}) => h("button", { ...attrs, on: { click } }, text);
  const token = () => el("token").value.trim();
  const reveal = id => {
    el("access").open = true;
    el(id).focus();
  };
  async function request(url, body, secure = false) {
    const headers = {};
    if (secure) {
      if (isMock) throw Error("Chế độ mẫu không gửi yêu cầu bay thử hoặc lưu bộ.");
      if (!token()) {
        reveal("token");
        throw Error("Hãy nhập mã truy cập.");
      }
      headers.Authorization = "Bearer " + token();
    }
    if (body) headers["Content-Type"] = "application/json";
    const response = await fetch(url, { headers, method: body ? "POST" : "GET", body: JSON.stringify(body) });
    if (response.status === 401) {
      reveal("token");
      throw Error("Mã truy cập không đúng.");
    }
    if (response.status === 429) throw Error("Hàng đợi đã đầy. Hãy thử lại sau.");
    if (!response.ok) throw Error("Không thể xử lý yêu cầu. Hãy kiểm tra lại bộ thông số.");
    return response.json();
  }

  let catalog;
  loading.dataset.busy = "1";
  try {
    catalog = await request(base);
    if (!catalog?.groups?.some(g => g.params?.length) || !catalog.vehicles?.length || !catalog.site) throw Error();
  } catch {
    delete loading.dataset.busy;
    loading.replaceChildren("Chưa có dữ liệu cấu hình. ", button("Tải lại", () =>
      window.openCoreSettings({ $, h, svgEl, isMock })));
    return;
  }
  const { groups, vehicles, site } = catalog;
  const entries = groups.flatMap(g => g.params);
  const byName = new Map(entries.map(p => [p.name, p]));
  const vehicle = el("vehicle"), search = el("search");
  const groupOf = p => groups.find(g => g.params.includes(p));
  let group = groups.find(g => g.id === "NAV") || groups[0];
  let changes = {}, issues = [], revision = 0, timer;
  const payload = () => ({ vehicle: vehicle.value, overrides: changes, link_loss: el("loss").checked });
  const changed = p => Object.hasOwn(changes, p.name);
  const value = p => changed(p) ? changes[p.name] : p.default;
  const format = (p, v) => {
    if (v == null) return "Chưa nhập";
    if (p.type === "bool") return v ? "Bật" : "Tắt";
    return p.choices.find(c => c.value === v)?.label_vi ?? String(v);
  };
  const describe = p => p.desc_vi.replace("định vị GPS", "GPS").replace("Hệ số P ", "Hệ số tỉ lệ (P) ")
    .replace("Hệ số I ", "Hệ số tích phân (I) ").replace("Hệ số D ", "Hệ số vi phân (D) ")
    .replace("GPS", "định vị vệ tinh (GPS)").replace("IMU", "bộ đo quán tính (IMU)");
  const unit = p => p.unit === "1" ? "" : p.unit === "satellites" ? "vệ tinh" : p.unit;
  const normalize = s => s.toLocaleLowerCase("vi").normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d");

  function jump(p) {
    choose(groupOf(p));
    $("param-" + p.name).focus();
  }
  function updateMarks() {
    const names = Object.keys(changes);
    el("count").textContent = names.length + " thay đổi";
    el("changes").replaceChildren(...names.map(name => {
      const p = byName.get(name);
      return button(describe(p) + " · " + format(p, p.default) + " → " + format(p, value(p)), () => jump(p));
    }));
    el("count").disabled = !names.length;
    if (!names.length) el("changes").hidden = true;
    el("count").setAttribute("aria-expanded", String(!el("changes").hidden));
    el("problems").replaceChildren(...issues.map(issue => {
      const params = issue.params.map(name => byName.get(name)).filter(Boolean);
      const label = issue.severity === "error" ? "Lỗi" : "Cảnh báo";
      return h("div", {}, [label + " · " + issue.msg_vi + " ",
        params.map(p => button(p.name, () => jump(p)))]);
    }));
    for (const p of entries) {
      const row = $("row-" + p.name);
      if (!row) continue;
      const problems = issues.filter(i => i.params.includes(p.name));
      row.classList.toggle("cfg-changed", changed(p));
      row.querySelector(".cfg-mark").textContent = changed(p) ? "Đã thay đổi" : "";
      row.querySelector(".cfg-issue").textContent = problems.map(i => i.msg_vi).join(" ");
      $("param-" + p.name).setAttribute("aria-invalid", String(problems.some(i => i.severity === "error")));
    }
  }

  async function check(explicit = false) {
    clearTimeout(timer);
    const at = revision;
    try {
      const report = await request(base + "/check", payload());
      if (revision !== at) return false;
      issues = [...report.errors, ...report.warnings];
      updateMarks();
      if (explicit) say(report.errors.length ? "Cần sửa trước khi bay thử." : "Bộ thông số hợp lệ.");
      return !report.errors.length;
    } catch {
      if (revision === at) say("Chưa kiểm tra được. Hãy thử lại.");
      return false;
    }
  }
  function edited() {
    revision++;
    issues = [];
    say("");
    el("result").replaceChildren();
    updateMarks();
    clearTimeout(timer);
    timer = setTimeout(() => check(), 350);
  }
  function set(p, next) {
    if (next === p.default) delete changes[p.name];
    else changes[p.name] = next;
    edited();
  }
  function rowFor(p) {
    const id = "param-" + p.name;
    const attrs = { id, "aria-describedby": id + "-issue" };
    const controls = h("div", { className: "cfg-controls" });
    let input;
    if (p.type === "enum") {
      input = h("select", attrs, p.choices.map(c => h("option", { value: c.value }, c.label_vi)));
      input.value = value(p);
      input.onchange = () => set(p, input.value);
      controls.append(input);
    } else if (p.type === "bool") {
      input = h("input", { ...attrs, type: "checkbox", role: "switch", checked: value(p) });
      const state = h("span", {}, format(p, value(p)));
      input.onchange = () => { set(p, input.checked); state.textContent = format(p, value(p)); };
      controls.append(input, state);
    } else {
      const bounds = { min: p.min, max: p.max, value: value(p) ?? "" };
      input = h("input", { ...attrs, ...bounds, type: "number", step: p.type === "int" ? 1 : "any" });
      const slider = h("input", { ...bounds, type: "range", step: p.type === "int" ? 1 : 0.01,
        "aria-label": "Điều chỉnh " + describe(p) });
      slider.oninput = () => { input.value = slider.value; set(p, slider.valueAsNumber); };
      input.oninput = () => {
        if (Number.isFinite(input.valueAsNumber)) slider.value = input.value;
        set(p, Number.isFinite(input.valueAsNumber) ? input.valueAsNumber : null);
      };
      controls.append(slider, input, h("small", {}, unit(p)));
    }
    const reset = button("Mặc định", () => {
      set(p, p.default);
      draw();
      $(id).focus();
    }, { "aria-label": "Mặc định · " + describe(p) });
    const range = ["int", "float"].includes(p.type) ? " · " + p.min + " – " + p.max + " " + unit(p) : "";
    return h("div", { className: "cfg-row", id: "row-" + p.name }, [
      h("div", {}, [h("label", { for: id }, describe(p)), h("span", { className: "cfg-mark" }),
        h("small", {}, [h("code", {}, p.name), range]), p.hint_vi && h("small", {}, p.hint_vi)]),
      controls, reset, h("div", { className: "cfg-issue", id: id + "-issue" })
    ]);
  }
  function draw() {
    const term = normalize(search.value.trim());
    const shown = term ? entries.filter(p =>
      normalize([p.name, p.desc_vi, p.desc_en, p.hint_vi, describe(p)].join(" ")).includes(term)) : group.params;
    el("title").textContent = term ? shown.length + " kết quả" : group.title_vi;
    el("mobile").value = term ? "" : group.id;
    for (const item of el("groups").children) {
      item.setAttribute("aria-pressed", String(!term && item.dataset.id === group.id));
    }
    el("rows").replaceChildren(...shown.map(rowFor));
    if (!shown.length) el("rows").textContent = "Không tìm thấy thông số. Thử từ khác.";
    updateMarks();
  }
  function choose(next) {
    group = next;
    search.value = "";
    draw();
  }

  function chart(flights) {
    const points = flights.flatMap(f => f.path);
    const east = points.map(p => p[1]), north = points.map(p => p[0]);
    const left = Math.min(...east), top = Math.max(...north);
    const scale = 156 / Math.max(1, Math.max(...east) - left, top - Math.min(...north));
    const xy = ([n, e]) => [22 + (e - left) * scale, 26 + (top - n) * scale];
    const [cx, cy] = xy([0, 0]);
    return svgEl("svg", { viewBox: "0 0 200 206", role: "img", "aria-label": "Đường bay nhìn từ trên xuống" }, [
      svgEl("text", { x: 100, y: 14 }, "Bắc ↑"),
      flights.map((f, i) => svgEl("polyline", { points: f.path.map(p => xy(p).join(",")).join(" "),
        fill: "none", stroke: i ? "var(--cyan)" : "var(--amber-soft)", "stroke-width": i ? 2.6 : 4,
        "stroke-dasharray": i ? "6 3" : null })),
      svgEl("circle", { cx, cy, r: 4, fill: "var(--text-primary)" }),
      svgEl("text", { x: cx + 9, y: cy + 14 }, "Nhà")
    ]);
  }
  function display(result) {
    if (!result?.default?.path?.length || !result?.trial?.path?.length) return;
    const flights = [result.default, result.trial];
    const rows = [
      ["Hạ cánh tại nhà", "landed_at_home"], ["Lệch đường lớn nhất (m)", "max_deviation_m"],
      ["Vượt quá góc rẽ (m)", "corner_overshoot_m"], ["Lệch điểm hạ cánh (m)", "landing_error_m"],
      ["Điện đã dùng (Wh)", "energy_wh"]
    ];
    const number = v => typeof v === "boolean" ? (v ? "Có" : "Không") : v?.toLocaleString("vi-VN") ?? "—";
    el("result").replaceChildren(h("section", { className: "card cfg-report" }, [
      chart(flights), h("div", {}, [
        h("h3", {}, result.passed ? "Bay thử đạt yêu cầu" : "Bay thử chưa đạt yêu cầu"),
        h("p", {}, "Cùng điều kiện gió và nhiễu cảm biến · Nhìn từ trên xuống"),
        h("table", {}, [
          h("thead", {}, h("tr", {}, ["Chỉ số", "Mặc định", "Bộ này"].map(t => h("th", { scope: "col" }, t)))),
          h("tbody", {}, rows.map(([label, key]) => h("tr", {}, [
            h("th", { scope: "row" }, label), flights.map(f => h("td", {}, number(f[key])))
          ])))
        ]),
        h("details", {}, [h("summary", {}, "Thông báo của lõi bay"), flights.map((f, i) =>
          h("div", {}, [h("strong", {}, i ? "Bộ này" : "Mặc định"),
            f.messages.map(m => h("p", {}, number(m.t) + " s · " + m.vi))]))])
      ])
    ]));
  }

  async function runTrial() {
    if (!await check(true)) return;
    const at = revision;
    const { request_id } = await request(base + "/try", payload(), true);
    while (revision === at) {
      say("Đang chờ hai chuyến bay mô phỏng…");
      await new Promise(resolve => setTimeout(resolve, 1500));
      if (revision !== at) return;
      const job = await request("/api/aero/requests/" + encodeURIComponent(request_id));
      if (revision !== at) return;
      if (job.status === "QUEUED" || job.status === "RUNNING") continue;
      say(job.summary || "Chưa có kết quả.");
      if (job.status === "DONE") display(job.output);
      return;
    }
  }

  function load(data) {
    if (!vehicles.some(v => v.id === data?.vehicle) || typeof data.link_loss !== "boolean"
      || !data.overrides || Array.isArray(data.overrides) || typeof data.overrides !== "object") {
      throw Error("Tệp không đúng cấu trúc của một bộ thông số.");
    }
    for (const [name, v] of Object.entries(data.overrides)) {
      const p = byName.get(name);
      if (!p) throw Error("Tham số không xác định · " + name);
      if ((p.type === "bool" && typeof v !== "boolean") ||
          (p.type === "enum" && !p.choices.some(c => c.value === v)) ||
          (["float", "int"].includes(p.type) && !Number.isFinite(v))) {
        throw Error("Giá trị không hợp lệ · " + name);
      }
    }
    vehicle.value = data.vehicle;
    el("loss").checked = data.link_loss;
    changes = Object.fromEntries(Object.entries(data.overrides).filter(([k, v]) => v !== byName.get(k).default));
    edited();
    choose(Object.keys(changes).length ? groupOf(byName.get(Object.keys(changes)[0])) : group);
  }
  function trialLabel(s) {
    if (s.tested) return "đã bay thử";
    return s.last_trial ? "bay thử chưa đạt" : "chưa bay thử";
  }
  async function save() {
    const name = el("name").value.trim();
    if (!name) {
      reveal("name");
      return say("Hãy đặt tên cho bộ thông số rồi bấm lưu.");
    }
    if (!await check()) return;
    const at = revision;
    const saved = await request(base + "/sets", { ...payload(), name }, true);
    if (at === revision) say("Đã lưu “" + saved.name + "” · " + trialLabel(saved));
    el("saved").replaceChildren();
  }
  async function history() {
    const { sets } = await request(base + "/sets", undefined, true);
    el("saved").replaceChildren(...sets.map(s => button([
      h("strong", {}, s.name + " · " + trialLabel(s)),
      h("small", {}, s.saved_by + " · " + new Date(s.saved_at).toLocaleString("vi-VN") + " · " + s.release_id)
    ], () => {
      load(s);
      el("name").value = s.name;
      el("access").open = false;
      if (s.release_id === catalog.release_id && Object.keys(changes).length === Object.keys(s.overrides).length) display(s.last_trial?.output);
      else say("Nội dung hoặc phiên bản đã thay đổi. Hãy bay thử lại.");
    })));
    if (!sets.length) el("saved").textContent = "Chưa lưu bộ nào.";
  }
  function action(id, fn) {
    el(id).onclick = async () => {
      el(id).disabled = true;
      try { await fn(); }
      catch (err) { say(err instanceof TypeError ? "Mất kết nối. Hãy thử lại." : err.message); }
      finally { el(id).disabled = false; }
    };
  }
  action("check", () => check(true));
  action("try", runTrial);
  action("save", save);
  action("history", history);
  el("reset").onclick = () => { changes = {}; edited(); draw(); };
  el("count").onclick = () => { el("changes").hidden = !el("changes").hidden; updateMarks(); };
  el("import").onclick = () => el("file").click();
  el("file").onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = "";
    try {
      if (file.size > 16384) throw Error("Tệp vượt quá 16 kilôbyte.");
      const data = JSON.parse(await file.text());
      load({ vehicle: vehicle.value, link_loss: false, ...data });
      await check(true);
    } catch (err) { say(err instanceof SyntaxError ? "Tệp không đúng định dạng JSON." : err.message); }
  };
  el("export").onclick = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload(), null, 2)], { type: "application/json" }));
    h("a", { href: url, download: "aeroforge-" + vehicle.value + ".json" }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  vehicle.onchange = edited;
  el("loss").onchange = edited;
  el("token").addEventListener("input", () => el("saved").replaceChildren());
  el("loss-label").textContent = "Thử mất sóng sau " + catalog.link_loss_s.toLocaleString("vi-VN") + " giây";
  el("release").textContent = "AeroForge Core · " + catalog.release_id + " · Khu bay bán kính " +
    site.radius_m + " m, trần " + site.ceiling_m + " m";
  for (const v of vehicles) {
    vehicle.append(h("option", { value: v.id }, (v.frame === "quad_x" ? "4" : "6") + " cánh quạt · " + v.mass_kg + " kg"));
  }
  for (const g of groups) {
    el("groups").append(button([g.title_vi, h("small", {}, g.params.length)], () => choose(g), { dataset: { id: g.id } }));
    el("mobile").append(h("option", { value: g.id }, g.title_vi + " (" + g.params.length + ")"));
  }
  el("mobile").onchange = () => choose(groups.find(g => g.id === el("mobile").value));
  search.oninput = draw;
  loading.hidden = true;
  el("body").hidden = false;
  draw();
};
