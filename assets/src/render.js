const { Worker, isMainThread, parentPort, workerData } = require('worker_threads');
const fs = require('fs'),
  zlib = require('zlib'),
  os = require('os');
const C = require('./chair.js');
const P = require('./props.js');
const kind = (c) => (c.type ? P[c.type] : { sd: C.sd, mid: [0, 40, -2], r: 57, box: [32, 86, 34] });
const D = Math.PI / 180;
function mul(a, b) {
  const r = [];
  for (let i = 0; i < 3; i++)
    for (let j = 0; j < 3; j++) r.push(a[i * 3] * b[j] + a[i * 3 + 1] * b[3 + j] + a[i * 3 + 2] * b[6 + j]);
  return r;
}
const Rx = (a) => [1, 0, 0, 0, Math.cos(a), -Math.sin(a), 0, Math.sin(a), Math.cos(a)],
  Ry = (a) => [Math.cos(a), 0, Math.sin(a), 0, 1, 0, -Math.sin(a), 0, Math.cos(a)],
  Rz = (a) => [Math.cos(a), -Math.sin(a), 0, Math.sin(a), Math.cos(a), 0, 0, 0, 1];
const nrm = (v) => {
    const l = Math.hypot(...v);
    return v.map((c) => c / l);
  },
  cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
function setup(S) {
  C.setSlots(S.slots);
  C.setW(S.slotW || 1);
  const memo = {};
  const ptsOf = (c) =>
    (memo[c.type || 'chair'] ??= (() => {
      const k = kind(c),
        [bx, by, bz] = k.box,
        pts = [];
      for (let x = -bx; x <= bx; x += 1)
        for (let y = 0; y <= by; y += 1) for (let z = -bz; z <= bz; z += 1) if (k.sd(x, y, z) < 0.35) pts.push([x, y, z]);
      return pts;
    })());
  for (const c of S.chairs) {
    c.R = mul(Ry((c.yaw || 0) * D), mul(Rx((c.pitch || 0) * D), Rz((c.roll || 0) * D)));
    let m = 1e9;
    const R = c.R;
    let lo = [1e9, 1e9],
      hi = [-1e9, -1e9];
    for (const p of ptsOf(c)) {
      const y = R[3] * p[0] + R[4] * p[1] + R[5] * p[2];
      if (y < m) m = y;
    }
    c.T = [c.x, -m + (c.lift || 0), c.z];
    const k = kind(c);
    c.sd = k.sd;
    const b = k.mid;
    c.c = [0, 1, 2].map((i) => R[i * 3] * b[0] + R[i * 3 + 1] * b[1] + R[i * 3 + 2] * b[2] + c.T[i]);
    c.r = k.r;
  }
  const cam = S.cam,
    f = nrm(cam.to.map((v, i) => v - cam.from[i])),
    r = nrm(cross(f, [0, 1, 0])),
    u = cross(r, f);
  S.b = { f, r, u };
  S.L = nrm(S.light);
  return S;
}
function sdc(c, x, y, z) {
  x -= c.T[0];
  y -= c.T[1];
  z -= c.T[2];
  const R = c.R;
  return c.sd(R[0] * x + R[3] * y + R[6] * z, R[1] * x + R[4] * y + R[7] * z, R[2] * x + R[5] * y + R[8] * z);
}
function march(c, o, d, tmax, eps) {
  const ox = o[0] - c.c[0],
    oy = o[1] - c.c[1],
    oz = o[2] - c.c[2];
  const b = ox * d[0] + oy * d[1] + oz * d[2],
    q = ox * ox + oy * oy + oz * oz - c.r * c.r,
    k = b * b - q;
  if (k < 0) return 1e9;
  const s = Math.sqrt(k);
  let t = Math.max(-b - s, 0.0),
    e = Math.min(-b + s, tmax);
  for (let i = 0; i < 260 && t < e; i++) {
    const v = sdc(c, o[0] + d[0] * t, o[1] + d[1] * t, o[2] + d[2] * t);
    if (v < eps) return t;
    t += Math.max(v * 0.62, 0.04);
  }
  return 1e9;
}
function row(S, j, W, sc, out, dep) {
  const { f, r, u } = S.b,
    o = S.cam.from,
    F = S.cam.f * sc,
    cx = S.cam.cx * sc,
    cy = S.cam.cy * sc;
  for (let i = 0; i < W; i++) {
    const a = i + 0.5 - cx,
      b = -(j + 0.5 - cy);
    const d = nrm([0, 1, 2].map((k) => f[k] * F + r[k] * a + u[k] * b));
    let t = 1e9,
      id = -1;
    S.chairs.forEach((c, n) => {
      const q = march(c, o, d, Math.min(t, 5000), 0.03);
      if (q < t) {
        t = q;
        id = n;
      }
    });
    const tg = d[1] < 0 ? -o[1] / d[1] : 1e9;
    let g = false;
    if (tg < t) {
      t = tg;
      g = true;
      id = -1;
    }
    if (t > 1e8) {
      out[i] = 0;
      dep[i] = 1e5;
      continue;
    }
    const p = [0, 1, 2].map((k) => o[k] + d[k] * t);
    dep[i] = t;
    let n = [0, 1, 0];
    if (!g) {
      const c = S.chairs[id],
        e = 0.06;
      n = nrm([
        sdc(c, p[0] + e, p[1], p[2]) - sdc(c, p[0] - e, p[1], p[2]),
        sdc(c, p[0], p[1] + e, p[2]) - sdc(c, p[0], p[1] - e, p[2]),
        sdc(c, p[0], p[1], p[2] + e) - sdc(c, p[0], p[1], p[2] - e),
      ]);
    }
    const th = (!g && S.chairs[id].th) || S.th;
    const nl = n[0] * S.L[0] + n[1] * S.L[1] + n[2] * S.L[2];
    let sh = false;
    if (nl > 0) {
      const q = [0, 1, 2].map((k) => p[k] + n[k] * 0.5 + S.L[k] * 0.3);
      for (const c of S.chairs)
        if (march(c, q, S.L, 500, 0.02) < 1e8) {
          sh = true;
          break;
        }
    }
    if (g) out[i] = sh ? 1 : 0;
    else out[i] = 10 * (id + 1) + (sh || nl < th[1] ? 2 : nl < th[0] ? 1 : 0);
  }
}
if (!isMainThread) {
  const { S, sc, W, H, sab, sd } = workerData;
  setup(S);
  const o = new Uint8Array(sab),
    dd = new Float32Array(sd);
  const idx = new Int32Array(workerData.ctr);
  for (;;) {
    const j = Atomics.add(idx, 0, 1);
    if (j >= H) break;
    row(S, j, W, sc, o.subarray(j * W, j * W + W), dd.subarray(j * W, j * W + W));
  }
  parentPort.postMessage(1);
}
exports.render = async (S, W0, H0, sc) => {
  const W = W0 * sc,
    H = H0 * sc,
    sab = new SharedArrayBuffer(W * H),
    sd = new SharedArrayBuffer(W * H * 4),
    ctr = new SharedArrayBuffer(4);
  await Promise.all(
    [...Array(os.cpus().length)].map(
      () =>
        new Promise((y, n) => {
          const w = new Worker(__filename, { workerData: { S, sc, W, H, sab, sd, ctr } });
          w.on('message', y);
          w.on('error', n);
        }),
    ),
  );
  return { W, H, lab: new Uint8Array(sab), dep: new Float32Array(sd) };
};
exports.png = (file, W, H, px) => {
  const raw = Buffer.alloc((W * 3 + 1) * H);
  for (let j = 0; j < H; j++)
    for (let i = 0; i < W; i++) {
      const c = px(j * W + i);
      raw.set(c, j * (W * 3 + 1) + 1 + i * 3);
    }
  const crcT = [...Array(256)].map((_, n) => {
    for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
    return n >>> 0;
  });
  const ch = (t, d) => {
    const b = Buffer.concat([Buffer.from(t), d]);
    let c = ~0 >>> 0;
    for (const v of b) c = (crcT[(c ^ v) & 255] ^ (c >>> 8)) >>> 0;
    const o = Buffer.alloc(b.length + 8);
    o.writeUInt32BE(d.length);
    b.copy(o, 4);
    o.writeUInt32BE(~c >>> 0, b.length + 4);
    return o;
  };
  const h = Buffer.alloc(13);
  h.writeUInt32BE(W);
  h.writeUInt32BE(H, 4);
  h[8] = 8;
  h[9] = 2;
  fs.writeFileSync(
    file,
    Buffer.concat([
      Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
      ch('IHDR', h),
      ch('IDAT', zlib.deflateSync(raw)),
      ch('IEND', Buffer.alloc(0)),
    ]),
  );
};
exports.setup = setup;
exports.sdc = sdc;
