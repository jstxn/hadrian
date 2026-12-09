// The glow of "View pressure points", drawn from the pressure stand-in (crate/pressure.ts).
import * as THREE from 'three';

import { contacts } from '../crate/pressure';
import type { Box } from '../schema/plan.schema';
import { path } from './shapes';

/** "View pressure points" for one box: a patch on each face where packing presses on packing, in its layer so it lifts with it. */
export function glow(box: Box, layered: THREE.Group[], mass: Record<string, number>) {
  const ramp = [0xc2410c, 0xff8a3d, 0xffe066, 0xffffff].map((c) => new THREE.Color(c));
  const per = layered.map(() => ({ at: [] as number[], tint: [] as number[] }));
  for (const { layer, rect: [x0, y0, x1, y1], z, kpa } of contacts(box, mass)) {
    const t = Math.min(1, Math.max(0, Math.log10(kpa) / 2)), s = t * (ramp.length - 1), n = Math.min(ramp.length - 2, Math.floor(s)); // 1 to 100 kPa, log scale
    const c = ramp[n].clone().lerp(ramp[n + 1], s - n), a = 0.2 + 0.8 * t, h = z + 0.8; // a little glow even where it barely presses; just clear of the face
    per[layer].at.push(x0, h, y0, x1, h, y0, x1, h, y1, x0, h, y0, x1, h, y1, x0, h, y1);
    for (let v = 0; v < 6; v++) per[layer].tint.push(c.r, c.g, c.b, a);
  }
  return per.flatMap(({ at, tint }, k) => {
    if (!at.length) return [];
    const shape = path(at).setAttribute('color', new THREE.Float32BufferAttribute(tint, 4));
    const mesh = new THREE.Mesh(shape, new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, side: THREE.DoubleSide }));
    mesh.renderOrder = 3; // over the faded pieces
    layered[k].add(mesh);
    return [mesh];
  });
}
