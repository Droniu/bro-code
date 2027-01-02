// node assets/src/build.js [name ...]   Rebuilds the images in assets/. See README.md here.
const fs = require('fs'),
  path = require('path');
const scenes = require('./scenes.js'),
  traceScene = require('./trace-scene.js'),
  T = require('./text.js');
const { mark, mark16, word, wordBox } = require('./shapes.js');
const OUT = path.join(__dirname, '..');
const C = {
  burgundy: '#6E1A2B',
  shadow: '#4E101E',
  white: '#FAF8F8',
  white2: '#E6DCDF',
  butter: '#F4D35E',
  plum: '#2B1218',
  blush: '#EFE9EB',
};

const esc = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
const svg = (w, h, label, body) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" fill-rule="evenodd" role="img" aria-label="${esc(label)}">\n${body}\n</svg>\n`;
const save = (file, s) => {
  const f = path.join(OUT, file);
  fs.mkdirSync(path.dirname(f), { recursive: true });
  fs.writeFileSync(f, s);
  console.log(file, `${(s.length / 1024).toFixed(0)} KB`);
};
const text = (lines, x, y, size, lead, fill, face, track) =>
  `<path fill="${fill}" fill-rule="nonzero" d="${lines.map((l, i) => T.line(l, x, y + i * lead, size, face, track)).join('')}"/>`;
const ground = (w, h) => `<rect width="${w}" height="${h}" rx="18" fill="${C.burgundy}"/>`;
// Mark and wordmark side by side. h is the height of the mark.
const lockup = (x, y, h, fill) => {
  const k = (h * 0.8) / wordBox[3],
    wx = x + h * 1.27;
  return `<path fill="${fill}" transform="translate(${x} ${y}) scale(${+(h / 64).toFixed(4)})" d="${mark}"/>\n<path fill="${fill}" fill-rule="nonzero" transform="translate(${+(wx - wordBox[0] * k).toFixed(2)} ${+(y + h * 0.16 - wordBox[1] * k).toFixed(2)}) scale(${+k.toFixed(5)})" d="${word}"/>`;
};
const HEAD = ['A few powerful', 'models advise.', 'You make the call.'];

const headers = {
  council: [['Second opinions', 'with teeth.'], 'Three white plastic chairs in an argument, and a fourth already knocked over.'],
  consult: [['One model.', 'Your session’s access.'], 'One white plastic chair facing one yellow chair.'],
  design: [['Eighteen directions.', 'You pick blind.'], 'Three plastic chairs hidden under dust sheets.'],
  ship: [['From working state', 'to open PR.'], 'Five white plastic chairs, neatly stacked.'],
  'coderabbit-triage': [['Fix, defer', 'or reject.'], 'One chair facing you, one turned away, and one upside down in a bin.'],
  'bro-mode': [['Talk trash.', 'Deliver excellence.'], 'A white plastic chair tipped back beside a cooler with a can on it.'],
};

const jobs = {
  async demo() {
    await require('./demo.js')({ C, T, svg, save, text, scenes, traceScene });
  },
  async banner() {
    const s = await traceScene(scenes.brawl);
    save(
      'banner.svg',
      svg(
        1280,
        600,
        'oligarchy. A few powerful models advise. You make the call. Four white plastic chairs in a brawl, and one yellow chair, empty, waiting for you.',
        `${ground(1280, 600)}\n<clipPath id="c"><rect width="1280" height="600" rx="18"/></clipPath><g clip-path="url(#c)"><g transform="translate(170 -32) scale(.745)">\n${s}\n</g></g>\n${lockup(64, 56, 58, C.white)}\n${text(HEAD, 62, 258, 84, 84, C.white, 'bold', -0.022)}`,
      ),
    );
  },
  async social() {
    const s = await traceScene(scenes.brawl);
    fs.mkdirSync(path.join(__dirname, '.tmp'), { recursive: true });
    fs.writeFileSync(
      path.join(__dirname, '.tmp/social-card.svg'),
      svg(
        1280,
        640,
        '',
        `<rect width="1280" height="640" fill="${C.burgundy}"/><g transform="translate(150 -22) scale(.77)">${s}</g>${lockup(64, 60, 60, C.white)}${text(HEAD, 62, 252, 84, 84, C.white, 'bold', -0.022)}${text(['Plugins for Claude Code that make Codex, Grok,', 'Gemini and Claude argue over your code.'], 64, 494, 29, 42, C.white2, 'regular')}`,
      ),
    );
  },
  async headers() {
    for (const [name, [lines, alt]] of Object.entries(headers))
      save(
        `plugins/${name}.svg`,
        svg(
          1200,
          280,
          `${lines.join(' ')} ${alt}`,
          `${ground(1200, 280)}\n${await traceScene(scenes[name])}\n${text(lines, 56, 128, 62, 66, C.white, 'bold', -0.02)}`,
        ),
      );
  },
  quote() {
    const q = ['Your laptop isn’t broken —', 'your compose file is a war crime.'];
    save(
      'claudius-maximus.svg',
      svg(
        1200,
        280,
        "Your laptop isn't broken — your compose file is a war crime. ~ Claudius Maximus, 2026",
        `<rect width="1200" height="280" rx="18" fill="${C.blush}"/>\n${text(q, 56, 112, 64, 68, C.plum, 'bold', -0.02)}\n${text(['~ Claudius Maximus, 2026'], 58, 236, 30, 30, C.plum, 'medium')}`,
      ),
    );
  },
  brand() {
    const box = (w, h, b, label = 'oligarchy') => svg(w, h, label, b);
    for (const [n, c] of [
      ['burgundy', C.burgundy],
      ['white', C.white],
    ]) {
      save(`brand/mark-${n}.svg`, box(64, 64, `<path fill="${c}" d="${mark}"/>`));
      save(`brand/mark-16-${n}.svg`, box(16, 16, `<path fill="${c}" d="${mark16}"/>`));
      save(`brand/lockup-${n}.svg`, box(246, 60, lockup(2, 2, 54, c)));
    }
    save(
      'brand/avatar.svg',
      box(
        512,
        512,
        `<rect width="512" height="512" fill="${C.burgundy}"/><path fill="${C.white}" transform="translate(96 92) scale(5)" d="${mark}"/>`,
      ),
    );
  },
};

(async () => {
  await T.load();
  const want = process.argv.slice(2);
  for (const [n, f] of Object.entries(jobs)) if (!want.length || want.includes(n)) await f();
})();
