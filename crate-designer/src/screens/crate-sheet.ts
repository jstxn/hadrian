// One crate of the factory packet on one sheet: what to pull from stock, the packing steps in order, each drawn from above
// (crate/steps.ts, view/topdown.ts), what to read first, a label to cut out and stick on, and who packed and checked it.
import { weight } from '../crate/box';
import { steps } from '../crate/steps';
import { h, svg } from '../dom';
import { code, dims, inches, kg, lb, num } from '../format';
import type { Box, Check } from '../schema/plan.schema';
import { drawStep } from '../view/topdown';

/** The line along the top of every sheet of the packet: whose it is, and which sheet. */
export const runner = (left: string, right: string) => h('p', { class: 'runner' }, h('b', {}, left), h('span', {}, right));
/** How many checks passed, failed and were not run, each with its word. */
export const counts = (checks: Check[]) => ([['pass', 'passed'], ['fail', 'failed'], ['skipped', 'not run']] as const)
  .map(([result, word]) => [checks.filter((c) => c.result === result).length, word] as const);
/** The same in a line: 7 passed · 0 failed · 3 not run. */
const tally = (checks: Check[]) => counts(checks).map(([n, word]) => `${n} ${word}`).join(' · ');
/** Lines to sign on: each name with its date. */
export const sign = (...who: string[]) => h('p', { class: 'sign' }, ...who.flatMap((name) => [h('b', {}, name), h('i'), h('span', {}, 'Date'), h('i')]));
/** A two-digit step number. */
const nth = (n: number) => h('b', {}, String(n).padStart(2, '0'));

/** The label to stick on the crate: its order and number, size and weight, and which way up. Fork entry is not in the plan yet. */
const label = (order: string, crate: Box, i: number, of: number, gross: number) => h('div', { class: 'stick' },
  h('small', {}, '✂ Crate label · cut on the dashed line, stick on two opposite sides'),
  h('div', {},
    h('p', {}, h('small', {}, 'Order'), h('strong', {}, order), h('b', {}, `Crate ${i} of ${of}`)),
    h('p', {}, h('small', {}, 'Outside'), h('b', {}, `${dims(crate.outside)} mm`), h('span', {}, inches(crate.outside)),
      h('small', {}, 'Gross weight, est.'), h('b', {}, `${kg(gross)} · ${lb(gross)}`)),
    h('p', {}, svg('svg', { viewBox: '0 0 70 44', 'aria-hidden': 'true' }, ...[17, 53].map((x) => svg('path', { d: `M${x} 4l13 16h-8v20h-10v-20h-8z` }))),
      h('b', {}, 'This side up'), h('span', { class: 'todo' }, 'Fork entry ____', h('br'), 'not in the plan yet'))));

/** Crate i of the plan's crates, counted one by one: its sheet. flags: what to read before packing it. */
export function crateSheet(order: string, crate: Box, i: number, of: number, checks: Check[], flags: string[]) {
  const { parts, packing, gross } = weight(crate), plan = steps(crate), decks = plan.filter((s) => s.does === 'deck').length;
  const wedge = crate.pickList.find((pick) => pick.kind === 'wedges')?.piece; // the legend's example, in this crate's own wedges
  const fact = (name: string, value: string, more: string) => h('p', {}, h('small', {}, name), h('b', {}, value), h('span', {}, more));
  const stock = (what: string, size: string, count: number, unlisted = false) =>
    h('li', { class: unlisted ? 'new' : false }, h('i'), h('b', {}, what, unlisted && ' ▲'), h('span', {}, size), h('b', {}, String(count)));
  return h('article', { class: 'sheet crate' },
    runner(`Hadrian · packing floor · ${order}`, `Crate ${i} · step by step · sheet ${i + 1} of ${of + 1}`),
    h('header', { class: 'mast' },
      h('div', {}, h('small', {}, `Crate ${i} of ${of}`), h('h2', {}, crate.boxType)),
      fact('Grid', `${crate.cells.join(' × ')} cells`, '4 in (102 mm)'),
      fact('Outside, mm', dims(crate.outside), `inside ${dims(crate.inside)}`),
      fact('Gross, est.', kg(gross), `${num(parts)} parts + ${num(packing)} wood`),
      fact('Layers', String(decks + 1), decks ? `on ${decks} deck${decks > 1 ? 's' : ''}` : 'on the floor')),
    h('section', { class: 'pull' },
      h('h3', {}, nth(0), 'Pull from stock', h('small', {}, 'mm, one piece, longest side first · wedges one by one, two to a pair')),
      h('ul', {}, stock(crate.boxType, 'box with lid', 1), ...crate.pickList.map((pick) => stock(pick.partNumber ?? code(pick), dims(pick.sizeMm), pick.count, pick.partNumber === null))),
      wedge && h('small', {}, `“${wedge} + ½ in” in a step is a pair of ${wedge} wedges with ½ in of packing behind it.`)),
    h('ol', { class: 'stepped' }, ...plan.map((step, n) => h('li', {}, h('h4', {}, nth(n + 1), step.title), drawStep(crate, step), h('p', {}, step.says)))),
    h('div', { class: 'closing' }, // the last step, the label and the sign-off go over together if the sheet runs over
      h('section', { class: 'finish' },
        h('div', {},
          h('h4', {}, nth(plan.length + 1), 'Lid on, label, sign'),
          h('p', {}, 'Lid on. Cut out the label and stick it on two opposite sides, then sign below.'),
          h('div', { class: 'flags' }, h('small', {}, tally(checks)), ...(flags.length ? flags.map((f) => h('p', {}, f)) : [h('p', {}, 'Nothing flagged for this crate.')]))),
        label(order, crate, i, of, gross)),
      sign('Packed by', 'Checked by')),
  );
}
