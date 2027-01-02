// The argument in the README: a real council run, drawn. Quotes are verbatim, shortened only with "…".
// Source and full result: docs/demo.md.
const ASK = '/council review --deep';
const FOUND = [
  ['seatA', 'Codex', '“A successful default change can return the same exit status as a rejected model…”'],
  ['seatB', 'Gemini', '“…making callers that check exit 2 treat a saved config write as a refused model.”'],
  ['seatC', 'Claude', '“…so a completed save reads as a refusal.”'],
];
const OBJECTION = '“That is not the refusal the skills describe…”';
const RUN = ['resolve_model.py --set claude=sonnet', 'file:  {"claude": "sonnet"}', 'exit:  2'];
const LABEL =
  'A real council run on this repository. Codex, Gemini and Claude each find the same bug: without Codex installed, saving a setting works, but the script reports a refusal. Grok objects. Claude Code runs the script: the setting is saved and the exit code is 2, so the objection is overruled. 17 claims, 15 real bugs. You make the call.';

module.exports = async ({ C, T, svg, save, text, scenes, traceScene }) => {
  const art = {};
  for (const n of ['seatA', 'seatB', 'seatC', 'objector', 'overruled', 'you']) art[n] = await traceScene(scenes[n]);
  const seen = new Set();
  const put = (n, x, y, k = 1) => {
    const first = !seen.has(n);
    seen.add(n);
    return `<g transform="translate(${x} ${y}) scale(${k})">${first ? `<g id="${n}">${art[n]}</g>` : `<use href="#${n}"/>`}</g>`;
  };

  const build = (file, W, narrow) => {
    const P = narrow ? 34 : 56,
      gap = 12,
      inner = W - 2 * P;
    const big = narrow ? 42 : 46,
      body = narrow ? 29 : 27,
      small = narrow ? 25 : 23,
      mono = narrow ? 23 : 27;
    seen.clear();
    let y = 0,
      out = '';
    const panel = (h, draw) => {
      out += `<rect y="${y}" width="${W}" height="${h}" rx="18" fill="${C.burgundy}"/>\n${draw(y)}\n`;
      y += h + gap;
    };
    const para = (s, x, top, max, size, lead, fill, face, track) => {
      const lines = T.wrap(s, max, size, face);
      return [text(lines, x, top + size, size, lead, fill, face, track), lines.length * lead];
    };
    const title = (s, top, max = inner) => para(s, P, top, max, big, big * 1.08, C.white, 'bold', -0.018);

    // 1. You ask.
    panel(narrow ? 236 : 210, (t) => {
      const x = narrow ? 212 : 290,
        k = narrow ? 0.8 : 0.9;
      return [
        put('you', narrow ? 8 : 40, t + (narrow ? 26 : 6), k),
        text(['You ask.'], x, t + (narrow ? 98 : 94), big, 0, C.white, 'bold', -0.018),
        text([ASK], x, t + (narrow ? 146 : 146), narrow ? 24 : 30, 0, C.butter, 'mono'),
      ].join('');
    });

    // 2. Three find the same bug.
    const head = 'Three of them find the same bug, without seeing each other’s answers.';
    const gloss = 'Without Codex installed, you save a setting. It works, and the script says it was refused.';
    const [, hh] = title(head, 0),
      [, gh] = para(gloss, 0, 0, inner, body, body * 1.35, C.white2);
    const top = 44 + hh + 20 + gh;
    if (narrow) {
      const rows = FOUND.map(([, , q]) => Math.max(176, 62 + T.wrap(q, W - 212 - P, body).length * body * 1.28));
      panel(top + rows.reduce((a, b) => a + b, 0) + 40, (t) => {
        let ry = t + top + 16,
          s = title(head, t + 38)[0] + para(gloss, P, t + 38 + hh + 18, inner, body, body * 1.35, C.white2)[0];
        FOUND.forEach(([n, name, q], i) => {
          s +=
            put(n, 8, ry - 8, 0.76) +
            text([name], 212, ry + 38, 32, 0, C.white, 'bold') +
            para(q, 212, ry + 52, W - 212 - P, body, body * 1.28, C.white2)[0];
          ry += rows[i];
        });
        return s;
      });
    } else {
      const cw = inner / 3;
      panel(
        top + 448,
        (t) =>
          title(head, t + 40)[0] +
          para(gloss, P, t + 40 + hh + 18, inner, body, body * 1.35, C.white2)[0] +
          FOUND.map(([n, name, q], i) => {
            const x = P + i * cw;
            return (
              put(n, x - 26, t + top + 8, 0.98) +
              text([name], x, t + top + 262, 32, 0, C.white, 'bold') +
              para(q, x, t + top + 276, cw - 36, body - 1, 35, C.white2)[0]
            );
          }).join(''),
      );
    }

    // 3. One objects.
    const ox = narrow ? 212 : 400;
    panel(
      narrow ? 232 : 250,
      (t) =>
        put('objector', narrow ? 2 : 80, t + (narrow ? 48 : 26), narrow ? 0.8 : 1) +
        para(
          narrow ? 'Grok objects.' : 'The fourth says it’s no bug.',
          ox,
          t + (narrow ? 34 : 46),
          W - ox - P,
          big,
          big * 1.08,
          C.white,
          'bold',
          -0.018,
        )[0] +
        (narrow ? '' : text(['Grok'], ox, t + 138, 32, 0, C.white, 'bold')) +
        para(OBJECTION, ox, t + (narrow ? 96 : 152), W - ox - P, body, body * 1.3, C.white2)[0],
    );

    // 4. The chair runs the code.
    panel(narrow ? 560 : 410, (t) => {
      const bw = narrow ? inner : 690,
        by = t + (narrow ? 150 : 116),
        lead = mono * 1.7;
      return [
        title('So Claude Code stops listening and runs it.', t + 40)[0],
        `<rect x="${P}" y="${by}" width="${bw}" height="${lead * 3 + 34}" rx="10" fill="${C.shadow}"/>`,
        text(RUN, P + 26, by + mono + 24, mono, lead, C.white, 'mono'),
        text(
          ['Saved, and reported as refused.', 'The bug is real. Objection overruled.'],
          P,
          by + lead * 3 + 34 + 46,
          body,
          body * 1.36,
          C.white2,
        ),
        put('overruled', narrow ? 170 : 790, narrow ? t + 385 : t + 100, narrow ? 0.8 : 1.2),
      ].join('');
    });

    // 5. The score.
    panel(narrow ? 250 : 220, (t) =>
      [
        put('you', narrow ? 8 : 40, t + (narrow ? 32 : 8), narrow ? 0.8 : 0.92),
        text(
          narrow ? ['17 claims.', '15 real bugs.'] : ['17 claims. 15 real bugs.'],
          narrow ? 212 : 290,
          t + (narrow ? 84 : 98),
          big,
          big * 1.08,
          C.white,
          'bold',
          -0.018,
        ),
        text(['You make the call.'], narrow ? 212 : 290, t + (narrow ? 182 : 150), narrow ? 34 : 38, 0, C.butter, 'bold', -0.012),
      ].join(''),
    );
    save(file, svg(W, y - gap, LABEL, out));
  };
  build('demo.svg', 1200, false);
  build('demo-narrow.svg', 620, true);
};
