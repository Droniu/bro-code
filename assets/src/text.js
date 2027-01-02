// Text as outlines: GitHub does not load web fonts inside an image.
const fs = require('fs'),
  path = require('path'),
  font = require('./font.js');
const DIR = path.join(__dirname, '.fonts');
const FACES = {
  regular: ['Gabarito', 400],
  medium: ['Gabarito', 500],
  bold: ['Gabarito', 700],
  heavy: ['Gabarito', 800],
  mono: ['DM Mono', 400],
};
const loaded = {};
exports.load = async () => {
  fs.mkdirSync(DIR, { recursive: true });
  for (const [key, [family, weight]] of Object.entries(FACES)) {
    const file = path.join(DIR, `${key}.ttf`);
    if (!fs.existsSync(file)) {
      const css = await (
        await fetch(`https://fonts.googleapis.com/css2?family=${family.replace(' ', '+')}:wght@${weight}`, {
          headers: { 'User-Agent': 'Mozilla/4.0' },
        })
      ).text();
      const url = css.match(/https[^)]+ttf/)[0];
      fs.writeFileSync(file, Buffer.from(await (await fetch(url)).arrayBuffer()));
    }
    loaded[key] = font(file);
  }
};
// The font reader has no kerning, so the pairs that show at display size are here (1/1000 em).
const KERN = { Yo: -42, Ta: -40, To: -40, 'A ': -18, 'y.': -50, 'r.': -40, 'k.': 0, 'w.': -40, 'f ': 0, '’s': -10 };
const pairs = (s, face) => [...s].map((c, i) => (face == 'mono' ? 0 : KERN[c + (s[i + 1] || '')] || 0) / 1000);
exports.width = (s, size, face = 'regular', track = 0) => {
  const f = loaded[face],
    k = pairs(s, face);
  return [...s].reduce((a, c, i) => a + f.adv(f.gid(c.codePointAt(0))) / f.upm + track + k[i], 0) * size;
};
exports.line = (s, x, y, size, face = 'regular', track = 0) => {
  const f = loaded[face],
    k = size / f.upm,
    kern = pairs(s, face),
    n = (v) => +v.toFixed(1);
  let d = '';
  [...s].forEach((c, i) => {
    const g = f.gid(c.codePointAt(0));
    if (!g) throw new Error(`${face} has no glyph for "${c}"`);
    for (const pts of f.gl(g)) {
      const P = [];
      pts.forEach((a, j) => {
        const b = pts[(j + 1) % pts.length];
        P.push(a);
        if (!a.on && !b.on) P.push({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, on: 1 });
      });
      while (!P[0].on) P.push(P.shift());
      const X = (p) => n(x + p.x * k),
        Y = (p) => n(y - p.y * k);
      d += `M${X(P[0])} ${Y(P[0])}`;
      for (let j = 1; j <= P.length; j++) {
        const a = P[j % P.length];
        if (a.on) {
          if (j < P.length) d += `L${X(a)} ${Y(a)}`;
        } else {
          const q = P[(j + 1) % P.length];
          d += `Q${X(a)} ${Y(a)} ${X(q)} ${Y(q)}`;
          j++;
        }
      }
      d += 'Z';
    }
    x += (f.adv(g) / f.upm + track + kern[i]) * size;
  });
  return d;
};
exports.wrap = (s, max, size, face = 'regular') => {
  const out = [''];
  for (const w of s.split(' ')) {
    const t = out.at(-1) ? `${out.at(-1)} ${w}` : w;
    if (exports.width(t, size, face) > max && out.at(-1)) out.push(w);
    else out[out.length - 1] = t;
  }
  return out;
};
