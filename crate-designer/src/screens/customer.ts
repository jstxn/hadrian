// The customer's plan: one Letter sheet of what ships and how it is kept safe, in plain words. Piece codes, grooves and scores
// are the factory's (factory.ts). What the checks and warnings mean for the customer comes from wording.ts.
import { weight } from '../crate/box';
import { type Child, h, put, tr } from '../dom';
import { answer, dims, ft3, inches, kg, lb, num, when } from '../format';
import type { Order } from '../schema/order.schema';
import type { Box, Check, Strategy } from '../schema/plan.schema';
import { held, oneByOne, partOf, type Job } from '../service';
import { picture } from '../view/pictures';
import { told } from './wording';

/** A numbered part of the sheet: its number and title down the left, what it says on the right. */
const part = (n: number, title: string, note: string | false, ...body: Child[]) =>
  h('section', {}, h('header', {}, h('small', {}, String(n).padStart(2, '0')), h('h3', {}, title), note && h('p', {}, note)), h('div', {}, ...body));

/** A thing said in a few bold words, then the rest. */
const line = (said: { title: string; text: string }) => h('p', {}, h('b', {}, `${said.title}. `), said.text);

/** The parts as the order has them, and what they come to. A part with no weight shows a dash. */
function parts(order: Order) {
  const each = order.lines.map((l) => ({ line: l, part: partOf(order, l.partNumber) }));
  const net = each.every(({ part }) => part?.mass != null) ? each.reduce((sum, { line, part }) => sum + part!.mass! * line.quantity, 0) : null;
  return h('table', {},
    h('thead', {}, tr('th', 'Part', 'Size, mm', 'kg each', 'Qty', 'kg')),
    h('tbody', {}, ...each.map(({ line, part }) => tr('td', h('span', {}, h('b', {}, part?.description || line.partNumber), h('small', {}, line.partNumber)),
      part && dims([part.size.length, part.size.width, part.size.height]), part?.mass != null ? String(part.mass) : '—', String(line.quantity), // each as given: 0.046 kg would round to nothing
      part?.mass != null ? num(part.mass * line.quantity) : '—'))),
    h('tfoot', {}, tr('td', 'Total', null, null, String(order.lines.reduce((n, l) => n + l.quantity, 0)), net != null ? num(net) : '—')));
}

/** Each crate with its picture, what it holds, its size outside and its weight as it ships; then the shipment. */
function crates(boxes: Box[], gross: number, strategy: Strategy, order: Order) {
  const heavy = (value: number) => h('span', {}, kg(value), h('small', {}, lb(value)));
  return h('table', {},
    h('thead', {}, tr('th', 'Crate', null, 'Outside, mm', 'Gross, est.')),
    h('tbody', {}, ...boxes.map((b, i) => tr('td', picture(b),
      h('span', {}, h('strong', {}, `Crate ${i + 1}`, h('small', {}, ` of ${boxes.length}`)),
        ...held(b).map(([n, count]) => h('span', {}, `${count} × ${partOf(order, n)?.description || n}`))),
      h('span', {}, dims(b.outside), h('small', {}, inches(b.outside))),
      heavy(weight(b).gross)))),
    h('tfoot', {}, tr('td', 'Shipment', `${boxes.length} crate${boxes.length > 1 ? 's' : ''} · ${strategy.volumeM3} m³ · ${ft3(strategy.volumeM3)}`, null, heavy(gross))));
}

/** The customer's plan for the open order and the plan picked on its screen. Nothing to show till the plan is in. */
export function drawCustomer(job: Job, strategy: Strategy | undefined, checks: Check[]) {
  const order = job.order, result = job.result;
  if (!order || !result) return put('customer-doc');
  const boxes = strategy ? oneByOne(strategy.boxes) : [], gross = boxes.reduce((sum, b) => sum + weight(b).gross, 0);
  const said = told(checks, strategy?.warnings ?? [], boxes.length > 0), protects = said('protects'), asks = said('asks'), assumes = said('assumes');
  let n = 0;
  const sections = [
    part(++n, 'Your parts, as confirmed', false, parts(order)),
    boxes.length > 0 && part(++n, 'Your crates', 'Sizes are measured outside. Weights include the wood, which is our estimate.', crates(boxes, gross, strategy!, order)),
    protects.length > 0 ? part(++n, 'How they are protected', false, h('div', { class: 'split' },
      h('div', { class: 'protects' }, ...protects.map(line)), asks.length > 0 && h('div', { class: 'asks' }, h('h4', {}, 'Needs your answer'), ...asks.map(line))))
      : asks.length > 0 && part(++n, 'Needs your answer', false, h('div', { class: 'asks' }, ...asks.map(line))),
    assumes.length > 0 && part(++n, 'What we assumed', false, ...assumes.map(line)),
  ].filter((section): section is HTMLElement => !!section);
  put('customer-doc', h('article', { class: 'sheet' },
    h('header', { class: 'mast' },
      h('div', {}, h('p', {}, 'Hadrian'), h('h2', {}, boxes.length ? 'Your crate plan' : 'Your shipping plan')),
      h('dl', {}, h('dt', {}, 'Order'), h('dd', {}, job.id), h('dt', {}, 'Date'), h('dd', {}, when(job.submittedAt)))),
    h('p', { class: 'answer' }, h('strong', {}, answer(result.outcome, strategy)),
      boxes.length > 0 && h('span', {}, h('b', {}, kg(gross)), ` gross, est. · ${lb(gross)}`),
      boxes.length > 0 && h('span', {}, h('b', {}, `${strategy!.volumeM3} m³`), ` outside · ${ft3(strategy!.volumeM3)}`),
      strategy && !boxes.length && h('span', {}, h('b', {}, kg(strategy.netKg)), ' of parts')),
    ...sections.slice(0, -1),
    h('div', { class: 'closing' }, sections.at(-1), // the footer keeps the last part with it, so a sheet that runs over never leaves it alone
      h('footer', {}, h('b', {}, 'Questions?'), h('span', { class: 'todo' }, 'Contact · placeholder, not in the planner yet'), h('small', {}, job.id))),
  ));
}
