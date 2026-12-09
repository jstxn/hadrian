// The stock box a plan packs into, as plain numbers: its sizes and its boards, which the 3D view draws and the figures weigh.
import type { Box } from '../schema/plan.schema';
import { MADE_OF, type MaterialId, weigh } from './materials';

export type Vec = [number, number, number];

const IN = 25.4, BOARD = 0.75 * IN, SLOT = BOARD + 1, CLEAT = 0.5 * IN, PLY = 0.5 * IN, SKID = 89;
export const PITCH = 4 * IN;
export const WALL = CLEAT + PLY; // a wall's plywood and the cleats inside it
export const GROUND = -BOARD - SKID; // where the skids stand, below the box's inside floor

/** The stock box's boards, each [low corner, size], as drawBox draws them and `packaging` weighs them. */
export function boards(box: Box) {
  const [L, W, H] = box.inside, [nx, ny] = box.cells;
  // the wood between the slots along one wall: from lo to hi, less a slot at each of the n - 1 grid lines
  const strips = (n: number, lo: number, hi: number) =>
    Array.from({ length: n }, (_, i) => [i ? i * PITCH + SLOT / 2 : lo, i < n - 1 ? (i + 1) * PITCH - SLOT / 2 : hi]);
  const skids = Math.max(2, 1 + Math.ceil((W + 2 * WALL - SKID) / 600));
  const board = (at: Vec, size: Vec): [Vec, Vec] => [at, size];
  return {
    floor: board([-WALL, -WALL, -BOARD], [L + 2 * WALL, W + 2 * WALL, BOARD]),
    skids: Array.from({ length: skids }, (_, i) => board([-WALL, -WALL + (i * (W + 2 * WALL - SKID)) / (skids - 1), GROUND], [L + 2 * WALL, SKID, SKID])),
    walls: [...[-WALL, W + CLEAT].map((y) => board([-WALL, y, 0], [L + 2 * WALL, PLY, H])), ...[-WALL, L + CLEAT].map((x) => board([x, -CLEAT, 0], [PLY, W + 2 * CLEAT, H]))],
    cleats: [
      ...[-CLEAT, W].flatMap((y) => strips(nx, -CLEAT, L + CLEAT).map(([a, b]) => board([a, y, 0], [b - a, CLEAT, H]))),
      ...[-CLEAT, L].flatMap((x) => strips(ny, 0, W).map(([a, b]) => board([x, a, 0], [CLEAT, b - a, H]))),
    ],
    lid: board([-WALL, -WALL, H], [L + 2 * WALL, W + 2 * WALL, BOARD]),
  };
}

/** A crate as it ships, in kg: the customer's parts, what packs them (the box and its pieces), and the two together. */
export function weight(box: Box) {
  const packed = packaging(box), packing = packed.box + packed.pieces;
  return { parts: box.netKg, packing, gross: box.netKg + packing };
}

/** What the packaging weighs, each board and piece by what it is made of: the stock box with its lid, and every packing piece in it. */
export function packaging(box: Box) {
  const b = boards(box), made = (list: [Vec, Vec][], material: MaterialId) => list.reduce((kg, [, size]) => kg + weigh(material, size), 0);
  return {
    box: made([b.floor], MADE_OF.floor) + made([b.lid], MADE_OF.lid) + made(b.walls, MADE_OF.wall) + made(b.skids, MADE_OF.skid) + made(b.cleats, MADE_OF.cleat),
    pieces: box.pieces.reduce((kg, p) => (p.kind === 'part' ? kg : kg + weigh(MADE_OF[p.kind], p.size)), 0),
  };
}
