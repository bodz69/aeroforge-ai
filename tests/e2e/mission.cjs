// Run from the checkout with node tests/e2e/mission.cjs [screenshot-directory].
// Chrome's debugging pipe needs no browser driver or network connection.
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");

const shots = process.argv[2];
const fixtures = ["running", "refused", "landed", "incident", "missing"].map(name => ({
  ...JSON.parse(fs.readFileSync("tests/fixtures/missions/" + name + ".json")), name
}));
const files = ["index.html", "mission.js", "mission.css", "aero.js", "aero.css",
  "core-settings.css", "core-settings.js", "favicon.svg"];
let posted;
const server = http.createServer((req, res) => {
  res.setHeader("Content-Security-Policy", "default-src 'self'");
  const file = req.url.slice(1).split("?")[0] || "index.html";
  if (files.includes(file)) {
    res.setHeader("Content-Type", { js: "text/javascript", html: "text/html", css: "text/css",
      svg: "image/svg+xml" }[file.split(".").pop()]);
    return res.end(fs.readFileSync("ui/dist/aero/" + file));
  }
  res.setHeader("Content-Type", "application/json");
  if (req.method === "POST") {
    let body = "";
    req.on("data", chunk => body += chunk);
    req.on("end", () => {
      posted = [req.headers.authorization, JSON.parse(body)];
      res.end(JSON.stringify({ request_id: fixtures[0].request_id }));
    });
    return;
  }
  const row = fixtures.find(f => req.url === "/api/aero/requests/" + f.request_id);
  res.end(JSON.stringify(row || (req.url === "/api/aero/missions" ? { missions: fixtures.slice(0, 4) } : {})));
});

async function test() {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const root = "http://127.0.0.1:" + server.address().port + "/";
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "mission-browser-"));
  const chrome = spawn(process.env.CHROME || "google-chrome", ["--headless", "--no-sandbox", "--no-zygote",
    "--renderer-process-limit=1", "--disable-extensions", "--hide-scrollbars", "--disable-gpu", "--disable-background-networking", "--disable-crash-reporter",
    "--no-first-run", "--user-data-dir=" + dir, "--remote-debugging-pipe", "about:blank"],
  { stdio: ["ignore", "ignore", "ignore", "pipe", "pipe"], env: { ...process.env, HOME: dir, GSETTINGS_BACKEND: "memory" } });
  for (const pipe of chrome.stdio.slice(3)) pipe.on("error", err => { if (err.code !== "ECONNRESET") throw err; });
  let seq = 0, buffer = "", sessionId;
  const pending = new Map(), errors = [];
  chrome.stdio[4].setEncoding("utf8").on("data", chunk => {
    const messages = (buffer + chunk).split("\0");
    buffer = messages.pop();
    for (const raw of messages) {
      const msg = JSON.parse(raw);
      if (msg.method === "Runtime.exceptionThrown" || msg.method === "Log.entryAdded" &&
          msg.params.entry.level === "error") errors.push(msg.params);
      pending.get(msg.id)?.(msg);
    }
  });
  function send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timeout = setTimeout(() => reject(Error(method + " timed out")), 8000);
      pending.set(id, msg => {
        clearTimeout(timeout);
        pending.delete(id);
        if (msg.error) reject(Error(msg.error.message));
        else resolve(msg.result);
      });
      chrome.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + "\0");
    });
  }
  async function evaluate(expression) {
    const value = await send("Runtime.evaluate", { expression, returnByValue: true });
    assert(!value.exceptionDetails, value.exceptionDetails?.exception?.description);
    return value.result.value;
  }
  async function until(expr) {
    for (let i = 0; i < 80; i++) {
      if (await evaluate(expr)) return;
      await new Promise(r => setTimeout(r, 50));
    }
    throw Error(expr + "\n" + await evaluate("document.body.innerText") + JSON.stringify(errors));
  }
  try {
    const { targetId } = await send("Target.createTarget", { url: "about:blank" });
    ({ sessionId } = await send("Target.attachToTarget", { targetId, flatten: true }));
    await send("Runtime.enable");
    await send("Log.enable");
    for (const width of [1280, 360]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
      await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: width === 360 ? "light" : "dark" }] });
      for (const f of fixtures) {
        await send("Page.navigate", { url: root + "?" + f.name + "#chi-huy-bay/" + f.request_id });
        await until(`document.getElementById("mb-goal")?.textContent === ${JSON.stringify(f.text)} &&
          document.querySelector("#mb-history a") && document.querySelector("#mb-status").textContent !== "Chỉ huy bay" && document.getElementById("mb-status").textContent !== "Đang tải chuyến bay…"`);
        const text = await evaluate("document.getElementById('view-chi-huy-bay').innerText");
        assert.equal(await evaluate("document.documentElement.scrollWidth"), await evaluate("document.documentElement.clientWidth"));
        assert.equal(await evaluate("document.querySelectorAll('#mb-steps .pipe-node').length"), 9);
        if (f.name === "refused") assert.match(text, /Quy tắc đã thay quyết định cho bay của AI/);
        if (f.name === "running") assert.match(text, /Bước 6/);
        if (f.name === "incident") assert.match(text, /AI nhận định đúng/);
        if (f.name === "missing") assert.equal(await evaluate("document.querySelector('#mb-result script, #mb-goal img')"), null);
        if (["landed", "incident"].includes(f.name)) {
          assert.match(text, /Đạt: \d+ trên \d+ điều kiện/);
          assert.equal(await evaluate("document.querySelectorAll('.mb-command').length"), f.output.commands.length);
          assert.equal(await evaluate("document.querySelectorAll('.mb-controls option').length"), 3);
        }
        if (shots && ["running", "refused", "incident"].includes(f.name)) {
          const height = await evaluate("document.documentElement.scrollHeight");
          const shot = await send("Page.captureScreenshot", { captureBeyondViewport: true, clip: { x: 0, y: 0, width, height, scale: 1 } });
          fs.mkdirSync(shots, { recursive: true });
          fs.writeFileSync(path.join(shots, f.name + "-" + width + ".png"), Buffer.from(shot.data, "base64"));
        }
        if (f.name === "incident") {
          await evaluate("document.querySelector('.mb-marks button').click()");
          assert.equal(await evaluate("document.querySelector('.mb-controls input').value"), "0");
          await evaluate("document.querySelector('.mb-controls button').click()");
          await until("document.querySelector('.mb-controls input').valueAsNumber > 0");
        }
      }
    }
    await evaluate("document.getElementById('mb-new').click()");
    await until("!location.hash.includes('/') && document.getElementById('mb-new').hidden");
    await evaluate("document.querySelector('#mb-examples button').click(); document.getElementById('mb-add').click()");
    await evaluate("document.getElementById('mb-send').click()");
    assert.equal(await evaluate("document.activeElement.id"), "mb-token");
    await evaluate("document.activeElement.value='fake'; document.getElementById('mb-send').click()");
    await until("document.querySelector('#mb-steps .pipe-active')");
    assert.equal(posted[0], "Bearer fake");
    assert.equal(posted[1].input.site.zones.length, 1);
    await evaluate("document.querySelector('#mb-history a:nth-child(2)').click()");
    await until("document.querySelector('#mb-steps .pipe-failed')");
    assert.deepEqual(errors, []);
    console.log("Mission page passed at both widths");
  } finally {
    chrome.kill();
    if (chrome.exitCode === null && !chrome.signalCode) await once(chrome, "exit");
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 3 });
  }
}
test().catch(err => { console.error(err); process.exitCode = 1; }).finally(() => server.close());
