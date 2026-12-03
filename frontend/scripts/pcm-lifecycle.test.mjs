import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript";

const workletSource = readFileSync(new URL("../public/pcm-processor.js", import.meta.url), "utf8");
const pageSource = readFileSync(new URL("../src/app/room/page.tsx", import.meta.url), "utf8");

function processorClass(onMessage) {
  let Processor;
  vm.runInNewContext(workletSource, {
    sampleRate: 16000,
    AudioWorkletProcessor: class {
      constructor() { this.port = { postMessage: onMessage }; }
    },
    registerProcessor: (_name, value) => { Processor = value; },
  });
  return Processor;
}

test("worklet emits final PCM before ack, then stops producing audio", () => {
  const messages = [];
  const Processor = processorClass((message) => messages.push(message));
  const processor = new Processor();
  processor.process([[new Float32Array(128).fill(0.25)]]);
  processor.port.onmessage({ data: { type: "flush" } });
  assert.deepEqual(messages.map((message) => message.type), ["pcm_processor_ready", "pcm_data", "flushed"]);
  assert.equal(new Float32Array(messages[1].buffer).length, 128);
  assert.equal(processor.process([[new Float32Array(800).fill(0.5)]]), false);
  assert.equal(messages.length, 3);
});

test("worklet acknowledges empty or exactly full buffers", () => {
  for (const count of [0, 800]) {
    const messages = [];
    const Processor = processorClass((message) => messages.push(message));
    const processor = new Processor();
    if (count) processor.process([[new Float32Array(count).fill(0.25)]]);
    processor.port.onmessage({ data: { type: "flush" } });
    assert.equal(messages.at(-1).type, "flushed");
    assert.equal(messages.filter((message) => message.type === "pcm_data").length, count ? 1 : 0);
  }
});

// Execute the actual page with small React/browser substitutes. No browser, mic,
// server or AI models are involved; messages still cross the two ports in order.
function classroom({ getUserMedia } = {}) {
  const values = [];
  const effects = [];
  const cleanups = [];
  const dependencies = [];
  const sockets = [];
  const contexts = [];
  const nodes = [];
  const tracks = [];
  const events = [];
  let index = 0;
  const React = {
    useState(initial) {
      const slot = index++;
      if (!(slot in values)) values[slot] = initial;
      return [values[slot], (value) => { values[slot] = typeof value === "function" ? value(values[slot]) : value; }];
    },
    useRef(initial) {
      const slot = index++;
      if (!(slot in values)) values[slot] = { current: initial };
      return values[slot];
    },
    useEffect(effect, deps) {
      const slot = index++;
      if (!dependencies[slot] || deps.some((value, offset) => value !== dependencies[slot][offset])) {
        dependencies[slot] = deps;
        effects.push(() => { cleanups[slot]?.(); cleanups[slot] = effect(); });
      }
    },
  };
  class Socket {
    static OPEN = 1;
    static CONNECTING = 0;
    readyState = Socket.OPEN;
    constructor() { sockets.push(this); }
    send(data) { events.push(typeof data === "string" ? JSON.parse(data).action : "pcm"); }
    close() { this.readyState = 3; events.push("ws-close"); }
  }
  function stream() {
    const track = { stopped: false, stop() { this.stopped = true; events.push("track-stop"); } };
    tracks.push(track);
    return { getTracks: () => [track] };
  }
  class Context {
    state = "running";
    destination = {};
    audioWorklet = { addModule: async () => {} };
    constructor() { contexts.push(this); }
    createMediaStreamSource() { return { connect() {} }; }
    createGain() { return { gain: { value: 1 }, connect() {} }; }
    async close() { this.state = "closed"; events.push("ctx-close"); }
  }
  class Worklet {
    constructor() {
      nodes.push(this);
      const Processor = processorClass((data) => queueMicrotask(() => {
        if (!this.closed) this.port.onmessage?.({ data });
      }));
      this.processor = new Processor();
      this.port = {
        onmessage: null,
        postMessage: (data) => { queueMicrotask(() => this.processor.port.onmessage({ data })); },
        close: () => { this.closed = true; },
      };
    }
    connect() {}
    disconnect() { events.push("node-disconnect"); }
  }
  const imports = {
    react: { ...React, default: React, __esModule: true },
    "react/jsx-runtime": {
      jsx: (type, props) => ({ type, props }),
      jsxs: (type, props) => ({ type, props }),
    },
    "next/navigation": { useRouter: () => ({ push() {} }) },
    "../../services/auth.service": { default: { getCurrentUser: () => ({ role: "giang_vien" }) }, __esModule: true },
    "../../page/sinhvien/useStudentSession": { useStudentSession: () => ({}) },
    "../../lib/ai": { aiWebSocket: () => new Socket(), aiWsUrl: () => "ws://test", currentSession: () => "test-session" },
    "../../lib/language": { useAppLanguage: () => "vi" },
    "../../components/room/RoomHost": { useRoomHost: () => ({ open: () => assert.fail("direct room must not open a hosted room") }) },
    // Exercise the direct classroom lifecycle; iframe hosting/navigation is outside
    // this harness. Keep the real RoomEntry -> RoomApp render path intact.
    "../../lib/room-bridge": {
      isEmbeddedRoom: () => false,
      ROOM_MINIMIZE_ENABLED: false,
      postToHost: () => assert.fail("direct room must not message an iframe host"),
      safeAppHref: () => null,
    },
    "./LiveClassroomView": { default: "student-view", __esModule: true },
    "./LecturerClassroomView": { default: "lecturer-view", __esModule: true },
  };
  const exports = {};
  vm.runInNewContext(ts.transpileModule(pageSource, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
  }).outputText, {
    exports,
    require(name) { assert.ok(name in imports, `Unexpected import: ${name}`); return imports[name]; },
    navigator: { mediaDevices: { getUserMedia: getUserMedia ? () => getUserMedia(stream) : async () => stream() } },
    AudioContext: Context,
    AudioWorkletNode: Worklet,
    WebSocket: Socket,
    process: { env: {} },
    setTimeout, clearTimeout, setInterval, clearInterval, console,
  });
  function render() {
    index = 0;
    let result = exports.default();
    while (typeof result?.type === "function") result = result.type(result.props);
    while (effects.length) effects.shift()();
    return result;
  }
  let page;
  for (let attempt = 0; attempt < 5; attempt++) {
    page = render();
    if (page?.type === "lecturer-view") break;
  }
  assert.equal(page?.type, "lecturer-view", "room entry should resolve to the direct lecturer view");
  page.props.onRoomStatus(true);
  const active = render();
  return {
    page: active, sockets, contexts, nodes, tracks, events,
    unmount() { cleanups.forEach((cleanup) => cleanup?.()); },
  };
}

const nextTurn = () => new Promise((resolve) => setTimeout(resolve, 5));

test("mic stop sends tail before end and releases resources", async () => {
  const app = classroom();
  try {
    await nextTurn();
    assert.equal(await app.page.props.onMic(false), true);
    app.nodes[0].processor.process([[new Float32Array(128).fill(0.25)]]);
    const stopped = app.page.props.onMic(true);
    assert.equal(app.tracks[0].stopped, true);
    assert.equal(app.contexts[0].state, "running");
    await stopped;
    assert.ok(app.events.indexOf("pcm") < app.events.indexOf("end"));
    assert.ok(app.events.indexOf("end") < app.events.indexOf("ctx-close"));
    assert.equal(app.contexts[0].state, "closed");
    assert.equal(app.nodes[0].closed, true);
  } finally { app.unmount(); }
});

test("rapid restart waits for old worklet flush", async () => {
  const app = classroom();
  try {
    await nextTurn();
    await app.page.props.onMic(false);
    app.nodes[0].processor.process([[new Float32Array(128).fill(0.25)]]);
    const stopped = app.page.props.onMic(true);
    const started = app.page.props.onMic(false);
    assert.equal(app.contexts.length, 1);
    await stopped;
    assert.equal(await started, true);
    assert.equal(app.contexts.length, 2);
    assert.equal(app.contexts[0].state, "closed");
    assert.equal(app.tracks[1].stopped, false);
    await app.page.props.onMic(true);
  } finally { app.unmount(); }
});

test("unmount cancels pending mic permission and stops returned tracks", async () => {
  let grantPermission;
  const app = classroom({ getUserMedia: (stream) => new Promise((resolve) => {
    grantPermission = () => resolve(stream());
  }) });
  await nextTurn();
  const started = app.page.props.onMic(false);
  app.unmount();
  grantPermission();
  assert.equal(await started, false);
  assert.equal(app.tracks[0].stopped, true);
  assert.equal(app.contexts.length, 0);
});

test("unmount flushes active mic before closing its websocket", async () => {
  const app = classroom();
  await nextTurn();
  await app.page.props.onMic(false);
  app.nodes[0].processor.process([[new Float32Array(128).fill(0.25)]]);
  app.unmount();
  await nextTurn();
  assert.equal(app.tracks[0].stopped, true);
  assert.equal(app.contexts[0].state, "closed");
  assert.ok(app.events.indexOf("pcm") < app.events.indexOf("end"));
  assert.ok(app.events.indexOf("end") < app.events.indexOf("ws-close"));
});

test("failed worklet flush still releases mic resources", async () => {
  const app = classroom();
  try {
    await nextTurn();
    await app.page.props.onMic(false);
    app.nodes[0].port.postMessage = () => { throw new Error("port unavailable"); };
    assert.equal(await app.page.props.onMic(true), true);
    assert.equal(app.tracks[0].stopped, true);
    assert.equal(app.contexts[0].state, "closed");
    assert.equal(app.nodes[0].closed, true);
  } finally { app.unmount(); }
});
