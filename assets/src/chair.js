const { abs, max, min, sqrt, sin, cos, hypot } = Math;
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v),
  mix = (a, b, t) => a + (b - a) * t;
const ss = (a, b, v) => {
  const t = clamp((v - a) / (b - a), 0, 1);
  return t * t * (3 - 2 * t);
};
const smin = (a, b, k) => {
  const h = max(k - abs(a - b), 0) / k;
  return min(a, b) - h * h * k * 0.25;
};
const smax = (a, b, k) => -smin(-a, -b, k);
const rbox = (x, y, hx, hy, r) => {
  const qx = abs(x) - hx + r,
    qy = abs(y) - hy + r;
  return min(max(qx, qy), 0) + hypot(max(qx, 0), max(qy, 0)) - r;
};
let SL = [0, 0.145];
exports.setSlots = (a) => {
  SL = a;
};
exports.sd = function (X, y, z) {
  const x = abs(X);
  // back shell
  const zb = -18 - 0.23 * (y - 42) + 0.017 * x * x;
  const ds = abs(z - zb) / sqrt(1.053 + 0.00116 * x * x) - 1.15;
  const w = 19.2 + (y - 42) * 0.1,
    yy = y + 0.009 * x * x;
  let dp = rbox(x, yy - 62, w, 22.5, 11);
  let back = smax(ds, dp, 1.2);
  // arm + front leg
  const zs = z - 0.07 * (66 - y),
    yA = y - 0.05 * z;
  const leg = ss(62, 46, y),
    tl = clamp((66 - y) / 66, 0, 1);
  const h = mix(1.5, mix(4.0, 2.3, tl), leg);
  const sb = rbox(zs + 21, yA + 15, 42, 81, 11);
  const band = abs(sb + h) - h;
  const xc = 25.4 + (66 - y) * 0.045 - (z < 2 ? (z - 2) * (z - 2) * 0.006 : 0);
  const hx = mix(mix(3.0, 4.2, ss(-16, 12, z)), mix(4.1, 2.5, tl), leg);
  let arm = smax(smax(band, abs(x - xc) - hx, 1.3), -(z + 15.5), 2);
  const cut = max(x - (xc + hx - 1.5), zs - (21 - 1.5), y - 57);

  // rear leg
  const s = clamp((46 - y) / 46, -0.2, 1),
    rx = 18.2 + 5 * s,
    rz = -15.5 - 14 * s,
    rhx = mix(4.4, 2.5, s),
    rhz = mix(6.4, 2.7, s);
  let rear = smax(smax(abs(x - rx) - rhx, abs(z - rz) - rhz, 1.2), y - 41.5, 2);
  const cut2 = max(x - (rx + rhx - 1.5), rz - rhz + 1.5 - z, y - 39);

  // seat
  const ys = 43 - 1.9 * (1 - min(1, (x * x) / 380)) * ss(-20, -6, z) * ss(20, 8, z) - (z > 13 ? (z - 13) * (z - 13) * 0.035 : 0);
  const per = rbox(x, z - 1, 21.6 + 0.03 * z, 20.5, 7);
  let seat = smax(abs(y - ys) - 1.1, per, 1.4);
  const skirt = smax(abs(per + 0.9) - 0.9, abs(y - (ys - 3)) - 3.2, 0.8);
  seat = smin(seat, skirt, 1);
  let d = smin(back, arm, 4.5);
  d = smin(d, rear, 3);
  d = smin(d, seat, 2.6);
  // fan slots
  if (y > 44 && z < 0) {
    let sl = 1e9;
    for (const a of SL) {
      const sa = sin(Math.atan(a)),
        ca = cos(Math.atan(a));
      const u = x * ca - y * sa,
        v = x * sa + y * ca;
      const top = 77.5 - a * a * 60 - (a ? 0 : 0),
        bot = 50.5;
      const vv = clamp(v, bot, top),
        r = mix(1.5, 2.5, (vv - bot) / (top - bot)) * SLW;
      sl = min(sl, hypot(u, v - vv) - r);
    }
    d = smax(d, -sl, 0.7);
  }
  return max(d, -y);
};
let SLW = 1;
exports.setW = (w) => {
  SLW = w;
};
