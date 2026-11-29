import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

const root = path.resolve(import.meta.dirname, "../..");
const folder = path.join(root, "infra/.runtime/behavior-rule-check/6c3442cd07");
const mainMode = process.argv.includes("--main");
const origin = mainMode ? "http://127.0.0.1:18082" : "http://127.0.0.1:60381";
const cameraId = "d7c668ac-da24-4d21-815e-026e28f4e6f9";
const catalog = JSON.parse(await fs.readFile(path.join(folder, "business-cameras.json"), "utf8"));
assert.equal(catalog.origin, "http://127.0.0.1:60381");
const camera = catalog.cameras.find(item => item.public_id === cameraId);
assert(camera?.name.startsWith("CAM 01"));
const environment = Object.fromEntries((await fs.readFile(mainMode ? path.join(root, "infra/.runtime/wall-preview.env") : path.join(folder, "test-private.env"), "utf8"))
  .split(/\r?\n/).filter(line => line.includes("=")).map(line => {
    const at = line.indexOf("=");
    return [line.slice(0, at), line.slice(at + 1)];
  }));
const output = path.join(folder, (mainMode ? "main-promoted-sticky-" : "sticky-intrusion-browser-") + Date.now());
await fs.mkdir(output);

function observeOverlay(targetCamera) {
  const payloads = new Map();
  const blobPayloads = new WeakMap();
  const urlPayloads = new Map();
  const rois = new Map();
  const drawings = new WeakMap();
  const strokes = new WeakMap();
  const frames = [];
  const pointInside = (roi, point, width, height) => {
    const space = roi.coordinate_space;
    const x = point.x * (space.mode === "normalized" ? 1 : space.width) / width;
    const y = point.y * (space.mode === "normalized" ? 1 : space.height) / height;
    let inside = false;
    for (let i = 0, j = roi.polygon.length - 1; i < roi.polygon.length; j = i++) {
      const [ax, ay] = roi.polygon[j], [bx, by] = roi.polygon[i];
      const cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax);
      if (Math.abs(cross) < 1e-6 && x >= Math.min(ax, bx) && x <= Math.max(ax, bx)
          && y >= Math.min(ay, by) && y <= Math.max(ay, by)) return true;
      if ((ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax) inside = !inside;
    }
    return inside;
  };
  const fetchOriginal = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const url = new URL(args[0] instanceof Request ? args[0].url : args[0], location.href);
    const response = await fetchOriginal(...args);
    const match = url.pathname.match(/\/cameras\/([^/]+)\/(live-frame-v2|rois)(\/image)?$/);
    if (!match || match[1] !== targetCamera || !response.ok) return response;
    if (match[2] === "rois") {
      const json = response.json.bind(response);
      response.json = async () => {
        const value = await json();
        rois.set(targetCamera, value);
        return value;
      };
    } else if (!match[3] && response.status === 200) {
      const json = response.json.bind(response);
      response.json = async () => {
        const value = await json();
        payloads.set(value.camera_session_id + ":" + value.frame_sequence, value);
        if (payloads.size > 512) payloads.delete(payloads.keys().next().value);
        return value;
      };
    } else if (match[3]) {
      const blob = response.blob.bind(response);
      const key = url.searchParams.get("camera_session_id") + ":" + url.searchParams.get("frame_sequence");
      response.blob = async () => {
        const value = await blob();
        const metadata = payloads.get(key);
        if (metadata) blobPayloads.set(value, metadata);
        return value;
      };
    }
    return response;
  };
  const createURL = URL.createObjectURL.bind(URL);
  URL.createObjectURL = blob => {
    const url = createURL(blob);
    if (blobPayloads.has(blob)) urlPayloads.set(url, blobPayloads.get(blob));
    if (urlPayloads.size > 512) urlPayloads.delete(urlPayloads.keys().next().value);
    return url;
  };
  const prototype = CanvasRenderingContext2D.prototype;
  const clear = prototype.clearRect;
  prototype.clearRect = function (...args) {
    if (this.canvas.matches(".live-camera-overlay")) {
      const image = this.canvas.closest(".camera-tile")?.querySelector(".latest-camera-frame");
      const metadata = image && urlPayloads.get(image.getAttribute("src"));
      if (metadata) {
        const record = { session: metadata.camera_session_id, sequence: metadata.frame_sequence,
          capturedAt: metadata.captured_at, drawnAt: performance.now(), objects: [], labels: [] };
        drawings.set(this.canvas, { record, metadata });
        frames.push(record);
        if (frames.length > 1500) frames.shift();
      } else drawings.delete(this.canvas);
    }
    return clear.apply(this, args);
  };
  const begin = prototype.beginPath;
  prototype.beginPath = function (...args) {
    strokes.set(this.canvas, { points: [], color: null });
    return begin.apply(this, args);
  };
  for (const method of ["moveTo", "lineTo"]) {
    const original = prototype[method];
    prototype[method] = function (x, y) {
      strokes.get(this.canvas)?.points.push([x, y]);
      return original.call(this, x, y);
    };
  }
  const stroke = prototype.stroke;
  prototype.stroke = function (...args) {
    const current = strokes.get(this.canvas);
    if (current) current.color = this.strokeStyle;
    return stroke.apply(this, args);
  };
  const rectangle = prototype.strokeRect;
  prototype.strokeRect = function (x, y, width, height) {
    const drawing = drawings.get(this.canvas);
    if (drawing) {
      const { metadata, record } = drawing;
      const object = metadata.objects.find(item => Math.abs(item.bbox.x1 - x) < 0.01
        && Math.abs(item.bbox.y1 - y) < 0.01 && Math.abs(item.bbox.x2 - x - width) < 0.01
        && Math.abs(item.bbox.y2 - y - height) < 0.01);
      if (object) {
        const trail = strokes.get(this.canvas);
        record.objects.push({ id: object.canonical_track_id, className: object.class_name,
          color: this.strokeStyle, trailColor: trail?.color, trailPoints: trail?.points.length ?? 0,
          inside: (rois.get(targetCamera) ?? []).some(roi => roi.enabled && roi.rule_type === "intrusion"
            && roi.groups_watched.includes(object.group)
            && pointInside(roi, object.foot_point, metadata.source.width, metadata.source.height)) });
      }
    }
    return rectangle.call(this, x, y, width, height);
  };
  const fill = prototype.fillText;
  prototype.fillText = function (label, x, y, maxWidth) {
    const drawing = drawings.get(this.canvas);
    if (drawing) {
      const scale = Math.min(this.canvas.clientWidth / this.canvas.width, this.canvas.clientHeight / this.canvas.height);
      const fontSize = Number(/([\d.]+)px/.exec(this.font)?.[1] ?? 0);
      drawing.record.labels.push({ text: label, cssFontSize: fontSize * scale, x, y, maxWidth });
    }
    return fill.call(this, label, x, y, maxWidth);
  };
  window.stickyProbe = { frames };
}

const browser = await chromium.launch({ channel: "chrome" });
let page;
const errors = [];
const proof = {};
try {
  page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  page.setDefaultTimeout(12000);
  page.on("pageerror", error => errors.push(error.message));
  let blockStream = false;
  await page.route("**/api/**", route => {
    const request = route.request();
    if (blockStream && request.url().includes("/api/v1/events/stream")) return route.abort("failed");
    if (["GET", "HEAD"].includes(request.method()) || request.url() === origin + "/api/v1/auth/token") {
      return route.continue();
    }
    errors.push("Unexpected write " + request.method() + " " + new URL(request.url()).pathname);
    return route.abort("blockedbyclient");
  });
  await page.addInitScript(observeOverlay, cameraId);
  await page.goto(origin + "/login");
  await page.getByLabel("Tên đăng nhập").fill(environment.BOOTSTRAP_ADMIN_USERNAME);
  await page.getByLabel("Mật khẩu").fill(environment.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL("**/live");
  await expect(page.locator(".camera-tile").filter({ hasText: camera.name })).toBeVisible();

  const auth = await page.request.post(origin + "/api/v1/auth/token", { data: {
    username: environment.BOOTSTRAP_ADMIN_USERNAME, password: environment.BOOTSTRAP_ADMIN_PASSWORD,
  } });
  assert(auth.ok());
  const { access_token } = await auth.json();
  const headers = { Authorization: "Bearer " + access_token };
  async function eventFor(session, identifier) {
    let cursor = null;
    const seen = new Set();
    do {
      const query = new URLSearchParams({ source: "security_event", camera_id: cameraId,
        camera_session_id: session, kind: "intrusion", chip: "all", include_hidden: "true", limit: "100" });
      if (cursor) query.set("cursor", cursor);
      const response = await page.request.get(origin + "/api/v1/alerts?" + query, { headers });
      assert(response.ok());
      const result = await response.json();
      const event = result.items.find(item => item.subject_type === "security_event"
        && item.camera_session_id === session && item.canonical_track_id === identifier
        && identifier.startsWith(session + ":"));
      if (event) return event;
      cursor = result.next_cursor;
      assert(!cursor || !seen.has(cursor), "Repeated alert cursor while validating the saved intrusion");
      if (cursor) seen.add(cursor);
    } while (cursor);
  }
  async function waitSample(label, predicate, timeout = 26000) {
    let found;
    await expect.poll(async () => {
      const frames = await page.evaluate(() => window.stickyProbe?.frames ?? []);
      found = [...frames].reverse().find(frame => predicate(frame));
      return Boolean(found);
    }, { message: label, timeout, intervals: [80, 100, 200] }).toBe(true);
    return found;
  }
  const person = frame => frame.objects.find(object => object.className === "person");
  const first = await waitSample("A new unconfirmed person stays green", frame => {
    const object = person(frame);
    return frame.sequence >= 47 && frame.sequence <= 50 && object?.color === "#67f5c2";
  });
  proof.beforeConfirmation = first;
  const outside = await waitSample("Confirmed CAM01 bbox and trail remain red after leaving ROI", frame => {
    const object = person(frame);
    return frame.session === first.session && frame.sequence >= 64 && frame.sequence <= 70 && object && !object.inside
      && object.color === "#c62839" && object.trailColor === "#c62839" && object.trailPoints >= 2;
  });
  const identifier = person(outside).id;
  const event = await eventFor(outside.session, identifier);
  assert(event, "Red CAM01 track has no confirmed intrusion event in the backend");
  proof.confirmedEvent = { eventId: event.event_id, canonicalTrackId: event.canonical_track_id,
    status: event.status, handlingStatus: event.handling_status, startedAt: event.started_at };
  proof.afterExit = outside;
  await page.screenshot({ path: path.join(output, "confirmed-red-outside-roi.png") });

  proof.layouts = {};
  for (const [name, count] of [["1 camera", 1], ["4 camera", 4], ["8 camera", 6], ["Full · Tất cả camera", 6]]) {
    const actionAt = await page.evaluate(() => performance.now());
    await page.getByRole("button", { name, exact: true }).click();
    await expect(page.locator(".camera-tile")).toHaveCount(count);
    const sample = await waitSample("Red CAM01 survives layout " + name, frame => {
      const object = person(frame);
      return frame.drawnAt > actionAt && frame.session === outside.session
        && object?.id === identifier && object.color === "#c62839" && !object.inside;
    });
    assert(sample.labels.some(label => /ID 1$/.test(label.text) && label.cssFontSize >= 9.99),
      "The rendered ID font must be at least 10 CSS px in " + name);
    proof.layouts[name] = { session: sample.session, identifier: person(sample).id,
      cssLabelSizes: sample.labels.filter(label => /ID \d+$/.test(label.text)).map(label => label.cssFontSize) };
  }

  blockStream = true;
  await page.reload();
  await expect(page.getByRole("heading", { name: "Giám sát trực tiếp", exact: true })).toBeVisible();
  const hydrated = await waitSample("API reconciliation restores red while SSE is blocked", frame => {
    const object = person(frame);
    return object?.color === "#c62839" && !object.inside && frame.sequence >= 64;
  }, 35000);
  assert(await eventFor(hydrated.session, person(hydrated).id), "Hydrated mark has no saved backend event");
  proof.apiHydrationWithoutStream = { session: hydrated.session, identifier: person(hydrated).id, sequence: hydrated.sequence };
  await page.screenshot({ path: path.join(output, "hydrated-red-without-stream.png") });

  const previousSession = hydrated.session;
  const reset = await waitSample("New camera session clears the previous red mark", frame => {
    const object = person(frame);
    return frame.session !== previousSession && frame.sequence >= 47 && frame.sequence <= 50
      && object?.color === "#67f5c2";
  }, 30000);
  proof.newSessionReset = { previousSession, session: reset.session, identifier: person(reset).id };
  assert.notEqual(reset.session, previousSession);
  blockStream = false;
  assert.deepEqual(errors, []);
  proof.pageErrors = errors;
  await fs.writeFile(path.join(output, "result.json"), JSON.stringify(proof, null, 2) + "\n");
  console.log("PASS CAM01 confirmed red bbox/trail, layouts, API hydration, session reset", output);
} catch (error) {
  if (page) {
    await fs.writeFile(path.join(output, "failure-probe.json"),
      JSON.stringify({ proof, frames: await page.evaluate(() => window.stickyProbe?.frames ?? []), errors }, null, 2));
    await page.screenshot({ path: path.join(output, "failure.png") });
  }
  throw error;
} finally {
  await browser.close();
}
