/**
 * What the packing is made of and what a cubic metre of it weighs as shipped, to weigh a crate from the sizes of its pieces.
 * They are averages: a board can be 10 % either way with species, grade and moisture.
 */
import type { Piece } from '../schema/plan.schema';

export type Material = { name: string; kgPerM3: number; from: string };

// shortcut: one plywood and one lumber for every piece; set them from Hadrian's own stock (docs/HANDOFF.md, question 5) once it is known
export const MATERIALS = {
  plywood: { name: 'Plywood', kgPerM3: 570, from: 'APA rated sheathing: 15/32 in about 1.4 lb/ft² (45 lb a 4 × 8 ft sheet), 23/32 in about 67 lb a sheet' },
  lumber: { name: 'SPF lumber', kgPerM3: 457, from: 'kiln-dried spruce-pine-fir, specific gravity 0.42: 28.5 lb/ft³ at 15 % moisture' },
} as const satisfies Record<string, Material>;

export type MaterialId = keyof typeof MATERIALS;
type Board = 'floor' | 'lid' | 'wall' | 'skid' | 'cleat'; // the stock box's own boards

/** What each packing piece, and each board of the stock box, is made of. */
export const MADE_OF = {
  floor: 'plywood', lid: 'plywood', wall: 'plywood', deck: 'plywood',
  skid: 'lumber', cleat: 'lumber', slide: 'lumber', cradle: 'lumber', holddown: 'lumber', bar: 'lumber', wedges: 'lumber', packing: 'lumber',
} as const satisfies Record<Exclude<Piece['kind'], 'part'> | Board, MaterialId>;

/** The kg of a block of a material, its size in mm. */
export const weigh = (material: MaterialId, [x, y, z]: readonly number[]) => (x * y * z * MATERIALS[material].kgPerM3) / 1e9;
