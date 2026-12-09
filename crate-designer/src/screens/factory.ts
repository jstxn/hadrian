// The factory packet for the picked plan: a cover for the whole order (what ships, what to pull from stock, what to read
// first), then a sheet for each crate (crate-sheet.ts). Gross weights are the ones the crate figures show (crate/box.ts).
import { weight } from '../crate/box';
import { h, put, tr } from '../dom';
import { and, boxName, code, crates, dims, eighths, kg, KINDS, many, num, when } from '../format';
import type { Box, Check, Pick, Strategy } from '../schema/plan.schema';
import { flagged, held, oneByOne, type Job } from '../service';
import { counts, crateSheet, runner, sign } from './crate-sheet';

/** A box type's crates by number along the plan: Crate 2, or Crates 3–5 for three alike. */
const numbered = (boxes: Box[], i: number) => {
  const first = 1 + boxes.slice(0, i).reduce((n, b) => n + b.count, 0);
  return boxes[i].count > 1 ? `Crates ${first}–${first + boxes[i].count - 1}` : `Crate ${first}`;
};
const same = (a: Pick, b: Pick) => a.piece === b.piece && a.kind === b.kind && a.thicknessIn === b.thicknessIn && String(a.sizeMm) === String(b.sizeMm);

/** A crate's warnings with those alike but for their groove said once: Grooves y3, y5 and y9: the stack stops 152 mm short… */
function once(warnings: string[]) {
  const grooves = new Map<string, string[]>(), rest: string[] = [];
  for (const warning of warnings) {
    const [, groove, says] = warning.match(/^Groove (\S+): (.*)$/) ?? []; // as pipeline/planner/layout.py words it
    if (groove) grooves.set(says, [...(grooves.get(says) ?? []), groove]);
    else rest.push(warning);
  }
  const byNumber = (a: string, b: string) => Number(a.slice(1)) - Number(b.slice(1));
  return [...[...grooves].map(([says, list]) => `Groove${list.length > 1 ? 's' : ''} ${and(list.sort(byNumber))}: ${says}`), ...rest];
}

type Flag = { whose: string; what: string; box?: Box }; // box: the crates it is about; none is the whole plan
/** What to read before packing: each crate's warnings, then the plan's own and its flagged checks. */
function flagsOf(strategy: Strategy, checks: Check[]): Flag[] {
  const boxes = strategy.boxes, own = (w: string) => boxes.some((b) => b.warnings.includes(w));
  return [
    ...boxes.flatMap((box, i) => once(box.warnings).map((what) => ({ whose: numbered(boxes, i), what, box }))),
    ...strategy.warnings.filter((w) => !own(w)).map((what) => ({ whose: 'All', what })),
    ...flagged(checks).map((c) => ({ whose: 'All', what: `${c.name}: ${c.reason}` })),
  ];
}

/** The whole order on one sheet: what it is, how the checks came out, what ships, the pick list, and what to read first. */
function cover(job: Job, strategy: Strategy, checks: Check[], all: Box[], flags: Flag[]) {
  const boxes = strategy.boxes, order = job.order!;
  const weights = all.map(weight), skipped = checks.filter((c) => c.result === 'skipped').map((c) => c.name.toLowerCase());
  const failed = checks.some((c) => c.result === 'fail');
  const count = (n: number) => (n ? String(n) : '–');
  const row = (part: string, what: string, piece: string, size: string, each: number[], pull: number, unlisted = false) =>
    h('tr', { class: unlisted ? 'new' : false }, h('td', {}, h('i')), h('td', {}, h('b', {}, part)), h('td', {}, what, unlisted && ' ▲'), h('td', {}, piece), h('td', {}, size), ...each.map((n) => h('td', {}, count(n))), h('td', {}, h('b', {}, String(pull))));
  const types = [...new Set(boxes.map((b) => b.boxType))];
  return h('article', { class: 'sheet cover' },
    runner('Hadrian · packing floor', `Cover · sheet 1 of ${all.length + 1}`),
    h('header', { class: 'mast' },
      h('div', {}, h('small', {}, 'Packing packet'), h('h2', {}, job.id)),
      h('dl', {},
        h('dt', {}, 'Submitted'), h('dd', {}, when(job.submittedAt)),
        h('dt', {}, 'Plan'), h('dd', {}, boxes.map(boxName).join(' + ')),
        h('dt', {}, 'Parts'), h('dd', {}, `${many(order.lines.reduce((n, l) => n + l.quantity, 0), 'piece')} · ${kg(strategy.netKg)}`),
        h('dt', {}, 'Sheets'), h('dd', {}, `cover + ${all.length} crate sheet${all.length > 1 ? 's' : ''}`))),
    h('p', { class: 'tally' }, h('span', {}, h('small', {}, 'Checks'), failed ? 'Failed' : flags.length ? 'Clear, with flags' : 'All clear'),
      ...counts(checks).map(([n, word]) => h('span', {}, h('b', {}, String(n)), word)),
      h('span', { class: flags.length ? 'on' : false }, h('b', {}, String(flags.length)), flags.length ? 'flags to read · below' : 'flags')),
    h('h3', {}, 'Shipping summary'),
    h('table', { class: 'ship' },
      h('thead', {}, tr('th', 'Crate', 'Box', 'Outside, mm', 'Holds', 'Parts + wood, kg', 'Gross, est.')),
      h('tbody', {}, ...all.map((b, i) => tr('td', h('b', {}, `${i + 1} / ${all.length}`), h('b', {}, b.boxType), dims(b.outside),
        held(b).map(([n, c]) => `${c} × ${n}`).join(', '), `${num(weights[i].parts)} + ${num(weights[i].packing)}`, h('b', {}, num(weights[i].gross))))),
      h('tfoot', {}, tr('td', crates(all.length), null, `${strategy.volumeM3} m³ outside`, null,
        `${num(weights.reduce((s, w) => s + w.parts, 0))} + ${num(weights.reduce((s, w) => s + w.packing, 0))}`, num(weights.reduce((s, w) => s + w.gross, 0))))),
    h('h3', {}, 'Pick list · whole order', h('small', {}, 'sizes in mm, one piece, longest side first · wedges one by one, two to a pair')),
    h('table', { class: 'picks' },
      h('thead', {}, tr('th', null, 'Part no.', 'Code', 'Piece', 'Size, mm', ...boxes.map((b, i) => `${numbered(boxes, i)}${b.count > 1 ? ', each' : ''}`), 'Pull')),
      h('tbody', {},
        ...types.map((type) => {
          const first = boxes.find((b) => b.boxType === type)!;
          return row(type, type, `stock box with lid · ${first.cells.join(' × ')} cells`, `${dims(first.outside)} out`,
            boxes.map((b) => Number(b.boxType === type)), boxes.filter((b) => b.boxType === type).reduce((n, b) => n + b.count, 0));
        }),
        ...strategy.pickList.map((pick) => row(pick.partNumber ?? '–', code(pick), `${KINDS[pick.kind]}${pick.thicknessIn != null ? `, ${eighths(pick.thicknessIn)} in thick` : ''}${pick.partNumber === null ? ' · not in the catalog' : ''}`,
          dims(pick.sizeMm), boxes.map((b) => b.pickList.find((p) => same(p, pick))?.count ?? 0), pick.count, pick.partNumber === null)))),
    h('div', { class: 'closing' }, // flags and sign-off go over together if the sheet runs over
      h('h3', {}, 'Flags · read before packing'),
      h('dl', { class: 'flags' }, ...flags.flatMap((flag) => [h('dt', {}, flag.whose), h('dd', {}, flag.what)]),
        skipped.length > 0 && h('dt', {}, 'All'), skipped.length > 0 && h('dd', {}, `Not run: ${and(skipped)}.`)),
      sign('Picked by')),
  );
}

/** The packet for the open order and the plan picked on its screen: a cover, then a sheet per crate. A plan of no crates has none. */
export function drawFactory(job: Job, strategy: Strategy | undefined, checks: Check[]) {
  const all = strategy ? oneByOne(strategy.boxes) : [];
  if (!job.order || !strategy || !all.length) return put('factory-doc', h('p', { class: 'none' }, 'This plan has no crates to pack.'));
  const flags = flagsOf(strategy, checks), mine = (b: Box) => flags.filter((flag) => !flag.box || flag.box === b).map((flag) => flag.what);
  put('factory-doc', cover(job, strategy, checks, all, flags), ...all.map((b, i) => crateSheet(job.id, b, i + 1, all.length, checks, mine(b))));
}
