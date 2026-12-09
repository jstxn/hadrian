// How a layout from the planner (pipeline/planner/layout.py) reads, the same for the 3D view, the figures and the pressure stand-in:
// which layer a piece is in, and where slides half-lap.
import type { Piece } from '../schema/plan.schema';

/** Which layer a piece is in, 0 on the floor: one up for each deck at or under it. A deck goes with the layer it carries. */
export const layerOf = (p: Piece, decks: number[]) => decks.filter((z) => z <= p.at[2] + 0.5).length;

export type Step = [from: number, to: number, height: number];

/**
 * Where two slides cross they half-lap (docs/HANDOFF.md): the one across the box is notched from the bottom and the one along it
 * from the top, each to half the height they share. The notches of slide p, along its length, as steps of its bottom or top edge.
 * shortcut: assumes the slide along the box is the lower of the two, as the low d6 slides are; a taller one would need a slot, not a notch.
 */
export function laps(p: Piece, pieces: Piece[]) {
  if (p.kind !== 'slide' || !p.groove) return [];
  const along = p.groove[0] === 'y' ? 0 : 1; // the axis p runs along
  return pieces.flatMap((q) => {
    if (q.kind !== 'slide' || !q.groove || q.groove[0] === p.groove![0]) return [];
    const shared = [0, 1, 2].map((k) => Math.min(p.at[k] + p.size[k], q.at[k] + q.size[k]) - Math.max(p.at[k], q.at[k]));
    if (shared.some((each) => each <= 0.5)) return [];
    const mid = (Math.max(p.at[2], q.at[2]) + Math.min(p.at[2] + p.size[2], q.at[2] + q.size[2])) / 2 - p.at[2];
    // the notch along p's length, and how deep it is cut from p's bottom (a slide across) or its top (one along)
    return [{ step: [q.at[along] - p.at[along], q.at[along] + q.size[along] - p.at[along], mid] as Step, deep: along ? mid : p.size[2] - mid, crosses: q.piece }];
  });
}
