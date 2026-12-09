// What "View layers" draws over a box of layers, in green: a seam between each two layers, a guide line up from each lifted part,
// and a label for each layer that keeps to the viewer's left of the stack.
import * as THREE from 'three';

import { PITCH, WALL } from '../crate/box';
import { layerOf } from '../crate/layout';
import { hex } from '../format';
import type { Box } from '../schema/plan.schema';
import { around, OUT } from './box';
import { GUIDE, layerColor } from './colors';
import { faint, path } from './shapes';

/** Where one layer ends and the next starts, at height z, in the guides' green: a ghosted sheet with a dashed line round it, half a cell out from the walls, and the cell grid across it. */
export function seam(box: Box, z: number) {
  const [L, W] = box.inside, [nx, ny] = box.cells;
  const rim = around(box, 0, new THREE.LineDashedMaterial({ color: GUIDE, dashSize: 24, gapSize: 14 }));
  rim.computeLineDistances();
  const grid: number[] = [];
  for (let k = 0; k <= nx; k++) grid.push(k * PITCH, 0, 0, k * PITCH, 0, W);
  for (let k = 0; k <= ny; k++) grid.push(0, 0, k * PITCH, L, 0, k * PITCH);
  const cells = new THREE.LineSegments(path(grid), faint(GUIDE, 0.6));
  // a ghosted sheet the size of the dashed outline: tints what is under it without hiding it, and is not pickable
  const sheet = new THREE.Mesh(new THREE.PlaneGeometry(L + 2 * OUT, W + 2 * OUT).rotateX(-Math.PI / 2).translate(L / 2, 0, W / 2),
    new THREE.MeshBasicMaterial({ color: GUIDE, transparent: true, opacity: 0.12, depthWrite: false, side: THREE.DoubleSide }));
  const line = new THREE.Group().add(sheet, rim, cells);
  line.position.y = line.userData.z = z;
  return line;
}

/**
 * A layer's label, always facing the viewer: its name in the layer's colour, h mm tall, and under it, smaller, a box listing what the
 * layer holds, one part type to a line. Its right end sits at its position, level with the name, so a tick can run straight to it.
 */
function tag(title: string, lines: string[], color: number, h: number) {
  const canvas = document.createElement('canvas'), ink = canvas.getContext('2d')!, css = hex(color);
  const big = '600 48px "IBM Plex Mono", monospace', small = '500 34px "IBM Plex Mono", monospace';
  const head = 72, row = 46, pad = 14, gap = 6, edge = 8; // in canvas px: the name's line, a list line, the box's padding
  ink.font = small;
  const wide = lines.length ? Math.max(...lines.map((line) => ink.measureText(line).width)) + 2 * pad : 0, deep = lines.length ? lines.length * row + pad : 0;
  ink.font = big;
  const named = ink.measureText(title).width, grip = 26; // the grip: two columns of three dots, and the space before the name
  [canvas.width, canvas.height] = [Math.ceil(Math.max(named + grip, wide) + 2 * edge), Math.ceil(head + (deep && gap + deep) + edge)];
  const right = canvas.width - edge, top = head + gap;
  ink.fillStyle = css; // faint, so it reads as a handle without competing with the name: dragging the label raises or lowers its layer
  ink.globalAlpha = 0.45;
  for (const [i, j] of [[0, -1], [0, 0], [0, 1], [1, -1], [1, 0], [1, 1]]) {
    ink.beginPath();
    ink.arc(right - named - grip + 3.5 + 9 * i, head / 2 + 10 * j, 3.5, 0, 2 * Math.PI);
    ink.fill();
  }
  ink.globalAlpha = 1;
  ink.textBaseline = 'middle';
  ink.font = big; // a canvas forgets its font when it is resized
  ink.textAlign = 'right';
  ink.fillStyle = css;
  ink.fillText(title, right, head / 2);
  if (deep) { // navy behind the list, so it reads over the boards, edged in the layer's colour
    ink.beginPath();
    ink.roundRect(right - wide + 1, top + 1, wide - 2, deep - 2, 8);
    ink.fillStyle = 'rgba(11, 44, 87, 0.9)';
    ink.fill();
    ink.lineWidth = 2;
    ink.strokeStyle = css;
    ink.stroke();
    ink.font = small;
    ink.textAlign = 'left';
    ink.fillStyle = '#f1f6fc';
    lines.forEach((line, i) => ink.fillText(line, right - wide + pad, top + pad / 2 + row * (i + 0.5)));
  }
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  const label = new THREE.Sprite(new THREE.SpriteMaterial({ map, depthTest: false, transparent: true }));
  label.scale.set((h * canvas.width) / head, (h * canvas.height) / head, 1);
  label.center.set(1, 1 - head / 2 / canvas.height);
  label.renderOrder = 2;
  return label;
}

/**
 * The "View layers" guides for one box of layers, in green: a line up from each corner of every part that is lifted, from where it sits
 * packed to where it is now, and at each layer's floor a tick out from the south-west corner saying how high that floor is packed.
 * Shown while the layers are apart.
 */
export function guide(box: Box, layered: THREE.Group[]) {
  const [L, W] = box.inside;
  const decks = box.pieces.filter((p) => p.kind === 'deck').sort((a, b) => a.at[2] - b.at[2]);
  const floors = [0, ...decks.map((p) => p.at[2] + p.size[2])], deckZ = decks.map((p) => p.at[2]);
  const drops: THREE.LineSegments[] = [], marks: THREE.Object3D[] = [];
  const tags: { tick: THREE.LineSegments; dot: THREE.Points; label: THREE.Sprite; f: number; edge: number }[] = [];
  const disc = document.createElement('canvas'); // the round dot where a label's tick meets its layer
  disc.width = disc.height = 32;
  const ink = disc.getContext('2d')!;
  ink.fillStyle = '#fff';
  ink.arc(16, 16, 14, 0, 2 * Math.PI);
  ink.fill();
  const round = new THREE.CanvasTexture(disc);
  layered.forEach((layer, k) => {
    const f = floors[k];
    if (k) { // drawn 1 mm tall at the packed floor and stretched as the layer rises
      const corners = box.pieces.filter((p) => p.kind === 'part' && layerOf(p, deckZ) === k).flatMap(({ at: [x, y], size: [sx, sy] }) =>
        [[x, y], [x + sx, y], [x, y + sy], [x + sx, y + sy]].flatMap(([u, v]) => [u, 0, v, u, 1, v]));
      const drop = new THREE.LineSegments(path(corners), new THREE.LineDashedMaterial({ color: GUIDE, depthTest: false })); // place() sizes its dashes
      drop.computeLineDistances();
      drop.position.y = f;
      drop.userData.k = k;
      drop.renderOrder = 1;
      drops.push(drop);
    }
    const color = layerColor(k); // a label and its tick in the colour of its layer's parts
    // turnTags places it and its label before each drawing; drawn over the boards, which would hide most of it
    const tick = new THREE.LineSegments(path([0, f, 0, 0, f, 0]), new THREE.LineBasicMaterial({ color, depthTest: false }));
    tick.renderOrder = 1;
    const dot = new THREE.Points(path([0, f, 0]), new THREE.PointsMaterial({ color, size: 9, sizeAttenuation: false, map: round, alphaTest: 0.5, transparent: true, depthTest: false }));
    dot.renderOrder = 1;
    const held = new Map<string, number>(); // what the layer holds, a part type to a line
    for (const c of box.contents) if (c.layer === k + 1) held.set(c.partNumber, (held.get(c.partNumber) ?? 0) + c.count);
    const label = tag(`Layer ${k + 1}`, [...held].map(([part, n]) => `${n} × ${part}`), color, Math.min(72, Math.max(44, 0.07 * Math.max(...box.inside)))); // in step with the box
    for (const each of [tick, dot, label]) each.userData.tag = k; // clicking the label focuses its layer, dragging it raises or lowers it: see focus and lift
    layer.add(tick, dot, label);
    marks.push(tick, dot, label);
    tags.push({ tick, dot, label, f, edge: k ? 0 : WALL }); // a deck spans the inside; the floor board runs under the walls too
  });
  for (const mark of [...drops, ...marks]) mark.visible = false;
  return { drops, marks: [...drops, ...marks], tags, size: [L, W] };
}

/**
 * One box's layer labels kept on the viewer's left of the stack however the view is turned. Each tick starts, at a dot, where a line
 * from the middle of the box straight to the viewer's left meets the edge of its layer's deck (the floor, for the bottom layer), so it
 * slides along that edge as the view turns, never jumping from corner to corner, and the label hangs off the end of it.
 */
export function turnTags(guided: ReturnType<typeof guide>, camera: THREE.Camera) {
  const [L, W] = guided.size, reach = 2 * PITCH; // the tick, clear of the box
  // the viewer's left along the floor; a box is only ever moved, never turned, so this holds inside it too
  const left = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0).setY(0).normalize().negate();
  for (const { tick, dot, label, f, edge } of guided.tags) {
    const t = Math.min((L / 2 + edge) / Math.abs(left.x || 1e-9), (W / 2 + edge) / Math.abs(left.z || 1e-9));
    const [u, v] = [L / 2 + left.x * t, W / 2 + left.z * t];
    const ends = tick.geometry.getAttribute('position') as THREE.BufferAttribute;
    ends.setXYZ(0, u, f, v);
    ends.setXYZ(1, u + left.x * reach, f, v + left.z * reach);
    ends.needsUpdate = true;
    tick.geometry.computeBoundingSphere();
    const at = dot.geometry.getAttribute('position') as THREE.BufferAttribute;
    at.setXYZ(0, u, f, v);
    at.needsUpdate = true;
    dot.geometry.computeBoundingSphere();
    label.position.set(u + left.x * (reach + 12), f, v + left.z * (reach + 12));
  }
}
