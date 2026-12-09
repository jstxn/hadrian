// What the 3D view is built from. A layout is in mm from the box's inside north-west corner at floor level: x east, y south, z up.
// The scene has Y up, so a layout point (x, y, z) is drawn at (x, z, y).
import * as THREE from 'three';

import type { Vec } from '../crate/box';
import type { Piece } from '../schema/plan.schema';

/** What the pointer is on in the live view: a piece of the plan, or the box itself, which has only its label; and which crate of the row. */
export type Hit = { label: string; piece?: Piece; crate?: number; layer?: number; layers?: number };

/** A mesh with its edges drawn, placed by its low corner in layout axes. */
export function solid(geometry: THREE.BufferGeometry, [x, y, z]: Vec, color: number, opacity: number, edge: number, label: string, piece?: Piece) {
  // a see-through piece must not hide what is behind it from the depth test
  const mesh = new THREE.Mesh(geometry, new THREE.MeshLambertMaterial({ color, opacity, transparent: opacity < 1, depthWrite: opacity > 0.6 }));
  mesh.position.set(x, z, y);
  mesh.userData = { label, piece } satisfies Hit;
  mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 30), new THREE.LineBasicMaterial({ color: edge })));
  return mesh;
}

export const block = ([sx, sy, sz]: Vec) => new THREE.BoxGeometry(sx, sz, sy).translate(sx / 2, sz / 2, sy / 2);

/** Points in scene axes, three numbers to each, for lines to be drawn through. */
export const path = (xyz: number[]) => new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(xyz, 3));

/** Lines this see-through. */
export const faint = (color: number, opacity: number) => new THREE.LineBasicMaterial({ color, transparent: true, opacity });

/** Let go of what a drawing no longer shown holds on the graphics card. */
export function free(drawing: THREE.Object3D) {
  drawing.traverse((object) => {
    const drawn = object as THREE.Mesh;
    drawn.geometry?.dispose();
    (drawn.material as THREE.SpriteMaterial | undefined)?.map?.dispose(); // a label's picture
    (drawn.material as THREE.Material | undefined)?.dispose();
  });
}
