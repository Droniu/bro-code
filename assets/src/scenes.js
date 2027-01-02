// Every scene: where the chairs stand, and where the camera is.
// yaw 0 faces the camera. pitch < 0 tips a chair back, roll +-88 lays it on its side.
// y: 1 paints a chair yellow. Yellow always means the user.
const base = { slots: [0, 0.145], th: [0.72, 0.3], light: [-0.55, 0.8, 0.62] };
const from = [0, 330, 620],
  yellow = { y: 1, th: [0.25, 0.08] };
const scene = (w, h, cam, chairs) => ({ ...base, w, h, cam: { from, to: [0, 30, 0], ...cam }, chairs });

module.exports = {
  // The argument: four models, and your empty chair.
  brawl: scene(1760, 900, { f: 2230, cx: 1108, cy: 334 }, [
    { x: -34, z: -40, yaw: 38 },
    { x: 37, z: -42, yaw: -36 },
    { x: 61, z: 35, yaw: 46, roll: 88 },
    { x: -52, z: 30, yaw: 118, pitch: -25 },
    { x: -28, z: 166, yaw: 173, ...yellow },
  ]),
  council: scene(1200, 280, { f: 1040, cx: 870, cy: 132 }, [
    { x: -84, z: 0, yaw: 62 },
    { x: -24, z: -30, yaw: 22, pitch: -22 },
    { x: 40, z: -14, yaw: -40 },
    { x: 108, z: 22, yaw: 40, roll: 88 },
  ]),
  consult: scene(1200, 280, { f: 1200, cx: 890, cy: 140 }, [
    { x: -50, z: 0, yaw: 62 },
    { x: 50, z: 14, yaw: -118 + 48, ...yellow },
  ]),
  design: scene(1200, 280, { f: 1080, cx: 880, cy: 138 }, [
    { type: 'sheet', x: -92, z: 0, yaw: 14 },
    { type: 'sheet', x: 0, z: 0, yaw: -4 },
    { type: 'sheet', x: 92, z: 0, yaw: -18 },
  ]),
  ship: scene(
    1200,
    280,
    { f: 1000, cx: 930, cy: 184 },
    [0, 1, 2, 3, 4].map((i) => ({ x: 0, z: i * 1.6, yaw: 34, lift: i * 11 })),
  ),
  'coderabbit-triage': scene(1200, 280, { f: 1000, cx: 890, cy: 146 }, [
    { x: -92, z: 10, yaw: 18 },
    { x: 0, z: -10, yaw: 196 },
    { type: 'bin', x: 92, z: 0 },
    { x: 92, z: 2, yaw: 30, roll: 172, lift: 24 },
  ]),
  'bro-mode': scene(1200, 280, { f: 1150, cx: 880, cy: 142 }, [
    { x: -24, z: 0, yaw: 52, pitch: -27 },
    { type: 'cooler', x: 62, z: 6, yaw: -14 },
  ]),

  // Single chairs for the demo strip, 260x230 each.
  seatA: scene(260, 230, { f: 1210, cx: 122, cy: 112 }, [{ x: 0, z: 0, yaw: 32 }]),
  seatB: scene(260, 230, { f: 1210, cx: 122, cy: 112 }, [{ x: 0, z: 0, yaw: 4 }]),
  seatC: scene(260, 230, { f: 1210, cx: 122, cy: 112 }, [{ x: 0, z: 0, yaw: -34 }]),
  objector: scene(260, 230, { f: 1210, cx: 122, cy: 112 }, [{ x: 0, z: 0, yaw: 50, pitch: -25 }]),
  overruled: scene(260, 230, { f: 1210, cx: 168, cy: 104 }, [{ x: 0, z: 0, yaw: 46, roll: 88 }]),
  you: scene(260, 230, { f: 1210, cx: 122, cy: 112 }, [{ x: 0, z: 0, yaw: 158, ...yellow }]),
};
