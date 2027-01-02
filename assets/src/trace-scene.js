// Renders a scene and turns its flat tones into SVG paths.
const R = require('./render.js'),
  { trace } = require('./trace.js');

module.exports = async (S, sc = 4) => {
  const { W, H, lab, dep } = await R.render(S, S.w, S.h, sc);
  const L = Uint8Array.from(lab),
    rad = Math.round(1.3 * sc);
  // A thin dark edge where one surface passes in front of another.
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      const i = y * W + x,
        l = lab[i];
      if (l < 10 || l % 10 == 2) continue;
      look: for (let dy = -rad; dy <= rad; dy++)
        for (let dx = -rad; dx <= rad; dx++) {
          if (dx * dx + dy * dy > rad * rad) continue;
          const X = x + dx,
            Y = y + dy;
          if (X < 0 || Y < 0 || X >= W || Y >= H) continue;
          const k = Y * W + X,
            m = lab[k];
          if (m < 10 || m % 10 > l % 10) continue;
          if (dep[i] - dep[k] > (((m / 10) | 0) == ((l / 10) | 0) ? 5 : 2.5)) {
            L[i] = l - (l % 10) + 2;
            break look;
          }
        }
    }
  const yellow = (l) => l >= 10 && S.chairs[((l / 10) | 0) - 1].y;
  const layer = (f, minArea) => {
    const a = new Uint8Array(W * H);
    for (let i = 0; i < a.length; i++) a[i] = f(L[i]) ? 1 : 0;
    return trace(a, W, H, sc, 0, 0, minArea);
  };
  const white = (n) => (l) => l >= 10 && !yellow(l) && l % 10 >= n,
    gold = (n) => (l) => yellow(l) && l % 10 >= n;
  return [
    ['#4E101E', layer((l) => l == 1, 3)],
    ['#FAF8F8', layer(white(0), 3)],
    ['#E6DCDF', layer(white(1), 12)],
    ['#CDBEC3', layer(white(2), 12)],
    ['#F4D35E', layer(gold(0), 3)],
    ['#DDB640', layer(gold(1), 48)],
    ['#BC912C', layer(gold(2), 48)],
  ]
    .filter(([, d]) => d)
    .map(([c, d]) => `<path fill="${c}" d="${d}"/>`)
    .join('\n');
};
