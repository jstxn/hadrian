// Every piece of a layout in the 3D view: the customer's parts, and the boards, decks and wedges that pack them.
import * as THREE from 'three';

import type { Vec } from '../crate/box';
import { laps, type Step } from '../crate/layout';
import type { Piece } from '../schema/plan.schema';
import { AMBER, FADE, FLOOR, LINE } from './colors';
import { block, faint, solid } from './shapes';

// The customer's parts are amber, so they stand out from the crate's own pieces, which are pale like the box.
// Parts are see-through so that the fillers and slides between them show.
const LOOK: Record<Piece['kind'], [color: number, opacity: number, edge: number]> = {
  part: [AMBER, 0.6, AMBER],
  slide: [FADE, 0.8, LINE],
  cradle: [FADE, 0.8, LINE],
  holddown: [FADE, 0.4, LINE],
  wedges: [FADE, 0.55, FADE],
  packing: [FADE, 0.3, FADE],
  bar: [LINE, 1, LINE],
  deck: [FLOOR, 0.5, FADE], // plywood, as the crate's floor and walls are; see-through as the walls are, so the layer below shows
};

/** A cradle or hold-down: a board across the box with a V cut for each lane, in its top or its bottom edge. */
function notched([thick, long, high]: Vec, y0: number, cuts: NonNullable<Piece['cuts']>) {
  const outline = new THREE.Shape().moveTo(0, 0);
  const vee = (y: number, edge: number, way: number) =>
    outline.lineTo(y - y0 - (way * cuts.wide) / 2, edge).lineTo(y - y0, edge + way * cuts.deep).lineTo(y - y0 + (way * cuts.wide) / 2, edge);
  if (cuts.edge === 'bottom') cuts.at.forEach((y) => vee(y, 0, 1));
  outline.lineTo(long, 0).lineTo(long, high);
  if (cuts.edge === 'top') [...cuts.at].reverse().forEach((y) => vee(y, high, -1));
  outline.lineTo(0, high);
  // drawn along X and extruded along Z; turn it so that it runs south and is as thick as the board along x
  return new THREE.ExtrudeGeometry(outline, { depth: thick, bevelEnabled: false }).rotateY(-Math.PI / 2).translate(thick, 0, 0);
}

/** One edge of a board's side, left to right along its length: at base, except at height over each step. Its corners. */
function edge(long: number, steps: Step[], base: number) {
  const merged: Step[] = [];
  for (const [from, to, height] of [...steps].sort((a, b) => a[0] - b[0])) {
    const a = Math.max(from, 0), b = Math.min(to, long);
    if (b <= a) continue;
    const prev = merged.at(-1);
    if (prev && a <= prev[1] + 0.01) {
      prev[1] = Math.max(prev[1], b);
      prev[2] = base === 0 ? Math.max(prev[2], height) : Math.min(prev[2], height);
    } else {
      merged.push([a, b, height]);
    }
  }
  const corners: [number, number][] = [];
  let u = 0;
  for (const [a, b, height] of merged) {
    if (a > u) corners.push([u, base], [a, base]);
    corners.push([a, height], [b, height]);
    u = b;
  }
  if (u < long) corners.push([u, base], [long, base]);
  return corners;
}

/** A slide with its half-lap notches: its side drawn along its length and as thick as a board. */
function lapped(p: Piece, steps: Step[]) {
  const [sx, sy, sz] = p.size, across = p.groove![0] === 'x';
  const long = across ? sy : sx;
  const corners = [...edge(long, across ? steps : [], 0), ...edge(long, across ? [] : steps, sz).reverse()]
    .filter(([u, v], i, all) => i === 0 || u !== all[i - 1][0] || v !== all[i - 1][1]);
  const side = new THREE.ExtrudeGeometry(new THREE.Shape(corners.map(([u, v]) => new THREE.Vector2(u, v))), { depth: across ? sx : sy, bevelEnabled: false });
  // drawn along X and extruded along Z: one across the box is turned to run south, as thick as a board along x (see notched)
  return across ? side.rotateY(-Math.PI / 2).translate(sx, 0, 0) : side;
}

export function drawPiece(p: Piece, others: Piece[], tint?: number) {
  const look: [number, number, number] = p.kind === 'part' && tint != null ? [tint, LOOK.part[1], tint] : LOOK[p.kind];
  const [sx, sy, sz] = p.size;
  if (p.cuts) return solid(notched(p.size, p.at[1], p.cuts), p.at, ...look, p.label, p);
  const notches = laps(p, others).map((lap) => lap.step);
  if (notches.length) return solid(lapped(p, notches), p.at, ...look, p.label, p);
  if (!p.body) return solid(block(p.size), p.at, ...look, p.label, p);
  // a round part: its body as a cylinder along the box, and the envelope its collars reach as an outline
  const body = new THREE.CylinderGeometry(p.body / 2, p.body / 2, sx, 40).rotateZ(Math.PI / 2).translate(sx / 2, sz / 2, sy / 2);
  const mesh = solid(body, p.at, AMBER, 1, AMBER, p.label, p);
  mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(block(p.size)), faint(AMBER, 0.5)));
  return mesh;
}
