// One packing step from above (crate/steps.ts), for the factory packet: the crate's walls and grooves, what the layer already
// holds drawn pale, and what the step puts in inked over it. In the plan's own millimetres (x east, y south, from the inside
// north-west corner), so the drawing scales to whatever room the sheet gives it.
import { PITCH, WALL } from '../crate/box';
import type { Step } from '../crate/steps';
import { svg } from '../dom';
import type { Box, Piece } from '../schema/plan.schema';

// ink for paper: navy lines, yellow parts that still read in black and white, pale grey for what earlier steps put in
const INK = '#0b2c57', DIM = '#56687c', YELLOW = '#ffd400', GHOST = '#c9d2de', PACK = '#dce4ee', WALLS = '#f1f6fc', GRID = '#b9c7d9';
const HAIR = { 'vector-effect': 'non-scaling-stroke' }; // lines stay a pixel wide however small the drawing is

const rect = (p: Piece, attrs: Record<string, string | number>) => svg('rect', { x: p.at[0], y: p.at[1], width: p.size[0], height: p.size[1], ...HAIR, ...attrs });
const text = (x: number, y: number, size: number, words: string, attrs: Record<string, string | number> = {}) =>
  svg('text', { x, y, 'font-size': size, fill: DIM, 'text-anchor': 'middle', 'dominant-baseline': 'central', ...attrs }, words);

/** A part's number inside it, shrunk to fit; left off when even that is too small to read, as the step's words name it. */
function named(p: Piece, type: number) {
  const [w, d] = p.size, upright = d > w * 1.6, size = Math.min(type, (0.9 * (upright ? d : w)) / (p.piece.length * 0.62));
  const x = p.at[0] + w / 2, y = p.at[1] + d / 2;
  return size < type * 0.55 ? null : text(x, y, size, p.piece, { fill: INK, 'font-weight': 600, ...(upright && { transform: `rotate(-90 ${x} ${y})` }) });
}

/** A piece in ink, each kind as it reads on the sheet. */
function inked(p: Piece, type: number) {
  const [x, y] = p.at, [w, d] = p.size;
  if (p.kind === 'part') return svg('g', {}, rect(p, { fill: YELLOW, stroke: INK, 'stroke-width': 1.3 }), named(p, type));
  if (p.kind === 'wedges') return svg('g', {}, rect(p, { fill: '#fff', stroke: INK }), svg('line', { x1: x, y1: y + d, x2: x + w, y2: y, stroke: INK, ...HAIR })); // the pair, sliding on each other
  if (p.kind === 'packing' || p.kind === 'deck') return rect(p, { fill: PACK, stroke: INK });
  if (p.kind === 'bar') return rect(p, { fill: INK, 'fill-opacity': 0.35, stroke: INK, 'stroke-dasharray': '3 2' }); // lying across the parts' tops
  return rect(p, { fill: INK, stroke: INK }); // slides, cradles and hold-downs, standing in their grooves
}

/** One step of a crate drawn from above, with the numbers of the grooves it uses: x from the west wall, y from the north wall. */
export function drawStep(box: Box, step: Step) {
  const [L, W] = box.inside, [nx, ny] = box.cells, span = L + 2 * WALL;
  const type = span / 15, left = type * 2.2, top = type * 1.5; // labels in step with the drawing, and room for them above and to the left
  const used = [...new Set(step.pieces.map((p) => p.groove).filter((g): g is string => !!g))];
  return svg('svg', { viewBox: `${-WALL - left} ${-WALL - top} ${span + left} ${W + 2 * WALL + top}`, 'font-family': 'IBM Plex Mono, monospace', role: 'img', 'aria-label': step.says },
    svg('rect', { x: -WALL, y: -WALL, width: span, height: W + 2 * WALL, fill: WALLS, stroke: INK, 'stroke-width': 1.3, ...HAIR }),
    svg('rect', { x: 0, y: 0, width: L, height: W, fill: '#fff', stroke: INK, ...HAIR }),
    ...Array.from({ length: nx - 1 }, (_, i) => svg('line', { x1: (i + 1) * PITCH, y1: 0, x2: (i + 1) * PITCH, y2: W, stroke: GRID, 'stroke-dasharray': '2 2', ...HAIR })),
    ...Array.from({ length: ny - 1 }, (_, j) => svg('line', { x1: 0, y1: (j + 1) * PITCH, x2: L, y2: (j + 1) * PITCH, stroke: GRID, 'stroke-dasharray': '2 2', ...HAIR })),
    ...step.before.map((p) => rect(p, { fill: GHOST, 'fill-opacity': 0.8 })),
    ...step.pieces.map((p) => inked(p, type)),
    step.does === 'deck' && text(L / 2, W / 2, type * 1.2, step.title.toLowerCase(), { fill: INK, 'font-weight': 600 }),
    ...used.map((g) => (g[0] === 'x' ? text(Number(g.slice(1)) * PITCH, -WALL - top / 2, type, g) : text(-WALL - left / 2, Number(g.slice(1)) * PITCH, type, g))),
  );
}
