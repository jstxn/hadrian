// Changing how a drawn thing looks for a while, and back: faded, or lit under the pointer. Each keeps how it was drawn, to go back to.
import * as THREE from 'three';

import { YELLOW } from './colors';
import type { Hit } from './shapes';

/** Draw a thing at this share of its own opacity: 1 puts it back as it was. */
export function fade(object: THREE.Object3D, share: number) {
  const material = (object as THREE.Mesh).material as THREE.Material | undefined;
  if (!material) return;
  const base = (material.userData.base ??= { opacity: material.opacity, transparent: material.transparent, depthWrite: material.depthWrite, alphaTest: material.alphaTest });
  material.opacity = base.opacity * share;
  material.alphaTest = base.alphaTest * share; // or the round dot would vanish rather than fade
  material.transparent = share < 1 || base.transparent;
  material.depthWrite = share === 1 && base.depthWrite;
  material.needsUpdate = true;
}

/** The piece under the pointer: yellow, and its whole outline in yellow drawn over everything so none of it is hidden. A wall of the box gets the outline only. */
export function mark(mesh: THREE.Mesh, on: boolean) {
  const fill = mesh.material as THREE.MeshLambertMaterial;
  if ((mesh.userData as Hit).piece) {
    if (on) fill.userData.was = { color: fill.color.getHex(), opacity: fill.opacity }; // as it is drawn now, which a fade may have changed
    fill.color.set(on ? YELLOW : fill.userData.was.color);
    fill.opacity = on ? Math.max(fill.userData.was.opacity, 0.75) : fill.userData.was.opacity;
  } else fill.emissive.set(on ? 0x505050 : 0x000000);
  for (const child of mesh.children) {
    const edge = (child as THREE.LineSegments).material as THREE.LineBasicMaterial;
    if (on) edge.userData.was = { color: edge.color.getHex(), opacity: edge.opacity, transparent: edge.transparent };
    const was = edge.userData.was;
    edge.color.set(on ? YELLOW : was.color);
    edge.opacity = on ? 1 : was.opacity;
    edge.transparent = on || was.transparent; // drawn with the see-through things, after them
    edge.depthTest = !on;
    edge.needsUpdate = true;
    child.renderOrder = on ? 1 : 0;
  }
}
