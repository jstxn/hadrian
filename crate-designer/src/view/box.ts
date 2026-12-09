// The stock box in the 3D view, and the outlines drawn round it.
import * as THREE from 'three';

import { boards, GROUND, PITCH, WALL, type Vec } from '../crate/box';
import { num } from '../format';
import type { Box } from '../schema/plan.schema';
import { FADE, FLOOR, YELLOW } from './colors';
import { block, faint, path, solid } from './shapes';

/** The stock box: skids, floor with its grid, plywood walls, and the cleats that leave a slot at every grid line. */
export function drawBox(box: Box) {
  const [L, W, H] = box.inside, [nx, ny] = box.cells;
  const b = boards(box);
  const label = `${box.boxType} box · ${num(L)} × ${num(W)} × ${num(H)} mm inside · ${nx} × ${ny} cells of 4 in`;
  // the walls read as panels, not as rows of cleats: see-through enough to show the parts, not so far that only the cleats' edges show
  const ply = (at: Vec, size: Vec, opacity = 0.5) => solid(block(size), at, FLOOR, opacity, FADE, label);
  // the cleats between the slots: their edges faint, so the slots show without standing out as bars
  const cleat = (at: Vec, size: Vec) => {
    const mesh = ply(at, size), edge = (mesh.children[0] as THREE.LineSegments).material as THREE.LineBasicMaterial;
    edge.transparent = true;
    edge.opacity = 0.3;
    return mesh;
  };
  const floor = ply(...b.floor, 1);
  const parts = [floor, ...b.skids.map(([at, size]) => ply(at, size, 0.5)), ...b.walls.map(([at, size]) => ply(at, size)), ...b.cleats.map(([at, size]) => cleat(at, size))];

  const grid: number[] = [];
  for (let k = 1; k < nx; k++) grid.push(k * PITCH, 0.5, 0, k * PITCH, 0.5, W);
  for (let k = 1; k < ny; k++) grid.push(0, 0.5, k * PITCH, L, 0.5, k * PITCH);
  const lines = new THREE.LineSegments(path(grid), faint(FADE, 0.45));
  // the lid is left off so the inside shows: only its outline is drawn
  const lid = new THREE.LineSegments(new THREE.EdgesGeometry(block(b.lid[1]).translate(b.lid[0][0], b.lid[0][2], b.lid[0][1])), faint(FADE, 0.6));
  // "Hide box" hides all but the floor and its grid, which the parts stand on
  return { parts, extras: [lines, lid], outer: [...parts.filter((part) => part !== floor), lid] };
}

export const OUT = WALL + PITCH / 2; // half a cell out from the walls

/** A loop round the box at height y, half a cell out from its walls. */
export function around(box: Box, y: number, material: THREE.LineBasicMaterial) {
  const [L, W] = box.inside;
  const corners = [[-OUT, -OUT], [L + OUT, -OUT], [L + OUT, W + OUT], [-OUT, W + OUT]];
  return new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(corners.map(([x, z]) => new THREE.Vector3(x, y, z))), material);
}

/** A ring on the ground round the crate picked in the list, so it is clear which one the figures beside the view are for. */
export const ring = (box: Box) => around(box, GROUND + 1, new THREE.LineBasicMaterial({ color: YELLOW }));
