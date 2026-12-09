// The card beside the pointer in the 3D view; the same figures are in the sidebar for everyone.
import { MADE_OF, MATERIALS } from '../crate/materials';
import { $, facts, h, put } from '../dom';
import { capital, KINDS, mm, num } from '../format';
import type { Order } from '../schema/order.schema';
import type { Box } from '../schema/plan.schema';
import { partOf } from '../service';
import type { Hit } from '../view/shapes';
import { partFacts, traits } from './details';

/** A box's size on one line, as L 1626 · W 813 · H 305 mm. */
const sized = ([l, w, h]: number[]) => `L ${Math.round(l)} · W ${Math.round(w)} · H ${Math.round(h)} mm`;

/** What the card says about what the pointer is on: its name, a line on what it is, and its figures. */
function card(hit: Hit, crates: Box[], order?: Order): [name: string, about: string | undefined, rows: Parameters<typeof facts>[0] | undefined] {
  const p = hit.piece;
  const [code, what] = hit.label.split(/: (.*)/); // the planner labels a piece "code: what it is"
  if (!p) { // a box itself: the crate of the row it is
    const box = crates[hit.crate ?? 0];
    return [`Crate ${(hit.crate ?? 0) + 1} · ${box?.boxType ?? ''} box`, 'The stock box the pieces slide into', box && [
      ['Material', 'Plywood'], ['Outside', sized(box.outside)], ['Inside', sized(box.inside)], ['Grid', `${box.cells.join(' × ')} cells of 4 in`],
      ['Slots', 'One in its walls at every grid line, 20 mm wide: a board end sits ½ in into one'],
    ]];
  }
  if (p.kind === 'part') {
    const part = partOf(order, p.piece);
    return [p.piece, part?.description, [
      ...partFacts(part), ['Lies', p.turn === 90 && 'Turned a quarter turn'], ['Layer', !!hit.layers && `${hit.layer} of ${hit.layers}`],
      ['Gap', p.gaps && (p.body ? `${num(p.gaps[0])} mm to close at its end` : `${num(p.gaps[0])} mm along the box, ${num(p.gaps[1])} mm across`)],
    ]];
  }
  const [x, y, z] = p.size;
  if (p.kind === 'deck') { // a sheet lying flat over a whole layer
    return [code, what && capital(what), [
      ['Type', 'Deck'], ['Material', MATERIALS[MADE_OF.deck].name], ['Length', mm(Math.max(x, y))], ['Width', mm(Math.min(x, y))], ['Thickness', mm(z)],
      ['Rests on', 'The slides of the layer below, cut to its height'], ['Carries', !!hit.layers && `Layer ${hit.layer} of ${hit.layers}`],
    ]];
  }
  // a board stands in its groove: its height is up, its length the longer way across the floor
  return [code, what && capital(what), [
    ['Type', capital(KINDS[p.kind])], ['Material', MATERIALS[MADE_OF[p.kind]].name],
    ['Length', mm(Math.max(x, y))], ['Height', mm(z)], ['Thickness', `${mm(Math.min(x, y))}${p.kind === 'wedges' ? ', the pair' : ''}`],
    ['Groove', p.groove], ['Layer', !!hit.layers && `${hit.layer} of ${hit.layers}`], ...traits(p, crates[hit.crate ?? 0]?.pieces ?? []),
  ]];
}

/** The card beside the pointer in the 3D view: what it is on, by part number or catalog code, with its figures. Its crates and order are the open plan's. */
export function tooltip(hit: Hit | null, event: MouseEvent | undefined, crates: Box[], order?: Order) {
  const tip = $('tip');
  $('details').querySelectorAll<HTMLElement>('[data-piece]').forEach((each) => each.classList.toggle('on', each.dataset.piece === hit?.piece?.piece));
  tip.hidden = !hit || !event;
  if (!hit || !event) return;
  const [name, about, rows] = card(hit, crates, order);
  put('tip', h('b', {}, name), about && h('span', {}, about), rows && facts(rows));
  // beside the pointer, on whichever side has room, and never past the view's edge (the card lets the pointer through, so it may cover it)
  const area = $('crate').getBoundingClientRect();
  const beside = (at: number, size: number, room: number) => Math.max(0, Math.min(at + 16 + size > room ? at - 16 - size : at + 16, room - size));
  tip.style.left = `${beside(event.clientX - area.left, tip.offsetWidth, area.width)}px`;
  tip.style.top = `${beside(event.clientY - area.top, tip.offsetHeight, area.height)}px`;
}
