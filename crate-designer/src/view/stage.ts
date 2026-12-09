// The scene a plan's crates are drawn in. The crates stand in a row from west to east, on the same 4 in grid,
// and the row is centred under the camera's target.
import * as THREE from 'three';

import { GROUND, PITCH } from '../crate/box';
import { layerOf } from '../crate/layout';
import type { Box } from '../schema/plan.schema';
import { drawBox } from './box';
import { FADE, layerColor, PAPER } from './colors';
import { seam } from './guides';
import { drawPiece } from './pieces';
import { path, type Hit } from './shapes';

/** The paper every box is drawn on, and its light. */
export function world() {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(PAPER);
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(-1, 2.5, 1.5);
  scene.add(new THREE.HemisphereLight(0xffffff, PAPER, 1.8), sun);
  return scene;
}

const APART = 2; // grid cells between one crate's inside and the next's

/** Boxes and their pieces in a row centred on the origin, and where to stand to see all of it in a view of this width over height. */
export function stage(boxes: Box[], aspect: number) {
  const ny = Math.max(...boxes.map((box) => box.cells[1]));
  const content = new THREE.Group(), crates: THREE.Group[] = [], pieces: THREE.Mesh[] = [], shells: THREE.Mesh[][] = [], levels: THREE.Group[][] = [], seams: THREE.Group[][] = [];
  const outer: THREE.Object3D[] = [];
  let nx = -APART;
  boxes.forEach((box, i) => {
    const decks = box.pieces.filter((p) => p.kind === 'deck').map((p) => p.at[2]);
    const layered = Array.from({ length: decks.length + 1 }, () => new THREE.Group()); // each layer moves as one in the exploded view
    const drawn = drawBox(box), inside = box.pieces.map((p) => {
      const k = layerOf(p, decks), mesh = drawPiece(p, box.pieces, decks.length ? layerColor(k) : undefined);
      if (decks.length) Object.assign(mesh.userData, { layer: k + 1, layers: decks.length + 1 } satisfies Partial<Hit>);
      layered[k].add(mesh);
      return mesh;
    });
    const crate = new THREE.Group().add(...drawn.parts, ...drawn.extras, ...layered);
    levels.push(layered);
    outer.push(...drawn.outer);
    seams.push(decks.map((z) => seam(box, z))); // the live view adds them: the still pictures stay plain
    crate.position.set((nx + APART) * PITCH, 0, Math.floor((ny - box.cells[1]) / 2) * PITCH); // on the grid, centred across the row
    crate.traverse((object) => { object.userData.crate = i; });
    nx += APART + box.cells[0];
    content.add(crate);
    crates.push(crate);
    pieces.push(...inside);
    shells.push(drawn.parts);
  });
  const L = nx * PITCH, W = ny * PITCH, H = Math.max(...boxes.map((box) => box.inside[2]));
  content.position.set(-L / 2, 0, -W / 2);
  // from the south-west and above: north is away, as on the plan drawings.
  // The height counts twice, or a box about as tall as it is wide would not fit the view.
  // A view narrower than about 9:5 sees less to the sides, so stand further back there.
  const reach = Math.hypot(L, W, 2 * H) * Math.max(1, 1.8 / (aspect || 1.8));
  return { content, crates, pieces, shells, levels, seams, outer, cells: [nx, ny] as [number, number], target: new THREE.Vector3(0, H / 4, 0), eye: new THREE.Vector3(-0.5 * reach, 0.9 * reach, 1.1 * reach) };
}

/**
 * A grid of 4 in cells, lined up with the box's own, on the floor it stands on and on a wall at each side: it shows where things sit as the view turns.
 * In the box's axes, 3 cells clear of it all round and 5 cells up from its inside floor. Only the two walls beyond the box are shown (see face()).
 */
export function backdrop([nx, ny]: [number, number]) {
  const top = 5 * PITCH, x0 = -3 * PITCH, x1 = (nx + 3) * PITCH, z0 = -3 * PITCH, z1 = (ny + 3) * PITCH;
  const steps = (lo: number, hi: number) => Array.from({ length: Math.round((hi - lo) / PITCH) + 1 }, (_, i) => lo + i * PITCH);
  const heights = [GROUND, ...steps(0, top)];
  const lines = (points: number[]) => new THREE.LineSegments(path(points), new THREE.LineBasicMaterial({ color: FADE, transparent: true, opacity: 0.16, depthWrite: false }));
  const across = (x: number) => lines([...steps(z0, z1).flatMap((z) => [x, GROUND, z, x, top, z]), ...heights.flatMap((y) => [x, y, z0, x, y, z1])]);
  const along = (z: number) => lines([...steps(x0, x1).flatMap((x) => [x, GROUND, z, x, top, z]), ...heights.flatMap((y) => [x0, y, z, x1, y, z])]);
  const floor = lines([...steps(x0, x1).flatMap((x) => [x, GROUND, z0, x, GROUND, z1]), ...steps(z0, z1).flatMap((z) => [x0, GROUND, z, x1, GROUND, z])]);
  const walls = { west: across(x0), east: across(x1), north: along(z0), south: along(z1) };
  return { grid: new THREE.Group().add(floor, ...Object.values(walls)), walls };
}
