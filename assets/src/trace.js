// trace binary mask -> svg path (units = px at scale 1)
exports.trace = (mask, W, H, sc, ox = 0, oy = 0, minA = 3, tol = 0.13, sig = 2) => {
  const at = (x, y) => x >= 0 && y >= 0 && x < W && y < H && mask[y * W + x];
  const seen = new Uint8Array((W + 1) * (H + 1));
  let out = '';
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      if (!(at(x, y) && !at(x, y - 1)) || seen[y * (W + 1) + x]) continue;
      // walk boundary with filled on right, starting along top edge going +x
      let px = x,
        py = y,
        d = 0;
      const P = [];
      const DX = [1, 0, -1, 0],
        DY = [0, 1, 0, -1];
      do {
        if (d == 0) seen[py * (W + 1) + px] = 1;
        P.push([px + DX[d] / 2, py + DY[d] / 2]);
        px += DX[d];
        py += DY[d];
        // cells ahead-left / ahead-right
        const al = [
            [px, py - 1],
            [px, py],
            [px - 1, py],
            [px - 1, py - 1],
          ][d],
          ar = [
            [px, py],
            [px - 1, py],
            [px - 1, py - 1],
            [px, py - 1],
          ][d];
        const L = at(...al),
          R = at(...ar);
        if (!R) d = (d + 1) & 3;
        else if (L) d = (d + 3) & 3;
      } while (!(px == x && py == y && d == 0));
      let A = 0;
      const n = P.length;
      for (let i = 0; i < n; i++) {
        const a = P[i],
          b = P[(i + 1) % n];
        A += a[0] * b[1] - b[0] * a[1];
      }
      if (Math.abs(A) / 2 / sc / sc < minA) continue;
      const rad = Math.ceil(sig * 2.5),
        K = [];
      let ks = 0;
      for (let i = -rad; i <= rad; i++) {
        const v = Math.exp((-i * i) / 2 / sig / sig);
        K.push(v);
        ks += v;
      }
      const edge = (p) => p[0] < 1 || p[1] < 1 || p[0] > W - 1 || p[1] > H - 1;
      const Q = P.map((p, i) => {
        if (n < rad * 3 || edge(p)) return p;
        let a = 0,
          b = 0;
        for (let k = -rad; k <= rad; k++) {
          const q = P[(i + k + n * 9) % n];
          a += q[0] * K[k + rad];
          b += q[1] * K[k + rad];
        }
        return [a / ks, b / ks];
      }).map((p) => [p[0] / sc + ox, p[1] / sc + oy]);
      // DP
      const keep = new Uint8Array(n);
      const h = n >> 1;
      keep[0] = keep[h] = 1;
      const Q2 = [...Q, Q[0]];
      const st = [
        [0, h],
        [h, n],
      ];
      while (st.length) {
        const [a, b] = st.pop();
        let m = 0,
          mi = -1;
        const A = Q2[a],
          B = Q2[b],
          dx = B[0] - A[0],
          dy = B[1] - A[1],
          l = Math.hypot(dx, dy) || 1e-9;
        for (let i = a + 1; i < b; i++) {
          const e = Math.abs((Q2[i][0] - A[0]) * dy - (Q2[i][1] - A[1]) * dx) / l;
          if (e > m) {
            m = e;
            mi = i;
          }
        }
        if (m > tol) {
          keep[mi] = 1;
          st.push([a, mi], [mi, b]);
        }
      }
      const V = Q.filter((_, i) => keep[i]).map((p) => p.map((v) => Math.round(v * 10)));
      let s = `M${V[0][0] / 10} ${V[0][1] / 10}l`,
        prev = V[0],
        first = true;
      for (let i = 1; i < V.length; i++) {
        const a = (V[i][0] - prev[0]) / 10,
          b = (V[i][1] - prev[1]) / 10;
        const f = (v) => String(v).replace(/^(-?)0\./, '$1.');
        s += (first || a < 0 ? '' : ' ') + f(a) + (b < 0 ? '' : ' ') + f(b);
        prev = V[i];
        first = false;
      }
      out += s + 'z';
    }
  return out;
};
