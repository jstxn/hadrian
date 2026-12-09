// The open crate in figures, beside the 3D view: its sizes, grid and weight, what it holds, and the packing pieces that go in with it.
import { weight } from '../crate/box';
import { laps } from '../crate/layout';
import { facts, h, put, tr } from '../dom';
import { dims, hex, KINDS, kg, mm, num } from '../format';
import type { Order } from '../schema/order.schema';
import type { Box, Pick, Piece, Strategy } from '../schema/plan.schema';
import { partOf } from '../service';
import { layerColor } from '../view/colors';

/** What is cut into a piece beyond its size, or how it is held: half-lap notches where slides cross, V cuts, a slide's tongue, a bar's ends. */
export function traits(p: Piece, pieces: Piece[]): [label: string, text: string][] {
  const notches = laps(p, pieces), top = p.groove?.[0] === 'y';
  return [
    ['Notched', notches.length > 0 && `${notches.length} half-lap notch${notches.length > 1 ? 'es' : ''} from the ${top ? 'top' : 'bottom'}, ${mm(notches[0].deep)} deep, where ${notches.length > 1 ? '' : 'a '}${[...new Set(notches.map((n) => n.crosses))].join(' and ')} slide${notches.length > 1 ? 's cross' : ' crosses'} it`],
    ['V cuts', p.cuts && `${p.cuts.at.length} in its ${p.cuts.edge} edge, ${mm(p.cuts.deep)} deep and ${mm(p.cuts.wide)} wide`],
    ['Tongue', p.kind === 'slide' && `¼ × ¼ in underneath, in ${p.at[2] > 0 ? 'a groove in the deck below' : 'the floor groove'}`],
    ['Ends', p.kind === 'bar' && p.groove && `In the wall slots of groove ${p.groove}`],
  ].filter((row): row is [string, string] => typeof row[1] === 'string');
}

/** What the order says about a part: its material, size and weight, as entered (a 46 g plate is not 0 kg), and its round body. */
export const partFacts = (part: Order['parts'][0] | undefined): Parameters<typeof facts>[0] => part ? [
  ['Material', part.material], ['Length', mm(part.size.length)], ['Width', mm(part.size.width)], ['Height', mm(part.size.height)],
  ['Weight', part.mass != null && `${part.mass} kg each`], ['Round body', !!part.bodyDiameter && `Ø ${num(part.bodyDiameter)} mm`],
] : [];

/** A square of one colour beside a line of the figures: a layer's colour in the 3D view, or its part of the bar above it. */
const swatch = (color: string) => h('i', { class: 'swatch', style: `background: ${color}`, 'aria-hidden': 'true' });

/** The pieces that go in with the parts, as the shop cuts and packs them: each part number in each size, with its code, how many, and what is cut into it. */
const picks = (title: string, list: Pick[], boxes: Box[]) => h('div', { class: 'pieces' },
  h('p', { class: 'kicker' }, `${title} · ${list.reduce((n, pick) => n + pick.count, 0)}`),
  h('table', {}, h('thead', {}, tr('th', 'Part no.', 'Size, mm', 'Qty')), h('tbody', {}, ...list.map((pick) => {
    const cut = new Set(boxes.flatMap((box) => box.pieces.filter((p) => p.piece === pick.piece).flatMap((p) => traits(p, box.pieces).map(([label]) => label))));
    const unlisted = pick.partNumber === null;
    const row = tr('td', h('span', {}, h('b', {}, pick.partNumber ?? pick.piece, unlisted && ' ▲'), h('small', {}, [unlisted ? 'not in the catalog' : pick.kind !== 'packing' && pick.piece, KINDS[pick.kind], pick.thicknessIn != null && `${pick.thicknessIn} in`,
      cut.has('Notched') && 'half-lap notched where slides cross', cut.has('V cuts') && 'V cut'].filter(Boolean).join(', '))),
    dims(pick.sizeMm), String(pick.count));
    row.dataset.piece = pick.piece; // lit while the pointer is on one of these in the 3D view
    return row;
  }))));

/** One line of a box's contents: how many of which part, then its facts and how it lies; in a box of layers, which one. */
const holding = (c: Box['contents'][0], layers: number, order?: Order) => {
  const part = partOf(order, c.partNumber);
  return h('div', {}, h('p', {}, layers > 1 && swatch(hex(layerColor(c.layer - 1))), h('b', {}, `${c.count} × ${c.partNumber}`), part?.description && ` ${part.description.toLowerCase()}`),
    facts([...partFacts(part), ['Lies', [c.turn && 'turned a quarter turn', c.side && `at the ${c.side === 'W' ? 'west' : 'east'} wall`].filter(Boolean).join(', ')],
      ['Layer', layers > 1 && `${c.layer} of ${layers}, ${c.layer === 1 ? 'on the floor' : 'on a deck'}`]]));
};

/** The picked crate of the plan's crates in figures, and the pieces that go in with the parts. */
export function drawDetails(crates: Box[], picked: number, strategy: Strategy | undefined, order?: Order) {
  const box = crates[picked];
  if (!box) return put('details');
  const layers = Math.max(...box.contents.map((each) => each.layer));
  const { packing, gross } = weight(box); // packing: what the stock box and its packing pieces weigh
  put('details',
    h('div', { class: 'title' }, h('p', { class: 'kicker' }, `Crate ${picked + 1}${crates.length > 1 ? ` of ${crates.length}` : ''} · ${box.boxType}`), h('h2', {}, dims(box.outside)), h('small', {}, 'mm, measured outside')),
    h('table', { class: 'measure' },
      h('thead', {}, tr('th', 'mm', 'Outside', 'Inside')),
      h('tbody', {}, ...['Length', 'Width', 'Height'].map((axis, i) => tr('td', axis, String(Math.round(box.outside[i])), String(Math.round(box.inside[i])))))),
    h('div', { class: 'pair' },
      h('p', {}, h('span', { class: 'kicker' }, 'Grid'), `${box.cells.join(' × ')} cells`, h('small', {}, 'each 4 in (102 mm)')),
      h('p', {}, h('span', { class: 'kicker' }, 'Volume'), `${(box.outside.reduce((a, b) => a * b, 1) / 1e9).toFixed(3)} m³`, h('small', {}, 'measured outside'))),
    h('div', { class: 'weight' }, // the crate as it ships, split between the customer's parts and what packs them
      h('p', {}, h('span', { class: 'kicker' }, 'Weight'), h('span', {}, h('b', {}, kg(gross)))),
      h('div', { class: 'bar', 'aria-hidden': 'true' },
        h('span', { style: `width: ${(100 * box.netKg) / gross}%` }),
        h('span', { class: 'packing', style: `width: ${(100 * packing) / gross}%` })),
      h('p', { class: 'row' }, h('span', {}, swatch('var(--yellow)'), 'Parts'), h('span', {}, h('b', {}, kg(box.netKg)))),
      h('p', { class: 'row' }, h('span', {}, swatch('var(--sky)'), 'Packaging'), h('span', {}, h('b', {}, kg(packing))))),
    h('div', { class: 'holds' }, h('p', { class: 'kicker' }, layers > 1 ? 'Layers' : 'Holds'), ...box.contents.map((c) => holding(c, layers, order))),
    picks('Packing pieces', box.pickList, [box]),
    strategy!.boxCount > 1 && picks(`Packing pieces, all ${strategy!.boxCount} crates`, strategy!.pickList, strategy!.boxes),
    box.pickList.length > 0 && h('small', {}, 'Sizes are one piece, longest side first. Wedges are counted one by one, two to a pair; a wedge’s size is its thick end.'),
    box.warnings.length > 0 && h('div', { class: 'end' }, ...box.warnings.map((warning) => h('p', { class: 'check' }, h('b', {}, 'Check: '), warning))),
  );
}
