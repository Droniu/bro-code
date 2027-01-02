// Things that share a scene with the chairs. Same units: a chair is 84 high.
const { abs, max, min, hypot, atan2, sin, sqrt } = Math;
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
const smin = (a, b, k) => {
  const h = max(k - abs(a - b), 0) / k;
  return min(a, b) - h * h * k * 0.25;
};
const box2 = (x, y, hx, hy, r) => {
  const a = abs(x) - hx + r,
    b = abs(y) - hy + r;
  return min(max(a, b), 0) + hypot(max(a, 0), max(b, 0)) - r;
};
const box3 = (x, y, z, hx, hy, hz, r) => {
  const a = abs(x) - hx + r,
    b = abs(y) - hy + r,
    c = abs(z) - hz + r;
  return min(max(a, b, c), 0) + hypot(max(a, 0), max(b, 0), max(c, 0)) - r;
};

// A chair under a dust sheet: back and seat volumes blended, then flared into folds.
exports.sheet = {
  mid: [0, 42, 0],
  r: 66,
  box: [44, 92, 44],
  sd(x, y, z) {
    const drop = clamp((60 - y) / 60, 0, 1),
      a = atan2(z - 2, x);
    const fold = (sin(a * 9 + 0.6) * 1.9 + sin(a * 5 + 2) * 1.5) * drop * drop;
    const flare = 6 * drop * drop + fold;
    const back = box3(x, y - 46, z + 20 + (y - 42) * 0.2, 21 + flare * 0.6, 42, 5 + flare * 0.5, 5);
    const arms = box3(x, y - 31, z - 2, 29 + flare, 34, 23 + flare, 9);
    return max(smin(back, arms, 14), -y) * 0.8;
  },
};

// A round bin, open at the top.
exports.bin = {
  mid: [0, 29, 0],
  r: 52,
  box: [42, 60, 42],
  sd(x, y, z) {
    const q = hypot(x, z),
      R = 29 + y * 0.12;
    const wall = max(abs(q - R) - 1.3, abs(y - 29) - 29);
    const rim = hypot(q - R - 1, y - 57.5) - 2.3;
    const ring = hypot(q - R - 0.6, y - 40) - 1.5;
    const base = max(q - R, abs(y - 2) - 2);
    return min(wall, rim, ring, base);
  },
};

// A picnic cooler with a lid, and a can on top.
exports.cooler = {
  mid: [0, 24, 0],
  r: 48,
  box: [32, 54, 24],
  sd(x, y, z) {
    const body = box3(x, y - 15, z, 27, 15, 18, 3);
    const lid = box3(x, y - 34, z, 29, 3.6, 20, 2.5);
    const can = max(hypot(x - 11, z - 2) - 4.6, abs(y - 44) - 6.8);
    return min(body, lid, can);
  },
};
