// Crate design engine: plain functions, no three.js, so it runs and is tested on its own.
// Units: millimetres and kilograms. Axes: x = crate length, y = up (0 = ground), z = crate width.
// The crate is centred on x = 0, z = 0. Every piece of wood is an axis-aligned box.

export type Vec3 = [number, number, number];
export type Support = 'blocks' | 'cradles';

export const PROFILE_STEP = 10; // mm between Part.profile samples

export interface Part {
  name: string;
  size: Vec3; // bounding box of one part, already upright (Y up), mm
  massKg: number; // supplied by the user; never derived from the mesh
  profile?: number[]; // optional: part radius every PROFILE_STEP mm along its longest horizontal axis
}

export interface Options {
  qty: number;
  clearance: number; // gap between a part and the wood holding it, mm
  support: Support | 'auto';
  across: number; // parts side by side across the width; 0 = automatic
}

// Actual (not nominal) lumber sizes: t = thickness, w = width, mm. w = 0 means plywood sheet.
// ponytail: placeholder prices (USD per metre of lumber, per m² of plywood); swap in the shop's price list.
export const STOCK = {
  '4x4': { label: '4x4', t: 89, w: 89, price: 9.5, kgM3: 450 },
  '2x4': { label: '2x4', t: 38, w: 89, price: 3.5, kgM3: 450 },
  '2x6': { label: '2x6', t: 38, w: 140, price: 5.5, kgM3: 450 },
  '2x8': { label: '2x8', t: 38, w: 184, price: 8, kgM3: 450 },
  '2x10': { label: '2x10', t: 38, w: 235, price: 10, kgM3: 450 },
  '2x12': { label: '2x12', t: 38, w: 286, price: 12, kgM3: 450 },
  '1x4': { label: '1x4', t: 19, w: 89, price: 2.5, kgM3: 450 },
  ply12: { label: '12 mm plywood', t: 12, w: 0, price: 14, kgM3: 550 },
  ply18: { label: '18 mm plywood', t: 18, w: 0, price: 20, kgM3: 550 },
} as const;
export type StockName = keyof typeof STOCK;
const BOARDS_BY_WIDTH: StockName[] = ['2x4', '2x6', '2x8', '2x10', '2x12'];

export const STEPS = ['Skids', 'Floor', 'Supports', 'Load parts', 'Walls', 'Hold-downs', 'Lid'];
export const STEP = { skids: 0, floor: 1, supports: 2, load: 3, walls: 4, holddowns: 5, lid: 6 } as const;

export interface Member {
  kind: 'skid' | 'floor' | 'block' | 'cradle' | 'stop' | 'wall' | 'cleat' | 'holddown' | 'lid';
  stock: StockName;
  size: Vec3;
  pos: Vec3; // centre of the box
  step: number; // index into STEPS
  notches?: { z: number; depth: number }[]; // cradles only: 90° V-notches cut down from the top edge
}

export interface Placement {
  pos: Vec3; // centre of the part's bounding box
  yaw: 0 | 90; // turn about the vertical axis, degrees
}

export interface CrateDesign {
  support: Support;
  grid: { nx: number; nz: number }; // parts along the length × across the width
  placements: Placement[];
  members: Member[];
  inner: Vec3;
  outer: Vec3;
  floorY: number; // top of the floor, where the inside starts
  summary: {
    netKg: number;
    tareKg: number;
    grossKg: number;
    pieces: number;
    screws: number;
    costUsd: number;
    skids: number;
    warnings: string[];
  };
}

const SKID = 89, FLOOR = 18, PLY = 12, CLEAT_T = 19, CLEAT_W = 89, BLOCK_T = 38, BLOCK_H = 89, BAR_W = 89;
const WALL = PLY + CLEAT_T; // wall thickness: plywood plus the cleats outside it
const TOP_GAP = 12; // air between the hold-downs and the lid
const MAX_SPAN = 600; // most space allowed between skids, or between cleats

const spread = (a: number, b: number, n: number) =>
  Array.from({ length: n }, (_, i) => (n === 1 ? (a + b) / 2 : a + ((b - a) * i) / (n - 1)));
// how many 89 mm wide pieces to spread over `span` so the gaps stay under MAX_SPAN
const countFor = (span: number) => Math.max(2, 1 + Math.ceil((span - 89) / MAX_SPAN));

/** Long, and about as tall as it is wide: treat it as round (a shaft) and rest it in cradles. */
export function looksRound([x, y, z]: Vec3) {
  const long = Math.max(x, z), cross = Math.min(x, z);
  return long >= 3 * cross && Math.abs(y - cross) <= 0.15 * Math.max(y, cross);
}

interface Grid { yaw: 0 | 90; fx: number; fz: number; nx: number; nz: number; L: number; W: number; score: number }

/** Smallest floor area, slightly favouring square-ish crates, long side along x. */
function chooseGrid(shapes: { yaw: 0 | 90; fx: number; fz: number }[], qty: number, across: number, wallGap: number, partGap: number) {
  const all: Grid[] = [];
  for (const s of shapes)
    for (let nz = 1; nz <= qty; nz++) {
      if (across && nz !== across) continue;
      const nx = Math.ceil(qty / nz);
      const L = nx * s.fx + (nx - 1) * partGap + 2 * wallGap;
      const W = nz * s.fz + (nz - 1) * partGap + 2 * wallGap;
      all.push({ ...s, nx, nz, L, W, score: L * W * (1 + 0.05 * (Math.max(L, W) / Math.min(L, W) - 1)) });
    }
  const pool = all.filter((g) => g.L >= g.W);
  return (pool.length ? pool : all).reduce((a, b) => (b.score < a.score ? b : a));
}

export function designCrate(part: Part, o: Options): CrateDesign {
  if (!Number.isInteger(o.qty) || o.qty < 1) throw new Error('Quantity must be a whole number, 1 or more.');
  if (!(o.clearance >= 0)) throw new Error('Clearance must be 0 mm or more.');
  if (!(part.massKg > 0)) throw new Error('Enter the mass of one part.');
  if (!part.size.every((v) => v > 0)) throw new Error('The part has no size. Check the model and its units.');

  const [sx, h, sz] = part.size;
  const support: Support = o.support === 'auto' ? (looksRound(part.size) ? 'cradles' : 'blocks') : o.support;
  const c = o.clearance;
  const wallGap = BLOCK_T + c, partGap = BLOCK_T + 2 * c; // room for a block plus clearance
  const yaws: (0 | 90)[] = support === 'cradles' ? [sx >= sz ? 0 : 90] : [0, 90];
  const shapes = yaws.map((yaw) => ({ yaw, fx: yaw ? sz : sx, fz: yaw ? sx : sz }));
  const g = chooseGrid(shapes, o.qty, Math.min(o.across, o.qty), wallGap, partGap);
  const { nx, nz, fx, fz } = g;
  const Lin = g.L, Win = g.W;
  const yF = SKID + FLOOR;

  const used = (i: number, j: number) => i >= 0 && i < nx && i * nz + j < o.qty;
  const cellX = (i: number) => -Lin / 2 + wallGap + fx / 2 + i * (fx + partGap);
  const cellZ = (j: number) => -Win / 2 + wallGap + fz / 2 + j * (fz + partGap);
  // centre of the wood in gap k (gap 0 is against the near wall, gap n against the far wall)
  const gapX = (k: number) => (k === 0 ? -Lin / 2 : cellX(k - 1) + fx / 2 + c) + BLOCK_T / 2;
  const gapZ = (k: number) => (k === 0 ? -Win / 2 : cellZ(k - 1) + fz / 2 + c) + BLOCK_T / 2;

  const members: Member[] = [];
  const warnings: string[] = [];
  const add = (kind: Member['kind'], stock: StockName, size: Vec3, pos: Vec3, step: number, notches?: Member['notches']) =>
    members.push(notches ? { kind, stock, size, pos, step, notches } : { kind, stock, size, pos, step });
  const boardFor = (height: number): StockName => {
    const s = BOARDS_BY_WIDTH.find((b) => STOCK[b].w >= height);
    if (!s) warnings.push(`A support must be ${Math.round(height)} mm tall, more than a 2x12: stack boards or add a sub-base.`);
    return s ?? '2x12';
  };

  // ---- inside: hold the parts still ----
  let partY: number;
  let holdTop = 0;
  if (support === 'blocks') {
    partY = yF + h / 2;
    // rails along the length in every gap across the width…
    for (let k = 0; k <= nz; k++) add('block', '2x4', [Lin, BLOCK_H, BLOCK_T], [0, yF + BLOCK_H / 2, gapZ(k)], STEP.supports);
    // …and short blocks between the rails, in the gaps along the length
    for (let j = 0; j < nz; j++)
      for (let k = 0; k <= nx; k++)
        if (used(k - 1, j) || used(k, j))
          add('block', '2x4', [BLOCK_T, BLOCK_H, fz], [gapX(k), yF + BLOCK_H / 2, cellZ(j)], STEP.supports);
    for (let i = 0; i < nx; i++) add('holddown', '2x4', [BAR_W, BLOCK_T, Win], [cellX(i), yF + h + BLOCK_T / 2, 0], STEP.holddowns);
    holdTop = yF + h + BLOCK_T;
  } else {
    const R = Math.max(h, fz) / 2;
    const prof = part.profile;
    // largest part radius between a0 and a1 (measured from the part's centre along its length)
    const rAt = (a0: number, a1: number) => {
      if (!prof?.length) return R;
      let r = 0;
      const b0 = Math.max(0, Math.floor((a0 + fx / 2) / PROFILE_STEP));
      const b1 = Math.min(prof.length - 1, Math.floor((a1 + fx / 2) / PROFILE_STEP));
      for (let b = b0; b <= b1; b++) r = Math.max(r, prof[b]);
      return r || R;
    };
    // cradles start 20% in from each end (where a bar on two supports sags least); one more per 800 mm
    const at = spread(-0.3 * fx, 0.3 * fx, Math.max(2, 1 + Math.ceil(fx / 800)));
    const rs = at.map((a) => rAt(a - BLOCK_T / 2, a + BLOCK_T / 2));
    // a round part in a 90° V sits r·√2 above the V's point; keep a board's thickness of wood under the point
    partY = Math.max(yF + BLOCK_T + Math.max(...rs) * Math.SQRT2, yF + R + c);
    const rows = Array.from({ length: nz }, (_, j) => cellZ(j));
    for (let i = 0; i < nx; i++)
      at.forEach((a, n) => {
        const top = partY - rs[n] * (Math.SQRT2 - 1); // notch depth = r, so the V's sides touch the part
        const notches = rows.map((z) => ({ z, depth: rs[n] }));
        add('cradle', boardFor(top - yF), [BLOCK_T, top - yF, Win], [cellX(i) + a, yF + (top - yF) / 2, 0], STEP.supports, notches);
        const rTop = rAt(a - BAR_W / 2, a + BAR_W / 2);
        add('holddown', '2x4', [BAR_W, BLOCK_T, Win], [cellX(i) + a, partY + rTop + BLOCK_T / 2, 0], STEP.holddowns);
        holdTop = Math.max(holdTop, partY + rTop + BLOCK_T);
      });
    // end stops keep the part from sliding lengthways; they reach up to its centre line
    const stopH = partY - yF;
    for (let j = 0; j < nz; j++)
      for (let k = 0; k <= nx; k++)
        if (used(k - 1, j) || used(k, j))
          add('stop', boardFor(stopH), [BLOCK_T, stopH, fz], [gapX(k), yF + stopH / 2, cellZ(j)], STEP.supports);
  }

  const placements: Placement[] = [];
  for (let i = 0; i < nx; i++)
    for (let j = 0; j < nz; j++) if (used(i, j)) placements.push({ pos: [cellX(i), partY, cellZ(j)], yaw: g.yaw });

  // ---- shell: skids, floor, walls, lid ----
  const Hin = holdTop + TOP_GAP - yF;
  const top = yF + Hin;
  const Lout = Lin + 2 * WALL, Wout = Win + 2 * WALL;
  const sideL = Lin + 2 * PLY; // side walls cover the edges of the end walls
  const midY = yF + Hin / 2;
  const railYs = Hin >= 2 * CLEAT_W ? [yF + CLEAT_W / 2, top - CLEAT_W / 2] : [midY];

  const skidZ = spread(-Wout / 2 + SKID / 2, Wout / 2 - SKID / 2, countFor(Wout));
  for (const z of skidZ) add('skid', '4x4', [Lout, SKID, SKID], [0, SKID / 2, z], STEP.skids);
  add('floor', 'ply18', [Lout, FLOOR, Wout], [0, SKID + FLOOR / 2, 0], STEP.floor);

  for (const s of [-1, 1]) {
    add('wall', 'ply12', [sideL, Hin, PLY], [0, midY, s * (Win / 2 + PLY / 2)], STEP.walls);
    const zc = s * (Win / 2 + PLY + CLEAT_T / 2);
    for (const y of railYs) add('cleat', '1x4', [sideL, CLEAT_W, CLEAT_T], [0, y, zc], STEP.walls);
    if (Hin > 2 * CLEAT_W)
      for (const x of spread(-sideL / 2 + CLEAT_W / 2, sideL / 2 - CLEAT_W / 2, countFor(sideL)))
        add('cleat', '1x4', [CLEAT_W, Hin - 2 * CLEAT_W, CLEAT_T], [x, midY, zc], STEP.walls);

    add('wall', 'ply12', [PLY, Hin, Win], [s * (Lin / 2 + PLY / 2), midY, 0], STEP.walls);
    const xc = s * (Lin / 2 + PLY + CLEAT_T / 2);
    for (const y of railYs) add('cleat', '1x4', [CLEAT_T, CLEAT_W, Wout], [xc, y, 0], STEP.walls);
    if (Hin > 2 * CLEAT_W)
      for (const z of spread(-Wout / 2 + CLEAT_W / 2, Wout / 2 - CLEAT_W / 2, countFor(Wout)))
        add('cleat', '1x4', [CLEAT_T, Hin - 2 * CLEAT_W, CLEAT_W], [xc, midY, z], STEP.walls);
  }

  add('lid', 'ply12', [Lout, PLY, Wout], [0, top + PLY / 2, 0], STEP.lid);
  const ly = top + PLY + CLEAT_T / 2;
  for (const s of [-1, 1]) add('cleat', '1x4', [Lout, CLEAT_T, CLEAT_W], [0, ly, s * (Wout / 2 - CLEAT_W / 2)], STEP.lid);
  for (const x of spread(-Lout / 2 + CLEAT_W / 2, Lout / 2 - CLEAT_W / 2, countFor(Lout)))
    add('cleat', '1x4', [CLEAT_W, CLEAT_T, Wout - 2 * CLEAT_W], [x, ly, 0], STEP.lid);

  // ---- summary ----
  let tareKg = 0, costUsd = 0, screws = 0;
  for (const m of members) {
    const [a, b, t] = [...m.size].sort((p, q) => q - p);
    const s = STOCK[m.stock];
    tareKg += ((a * b * t) / 1e9) * s.kgM3;
    // ponytail: fastener counts are a rule of thumb (a screw per 150 mm of plywood edge, 2 + 1 per 300 mm of board), not a nailing schedule
    if (s.w === 0) {
      costUsd += ((a * b) / 1e6) * s.price;
      screws += Math.ceil((2 * (a + b)) / 150);
      if (a > 2440 || b > 1220) warnings.push('A plywood panel is bigger than one 1220 × 2440 mm sheet: join two sheets over a cleat.');
    } else {
      costUsd += (a / 1000) * s.price;
      screws += 2 + Math.floor(a / (m.kind === 'skid' ? 400 : 300));
    }
  }
  const netKg = o.qty * part.massKg;
  if (netKg <= 25 && Math.max(...part.size) <= 600)
    warnings.push('Small and light: a heavy-duty cardboard box may be cheaper than a crate.');
  if (netKg > 1800) warnings.push('Over 1,800 kg of parts: beyond the ASTM D6039 crate range, needs an engineered crate.');

  return {
    support,
    grid: { nx, nz },
    placements,
    members,
    inner: [Lin, Hin, Win],
    outer: [Lout, top + PLY + CLEAT_T, Wout],
    floorY: yF,
    summary: {
      netKg,
      tareKg,
      grossKg: netKg + tareKg,
      pieces: members.length,
      screws,
      costUsd,
      skids: skidZ.length,
      warnings: [...new Set(warnings)],
    },
  };
}

/** Group identical pieces per build step: "3 × 2x4, 488 mm, ripped to 82 mm, 1 V-notch". */
export function cutList(members: Member[]) {
  const rows = new Map<string, { step: number; stock: StockName; cut: string; qty: number }>();
  for (const m of members) {
    const [a, b] = [...m.size].sort((p, q) => q - p).map((v) => Math.round(v));
    const s = STOCK[m.stock];
    let cut = s.w === 0 ? `${a} × ${b} mm` : `${a} mm`;
    if (s.w && b < s.w - 1) cut += `, ripped to ${b} mm`;
    if (m.notches) cut += `, ${m.notches.length} V-notch${m.notches.length > 1 ? 'es' : ''}`;
    const key = `${m.step}|${m.stock}|${cut}`;
    const row = rows.get(key);
    if (row) row.qty++;
    else rows.set(key, { step: m.step, stock: m.stock, cut, qty: 1 });
  }
  return [...rows.values()];
}
