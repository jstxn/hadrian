// Still pictures of boxes, for the crate tiles, the Orders page, the customer's plan and the samples on step 1.
import * as THREE from 'three';

import { h, loader, painted } from '../dom';
import type { Box } from '../schema/plan.schema';
import { free } from './shapes';
import { stage, world } from './stage';

let still: THREE.WebGLRenderer | null = null; // one renderer for every still picture: a browser keeps only so many 3D canvases alive

/** A still picture of each box, as image addresses: the crate tiles and the customer's plan show these. */
export const pictures = (boxes: Box[], width = 660, height = 420) => boxes.map((box) => scene([box], width, height).url);

/** The eight corners of what an object takes up. */
function corners(object: THREE.Object3D) {
  const { min, max } = new THREE.Box3().setFromObject(object);
  return [min.x, max.x].flatMap((x) => [min.y, max.y].flatMap((y) => [min.z, max.z].map((z) => new THREE.Vector3(x, y, z))));
}

/**
 * One still picture of these boxes in a row, as the 3D view stands them, and where the top of each lands in it, as fractions of the picture's width and height.
 * With fill, the camera comes in until the crates take that much of the picture: the 3D view stands back to leave room to turn them.
 */
export function scene(boxes: Box[], width: number, height: number, fill?: number) {
  still ??= new THREE.WebGLRenderer({ antialias: true });
  still.setPixelRatio(2);
  still.setSize(width, height, false);
  const camera = new THREE.PerspectiveCamera(35, width / height, 10, 60_000);
  const { content, crates, target, eye } = stage(boxes, width / height);
  const look = (from: THREE.Vector3) => {
    camera.position.copy(from);
    camera.lookAt(target);
    camera.updateMatrixWorld();
  };
  look(eye);
  content.updateMatrixWorld(true);
  const spots = crates.map(corners);
  if (fill) {
    const reach = Math.max(...spots.flat().map((point) => point.clone().project(camera)).map(({ x, y }) => Math.max(Math.abs(x), Math.abs(y))));
    look(new THREE.Vector3().lerpVectors(target, eye, reach / fill));
  }
  const tops = spots.map((points) => { // the top corner of each crate that stands highest in the picture: a label above it points at that crate alone
    const top = points.filter((_, i) => i % 4 >= 2).map((point) => point.clone().project(camera)).reduce((a, b) => (b.y > a.y ? b : a)); // corners 2, 3, 6, 7 are at the top
    return [(top.x + 1) / 2, (1 - top.y) / 2] as [number, number];
  });
  still.render(world().add(content), camera);
  free(content); // the picture is all that is kept
  return { url: still.domElement.toDataURL(), tops }; // read right after drawing, while the frame is still there
}

const stills = new WeakMap<Box, string>(); // a still picture of each box, drawn once
let waiting: [Box, HTMLElement][] = [];
/** A box's picture. One not drawn yet is drawn just after the page has shown what changed, so a click answers at once; a loader holds its place till then. */
export function picture(box: Box) {
  const drawn = stills.get(box);
  const spot = h('span', { class: 'pic' }, h('img', { src: drawn ?? false, alt: '' }), !drawn && loader());
  if (!drawn && waiting.push([box, spot]) === 1) void painted().then(() => { // the first one waiting draws them all
    const todo = waiting.splice(0), boxes = [...new Set(todo.map(([each]) => each))];
    pictures(boxes).forEach((url, i) => stills.set(boxes[i], url));
    for (const [each, at] of todo) at.replaceChildren(h('img', { src: stills.get(each)!, alt: '' }));
  });
  return spot;
}
