/**
 * Where a crate's packing presses on packing, standing still: a deck on the slides under it, and each slide on what it stands on.
 * Parts carry nothing from above, by design (each deck rests on slides cut taller than the parts), so they get no patches.
 *
 * shortcut: a stand-in, not the load model: each bit of load on a deck goes two ways to the slides round its cell by the
 * Grashof-Rankine split, then by the lever rule to the slides either side, spreading 45° through the deck along them; the deck
 * takes no bending and the densities are guesses. Replace with the load model's patches once it is checked.
 */
import type { Box, Piece } from '../schema/plan.schema';
import { layerOf } from './layout';
import { MADE_OF, weigh } from './materials';

const T = 19.05, BIN = 10, G = 9.81; // mm: a slide's thickness and a patch's length along it; m/s²

/** A patch on the face it presses, in layout axes (mm), and its pressure in kPa; layer 0 is the floor's. */
export type Patch = { layer: number; rect: [number, number, number, number]; z: number; kpa: number };

export function contacts(box: Box, mass: Record<string, number>): Patch[] {
  const decks = box.pieces.filter((p) => p.kind === 'deck').sort((a, b) => a.at[2] - b.at[2]);
  const deckZ = decks.map((d) => d.at[2]);
  const layer = (p: Piece) => layerOf(p, deckZ); // as the view counts: a deck goes with the layer it carries
  const across = (p: Piece) => Math.abs(p.size[0] - T) < 0.1; // runs along y
  const run = (p: Piece) => (across(p) ? [p.at[1], p.size[1]] : [p.at[0], p.size[0]]); // where it starts along itself, and how long
  const slides = box.pieces.filter((p) => p.kind === 'slide');
  const top = new Map(slides.map((p) => [p, new Array<number>(Math.floor(run(p)[1] / BIN) + 1).fill(0)])); // kg on each 10 mm of its top edge
  const own = (p: Piece) => weigh(MADE_OF.slide, p.size) / top.get(p)!.length;
  type Line = [number, Piece];
  /** The support lines either side of v, each with its share by the lever rule, and the span between them (0 past the last). */
  const sides = (lines: Line[], v: number): [number, [Piece, number][]] => {
    const lo = lines.filter(([c]) => c <= v).at(-1), hi = lines.find(([c]) => c > v);
    if (lo && hi) return [hi[0] - lo[0], [[lo[1], (hi[0] - v) / (hi[0] - lo[0])], [hi[1], (v - lo[0]) / (hi[0] - lo[0])]]];
    const near = lo ?? hi;
    return [0, near ? [[near[1], 1]] : []];
  };
  for (let j = decks.length - 1; j >= 0; j--) { // from the top down: deck j stands on layer j's slides and carries layer j + 1
    const d = decks[j];
    const under = slides.filter((p) => layer(p) === j && Math.abs(p.at[2] + p.size[2] - d.at[2]) < 0.5); // every slide that reaches it, both ways
    const xs = under.filter(across).map((p): Line => [p.at[0] + T / 2, p]).sort((a, b) => a[0] - b[0]);
    const ys = under.filter((p) => !across(p)).map((p): Line => [p.at[1] + T / 2, p]).sort((a, b) => a[0] - b[0]);
    const bits: [number, number, number][] = []; // x, y, kg: what rests on the deck, in small pieces
    const grid = (p: Piece, nx: number, ny: number, kg: number) => {
      for (let a = 0; a < nx; a++) for (let b = 0; b < ny; b++) bits.push([p.at[0] + ((a + 0.5) * p.size[0]) / nx, p.at[1] + ((b + 0.5) * p.size[1]) / ny, kg / nx / ny]);
    };
    for (const p of box.pieces) if (p.kind === 'part' && layer(p) === j + 1) grid(p, Math.max(1, Math.floor(p.size[0] / 20)), Math.max(1, Math.floor(p.size[1] / 20)), mass[p.piece]);
    for (const p of slides) {
      if (layer(p) !== j + 1) continue;
      const [start, length] = run(p), bins = top.get(p)!; // a slide of the layer above stands on this deck: its foot, 10 mm at a time
      bins.forEach((kg, n) => {
        const s = start + ((n + 0.5) * length) / bins.length;
        bits.push(across(p) ? [p.at[0] + T / 2, s, kg + own(p)] : [s, p.at[1] + T / 2, kg + own(p)]);
      });
    }
    grid(d, 50, 50, weigh(MADE_OF.deck, d.size)); // its own weight
    const put = (p: Piece, along: number, kg: number) => { // spread 45° through the deck: its thickness either side, along the slide
      const [start] = run(p), bins = top.get(p)!, bin = (v: number) => Math.max(0, Math.min(bins.length - 1, Math.floor((v - start) / BIN)));
      const [first, last] = [bin(along - d.size[2]), bin(along + d.size[2])];
      for (let n = first; n <= last; n++) bins[n] += kg / (last - first + 1);
    };
    for (const [x, y, kg] of bits) {
      const [a, toX] = sides(xs, x), [b, toY] = sides(ys, y); // to the slides across the box, which span x; to those along it
      const fx = toX.length && toY.length ? (a && b ? b ** 4 / (a ** 4 + b ** 4) : a ? 1 : b ? 0 : 0.5) : toX.length ? 1 : 0;
      for (const [p, f] of toX) put(p, y, kg * fx * f);
      for (const [p, f] of toY) put(p, x, kg * (1 - fx) * f);
    }
    const total = bits.reduce((sum, [, , kg]) => sum + kg, 0), carried = under.reduce((sum, p) => sum + top.get(p)!.reduce((s, kg) => s + kg, 0), 0);
    console.assert(Math.abs(carried - total) < 1e-6 * Math.max(1, total), `deck ${j + 1}: ${total} kg on it, ${carried} kg on its slides`); // nothing lost on the way down
  }
  const kpa = (kg: number, mm2: number) => (kg * G) / (mm2 * 1e-6) / 1000;
  return slides.flatMap((p) => {
    const [start, length] = run(p), bins = top.get(p)!, step = length / bins.length;
    return bins.flatMap((kg, n) => {
      const s0 = start + n * step, rect: Patch['rect'] = across(p) ? [p.at[0], s0, p.at[0] + T, s0 + step] : [s0, p.at[1], s0 + step, p.at[1] + T];
      const foot = { layer: layer(p), rect, z: p.at[2], kpa: kpa(kg + own(p), T * step) }; // on the deck or floor under it
      return kg > 0 ? [{ layer: layer(p), rect, z: p.at[2] + p.size[2], kpa: kpa(kg, T * step) }, foot] : [foot]; // the deck on its top edge
    });
  });
}
