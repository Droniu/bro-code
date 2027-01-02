const fs = require('fs');
module.exports = (file) => {
  const b = fs.readFileSync(file),
    T = {};
  for (let i = 0; i < b.readUInt16BE(4); i++) {
    const o = 12 + i * 16;
    T[b.toString('latin1', o, o + 4)] = b.readUInt32BE(o + 8);
  }
  const upm = b.readUInt16BE(T.head + 18),
    lf = b.readInt16BE(T.head + 50),
    nh = b.readUInt16BE(T.hhea + 34);
  let cm;
  {
    const n = b.readUInt16BE(T.cmap + 2);
    for (let i = 0; i < n; i++) {
      const o = T.cmap + b.readUInt32BE(T.cmap + 8 + i * 8);
      if (b.readUInt16BE(o) == 4) cm = o;
    }
  }
  const gid = (c) => {
    const sc = b.readUInt16BE(cm + 6) / 2;
    for (let i = 0; i < sc; i++) {
      const e = b.readUInt16BE(cm + 14 + i * 2);
      if (c <= e) {
        const s = b.readUInt16BE(cm + 16 + sc * 2 + i * 2);
        if (c < s) return 0;
        const d = b.readInt16BE(cm + 16 + sc * 4 + i * 2),
          ro = cm + 16 + sc * 6 + i * 2,
          r = b.readUInt16BE(ro);
        return r ? (b.readUInt16BE(ro + r + (c - s) * 2) + d) & 65535 : (c + d) & 65535;
      }
    }
    return 0;
  };
  const adv = (g) => b.readUInt16BE(T.hmtx + 4 * Math.min(g, nh - 1));
  const loca = (g) => (lf ? b.readUInt32BE(T.loca + 4 * g) : 2 * b.readUInt16BE(T.loca + 2 * g));
  const gl = (g) => {
    let o = T.glyf + loca(g);
    if (loca(g) == loca(g + 1)) return [];
    const n = b.readInt16BE(o);
    o += 10;
    if (n < 0) {
      const r = [];
      let fl;
      do {
        fl = b.readUInt16BE(o);
        const gi = b.readUInt16BE(o + 2);
        o += 4;
        let dx, dy;
        if (fl & 1) {
          dx = b.readInt16BE(o);
          dy = b.readInt16BE(o + 2);
          o += 4;
        } else {
          dx = b.readInt8(o);
          dy = b.readInt8(o + 1);
          o += 2;
        }
        if (fl & 8) o += 2;
        else if (fl & 64) o += 4;
        else if (fl & 128) o += 8;
        for (const c of gl(gi)) r.push(c.map((p) => ({ ...p, x: p.x + dx, y: p.y + dy })));
      } while (fl & 32);
      return r;
    }
    const ends = [];
    for (let i = 0; i < n; i++) {
      ends.push(b.readUInt16BE(o));
      o += 2;
    }
    o += 2 + b.readUInt16BE(o);
    const N = ends[n - 1] + 1,
      F = [];
    while (F.length < N) {
      const f = b[o++];
      F.push(f);
      if (f & 8) {
        let r = b[o++];
        while (r--) F.push(f);
      }
    }
    const rd = (s, m) => {
      let v = 0;
      return F.map((f) => {
        if (f & s) {
          const d = b[o++];
          v += f & m ? d : -d;
        } else if (!(f & m)) {
          v += b.readInt16BE(o);
          o += 2;
        }
        return v;
      });
    };
    const X = rd(2, 16),
      Y = rd(4, 32);
    const r = [];
    let s = 0;
    for (const e of ends) {
      r.push(F.slice(s, e + 1).map((f, i) => ({ x: X[s + i], y: Y[s + i], on: f & 1 })));
      s = e + 1;
    }
    return r;
  };
  return { upm, gid, adv, gl, width: (s) => [...s].reduce((a, c) => a + adv(gid(c.charCodeAt(0))), 0) / upm };
};
