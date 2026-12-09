// What the printed plans make of the plan's checks (pipeline/planner/checks.py, CHECKS 1 to 10) and its warnings.
// The customer's plan reads each in plain words, in one of three places: a way the parts are kept safe, a question for the
// customer, or something we assumed. A check or warning not listed here is the factory's alone, and only its packet shows it.
import type { Check } from '../schema/plan.schema';

export type Where = 'protects' | 'asks' | 'assumes';
type Line = { where: Where; title: string; text: string; crated?: true }; // crated: said only of a plan that ships in crates

const FIGURES: Line = { where: 'assumes', title: 'Your figures', text: 'Sizes and weights are used as you gave them, not checked against drawings or 3D files.' };

/** By check number and how it came out. */
const CHECKS: Record<string, Line> = {
  '2 skipped': FIGURES, '3 skipped': FIGURES, '4 skipped': FIGURES,
  '5 fail': { where: 'asks', title: 'Part weights', text: 'We need the weight of every part to plan its crates. The parts above with no weight are missing one.' },
  '6 flag': { where: 'asks', crated: true, title: 'Crate or carton', text: 'Your parts are small and light enough that a heavy-duty carton may do. Tell us if you would rather ship them that way.' },
  '7 pass': { where: 'protects', crated: true, title: 'Standard crates', text: 'Every part fits one of our standard crates.' },
  '7 fail': { where: 'asks', title: 'A custom crate', text: 'A part is too big for any of our standard crates, so it needs a crate built to fit. Tell us if we should design one.' },
  '8 fail': { where: 'asks', title: 'A heavy part', text: 'A part is heavier than any standard crate it fits can carry. Tell us how it should be handled.' },
  '9 pass': { where: 'protects', title: 'Can’t slide', text: 'The gaps beside each part are closed with wooden wedges and packing; none is left wider than 3 mm.' },
  '10 pass': { where: 'protects', title: 'Can’t lift', text: 'Each part is held from above: under a bar, in cradles, or just under the lid or a deck.' },
};

/** By what a warning is about. */
const WARNINGS: [about: RegExp, Line][] = [
  [/rule of thumb/, { where: 'asks', title: 'Shaft supports', text: 'Round parts rest on V cradles placed by rule of thumb. If they have collars or finished faces the cradles should keep clear of, tell us where.' }],
  [/carton isn.t designed/, { where: 'assumes', title: 'The carton', text: 'We don’t design the carton: its size and padding are chosen when it is packed.' }],
];

/** What the customer is told, by where it goes, each thing once. */
export function told(checks: Check[], warnings: string[], crated: boolean) {
  const lines = [...checks.map((c) => CHECKS[`${c.n} ${c.result}`]), ...warnings.map((w) => WARNINGS.find(([about]) => about.test(w))?.[1])]
    .filter((line): line is Line => !!line && (crated || !line.crated));
  const once = [...new Map(lines.map((line) => [line.title, line])).values()];
  return (where: Where) => once.filter((line) => line.where === where);
}

/** The pieces a plan uses that the catalog doesn't have yet, by code: a warning about one names it first. */
export const uncatalogued = (warnings: string[]) => new Set(warnings.filter((w) => /not in the catalog/.test(w)).map((w) => w.split(' ')[0]));
