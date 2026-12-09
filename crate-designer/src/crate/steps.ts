// How a crate is packed by hand, step by step, from its plan: layer by layer from the floor up, the deck the layer stands on,
// what stands in its grooves, its parts, what closes the gaps beside them and what holds them down.
// The factory packet words and draws each step (screens/crate-sheet.ts, view/topdown.ts). Plain data in and out, no page.
import { and, capital, eighths } from '../format.ts'; // with their extensions, so Node's own test runner can load this file as it is
import type { Box, Piece } from '../schema/plan.schema';
import { layerOf } from './layout.ts';

export type Does = 'deck' | 'stand' | 'parts' | 'close' | 'hold';
/** One step: the pieces it puts in, the pieces already in its layer, and what to do in words. Layers count from 1, on the floor. */
export interface Step { layer: number; does: Does; title: string; says: string; pieces: Piece[]; before: Piece[] }

const DOES: Record<Piece['kind'], Does> = { deck: 'deck', slide: 'stand', cradle: 'stand', part: 'parts', wedges: 'close', packing: 'close', holddown: 'hold', bar: 'hold' };
const ORDER: Does[] = ['deck', 'stand', 'parts', 'close', 'hold'];
const SIDES = ['north', 'east', 'south', 'west'];

/** Items grouped by a key, in the order the keys first come. */
const group = <T>(items: T[], key: (item: T) => string) =>
  items.reduce((by, item) => by.set(key(item), [...(by.get(key(item)) ?? []), item]), new Map<string, T[]>());
/** The grooves pieces stand in, in number order: x1, x5 and x9. */
const grooves = (pieces: Piece[]) => and([...new Set(pieces.map((p) => p.groove!))].sort((a, b) => Number(a.slice(1)) - Number(b.slice(1))));
/** How many of each part: 2 × PART-003 and 3 × PART-001. */
const counted = (parts: Piece[]) => and([...group(parts, (p) => p.piece)].map(([code, list]) => `${list.length} × ${code}`));
/** Whether two pieces share any ground along axis k (0 east, 1 south), or touch on it. */
const meet = (a: Piece, b: Piece, k: number, by = 0) => a.at[k] <= b.at[k] + b.size[k] + by && b.at[k] <= a.at[k] + a.size[k] + by;
/** How far apart two pieces are on the floor plan. */
const apart = (a: Piece, b: Piece) => Math.hypot(...[0, 1].map((k) => Math.max(0, a.at[k] - b.at[k] - b.size[k], b.at[k] - a.at[k] - a.size[k])));

/** Which side of a part a piece is on, by where its middle is. */
function side(q: Piece, part: Piece) {
  const [x, y] = [0, 1].map((k) => q.at[k] + q.size[k] / 2);
  return x >= part.at[0] + part.size[0] ? 'east' : x <= part.at[0] ? 'west' : y >= part.at[1] + part.size[1] ? 'south' : 'north';
}

/** The gaps closed, side by side of the parts: each wedge pair with the packing behind it, or packing alone. East: 6 × w4 + ½ in. */
function closing(pieces: Piece[], parts: Piece[]) {
  const wedges = pieces.filter((p) => p.kind === 'wedges'), packs = pieces.filter((p) => p.kind === 'packing');
  const touch = (a: Piece, b: Piece) => meet(a, b, 0, 0.5) && meet(a, b, 1, 0.5);
  const each = [...wedges.map((w) => [w, packs.find((p) => touch(p, w))] as const), ...packs.filter((p) => !wedges.some((w) => touch(p, w))).map((p) => [p, undefined] as const)];
  const what = ([first, pack]: (typeof each)[0]) => (first.kind === 'wedges' ? `${first.piece}${pack ? ` + ${eighths(pack.thicknessIn!)} in` : ''}` : `${eighths(first.thicknessIn!)} in packing`);
  const nearest = (q: Piece) => parts.reduce((a, b) => (apart(q, b) < apart(q, a) ? b : a));
  const sides = group(each, ([q]) => (parts.length ? side(q, nearest(q)) : ''));
  return [...sides].sort(([a], [b]) => SIDES.indexOf(a) - SIDES.indexOf(b))
    .map(([where, list]) => `${where ? `${capital(where)}: ` : ''}${[...group(list, what)].map(([closer, all]) => `${all.length} × ${closer}`).join(', ')}.`).join(' ');
}

/** What a step says to do, from what it puts in, the parts of its layer, and the box. */
function says(does: Does, pieces: Piece[], parts: Piece[], box: Box, layer: number) {
  if (does === 'deck') return `Lay it flat on the slides of layer ${layer - 1}.`;
  if (does === 'stand') {
    const tall = (p: Piece) => (p.kind === 'cradle' ? '' : p.size[2] >= box.inside[2] - 0.5 ? ' full height' : ` cut to ${Math.round(p.size[2])} mm`);
    return `${[...group(pieces, (p) => `${p.piece}${tall(p)}`)].map(([what, list]) => `${what} in ${grooves(list)}`).join('; ')}.`;
  }
  if (does === 'parts') {
    const cradled = box.pieces.some((p) => p.kind === 'cradle' && parts.some((part) => meet(p, part, 0) && meet(p, part, 1)));
    return `${counted(parts)}${cradled ? ', in the cradles' : parts.length > 1 && parts.every((p) => p.bay) ? ', one to a bay' : ''}.`;
  }
  if (does === 'close') return closing(pieces, parts);
  const held = [...group(pieces.filter((p) => p.kind === 'holddown'), (p) => p.piece)].map(([code, list]) => `${code} on the cradles in ${grooves(list)}`);
  const bars = pieces.filter((p) => p.kind === 'bar').map((bar) => {
    const under = parts.filter((part) => meet(part, bar, 0) && meet(part, bar, 1));
    return `${bar.piece} bar in ${bar.groove}${under.length ? `, over ${counted(under)}` : ''}`;
  });
  return `${[...held, ...bars].join('; ')}.`;
}

const NAMES: Record<Exclude<Does, 'deck'>, (pieces: Piece[]) => string> = {
  stand: (pieces) => and([...new Set(pieces.map((p) => (p.kind === 'slide' ? 'slides' : 'cradles')))]),
  parts: () => 'parts',
  close: () => 'close the gaps',
  hold: () => 'hold down',
};

/** A crate's packing steps in order: each layer from the floor up, and in it the deck, the grooves, the parts, the gaps, the hold-downs. */
export function steps(box: Box): Step[] {
  const decks = box.pieces.filter((p) => p.kind === 'deck').map((p) => p.at[2]);
  const out: Step[] = [];
  for (let layer = 1; layer <= decks.length + 1; layer++) {
    const mine = box.pieces.filter((p) => layerOf(p, decks) === layer - 1), parts = mine.filter((p) => p.kind === 'part');
    for (const does of ORDER) {
      const pieces = mine.filter((p) => DOES[p.kind] === does);
      if (!pieces.length) continue;
      const first = !out.some((step) => step.layer === layer && step.does !== 'deck'); // the layer's number goes on its first step
      const title = does === 'deck' ? `Deck ${layer - 1}` : decks.length && first ? `Layer ${layer} · ${NAMES[does](pieces)}` : capital(NAMES[does](pieces));
      const before = mine.filter((p) => p.kind !== 'deck' && ORDER.indexOf(DOES[p.kind]) < ORDER.indexOf(does));
      out.push({ layer, does, title, says: says(does, pieces, parts, box, layer), pieces, before });
    }
  }
  return out;
}
