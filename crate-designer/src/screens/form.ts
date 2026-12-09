// New, steps 1 and 2: bring your parts (files, or typed) and check the details, then send them to the service as an order.
// Step 1's sample orders are in samples.ts.
import { $, h, loader, navigate, put, real } from '../dom';
import { and, capital, kg, many } from '../format';
import type { Order } from '../schema/order.schema';
import { api, failed, partOf, showErrors, type Job, type Refused } from '../service';

// one row of the form is one order line and its part, as typed or as read from the customer's files. The description and material have no field: they ride along.
type Key = 'partNumber' | 'length' | 'width' | 'height' | 'mass' | 'quantity' | 'body';
interface Row extends Record<Key, string> {
  description: string;
  material: string;
  imported: boolean; // read from files: what it still needs is marked, and a line under it says where its values came from
  from: Record<string, string>; // where a value was read, in the service's words, until it is typed over
  notes: string[]; // what the files disagree on or leave open
}
interface Imported {
  parts: { partNumber: string; description: string; material: string; size: Order['parts'][0]['size'] | null; mass: number | null; bodyDiameter: number | null; from: Record<string, string>; notes: string[] }[];
  skipped: { name: string; reason: string }[];
}

// source: the name the import gives the value this field shows. needed: the planner can't do without it. hint: what an empty field shows; the table's heads name the columns.
const FIELDS: { key: Key; hint: string; name: string; source: string; needed: boolean; loc: (i: number) => string }[] = [
  { key: 'partNumber', hint: 'Part number', name: 'part number', source: 'partNumber', needed: true, loc: (i) => `parts.${i}.partNumber` },
  { key: 'length', hint: 'L', name: 'length', source: 'size', needed: true, loc: (i) => `parts.${i}.size.length` },
  { key: 'width', hint: 'W', name: 'width', source: 'size', needed: true, loc: (i) => `parts.${i}.size.width` },
  { key: 'height', hint: 'H', name: 'height', source: 'size', needed: true, loc: (i) => `parts.${i}.size.height` },
  { key: 'mass', hint: 'kg', name: 'weight', source: 'mass', needed: true, loc: (i) => `parts.${i}.mass` },
  { key: 'quantity', hint: 'How many?', name: 'quantity', source: '', needed: true, loc: (i) => `lines.${i}.quantity` },
  { key: 'body', hint: 'Ø', name: 'diameter if round', source: 'bodyDiameter', needed: false, loc: (i) => `parts.${i}.bodyDiameter` },
];
const blank = (): Row => ({ partNumber: '', description: '', material: '', length: '', width: '', height: '', mass: '', quantity: '1', body: '', imported: false, from: {}, notes: [] });
const text = (value: number | null | undefined) => (value == null ? '' : String(value));

let rows: Row[] = [blank()];
const cap = $<HTMLInputElement>('cap');

const SOURCES: Record<string, string> = { drawing: 'your drawing', model: 'your model', 'parts list': 'your parts list', 'parts file': 'your parts file', 'file name': 'the file name' };
const READ: Record<string, string> = { partNumber: 'part number', size: 'size', mass: 'weight', bodyDiameter: 'round body' };

const SQUARE = 101.6; // the drawings' grid: 4 in squares, the stock boxes' own cells
const ROOM = [208, 64]; // the most of its cell a drawing may take, in px
let drawings: [Row, HTMLElement][] = []; // each row's drawing, redrawn together: they share one scale

/** A field's text as a size or a count: 0 when it is not a number above 0. */
const amount = (text: string) => {
  const value = typed(text);
  return typeof value === 'number' && value > 0 ? value : 0;
};
const missing = (row: Row) => FIELDS.filter((field) => field.needed && (field.key === 'partNumber' ? !row[field.key].trim() : !amount(row[field.key]))); // a size, weight or count is there once it reads as a number above 0

/** The line under an imported row: where its values were read, and what the files leave open. */
function note(row: Row) {
  const read = new Map<string, string[]>(); // where -> what was read there
  for (const [what, where] of Object.entries(row.from)) read.set(where, [...(read.get(where) ?? []), READ[what] ?? what]);
  return [
    read.size > 0 && h('span', {}, capital([...read].map(([where, what]) => `${what.join(', ')} from ${SOURCES[where] ?? where}`).join(' · '))),
    ...row.notes.map((each) => h('span', { class: 'flag' }, each)),
  ];
}

/** Every part drawn from above on the boxes' 4 in grid, length across and width down, at the one scale that fits the longest and widest. A round part is drawn with rounded ends. */
function drawShapes() {
  const sized = rows.filter((row) => amount(row.length) && amount(row.width));
  const scale = Math.min(0.5, ...sized.map((row) => Math.min(ROOM[0] / amount(row.length), ROOM[1] / amount(row.width)))); // px a mm; a small part alone is not blown up
  for (const [row, drawing] of drawings) {
    const [length, width] = [amount(row.length), amount(row.width)];
    drawing.style.backgroundSize = `${SQUARE * scale}px ${SQUARE * scale}px`;
    drawing.replaceChildren(...real([length > 0 && width > 0 && h('i', { class: amount(row.body) ? 'round' : '', style: `width: ${length * scale}px; height: ${width * scale}px` })]));
  }
}

/** How far the parts are from ready: counted at the top, and at the foot what each still needs and what the order comes to so far. */
function tally() {
  const waiting = rows.flatMap((row, i) => (missing(row).length ? [{ name: row.description || row.partNumber.trim() || `Part ${i + 1}`, needs: missing(row).map((field) => field.name) }] : []));
  put('progress', h('strong', {}, `${rows.length - waiting.length} of ${rows.length} ready`), h('small', {}, waiting.length ? `${waiting.length} to fill in` : 'All filled in'),
    h('span', { class: 'bar' }, ...rows.map((row) => h('i', { class: missing(row).length ? '' : 'done' }))));
  const count = rows.reduce((n, row) => n + amount(row.quantity), 0), weight = rows.reduce((sum, row) => sum + amount(row.quantity) * amount(row.mass), 0);
  $('still').classList.toggle('done', !waiting.length);
  const said = waiting.length === 1 ? `${waiting[0].name} still needs a ${and(waiting[0].needs)}.` : waiting.length ? `${waiting.length} parts still need details: ${and(waiting.map((each) => each.name))}.` : 'Every part is ready.';
  put('still', h('b', {}, said), count > 0 && ` So far: ${many(count, 'part')}, ${kg(weight)}.`);
}

/** One row per part: drawn from above, what it is, its size, weight, round body and how many. */
export function drawRows() {
  drawings = [];
  put('lines', ...rows.map((row, i) => {
    const name = h('h3', {}), under = h('p', { class: 'note' }), drawing = h('span', { class: 'drawing' });
    drawings.push([row, drawing]);
    const mark = () => { // redone as the customer types, without redrawing the row they are typing in
      inputs.forEach((input, n) => input.classList.toggle('needed', row.imported && FIELDS[n].needed && !row[FIELDS[n].key].trim()));
      name.textContent = row.description;
      name.hidden = !row.description;
      under.replaceChildren(...real(note(row)));
      drawShapes();
      tally();
    };
    const inputs = FIELDS.map((field) => h('input', {
      value: row[field.key], placeholder: field.hint, 'data-loc': field.loc(i), 'aria-label': `Part ${i + 1} ${field.name}`, autocomplete: 'off',
      inputmode: field.key === 'partNumber' ? 'text' : 'decimal',
      input: (event) => {
        row[field.key] = (event.target as HTMLInputElement).value;
        if (field.key === 'partNumber') row.description = ''; // it described the part this row had before
        delete row.from[field.source]; // typed now, not read
        mark();
      },
    }));
    const field = (key: Key) => inputs[FIELDS.findIndex((each) => each.key === key)];
    const step = (by: number) => () => {
      row.quantity = field('quantity').value = String(Math.max(1, Math.round(amount(row.quantity)) + by));
      mark();
    };
    mark();
    return h('div', { class: 'part', role: 'group', 'aria-label': `Part ${i + 1}` },
      drawing,
      h('div', { class: 'what' }, name, h('p', { class: 'id' }, field('partNumber'), row.material && h('span', {}, row.material)), row.imported && under),
      h('span', { class: 'size' }, field('length'), '×', field('width'), '×', field('height')),
      field('mass'),
      field('body'),
      h('span', { class: 'count' },
        h('button', { type: 'button', 'aria-label': `One fewer of part ${i + 1}`, click: step(-1) }, '−'), field('quantity'),
        h('button', { type: 'button', 'aria-label': `One more of part ${i + 1}`, click: step(1) }, '+')),
      h('button', { type: 'button', class: 'remove', 'aria-label': `Remove part ${i + 1}`, disabled: rows.length === 1, click: () => {
        rows.splice(i, 1);
        drawRows();
      } }, '×'));
  }));
  drawShapes(); // again now that every row's drawing is in: the scale is the whole table's
}

/** These rows and this cap in the form, with nothing read from files and nothing refused. */
function load(next: Row[], max: string) {
  rows = next;
  cap.value = max;
  put('reading');
  put('imported');
  put('unused');
  showErrors([]);
  drawRows();
}

export function fill(order: Order) {
  load(order.lines.map((line) => {
    const part = partOf(order, line.partNumber)!;
    return {
      ...blank(), partNumber: part.partNumber, description: part.description ?? '', material: part.material ?? '', length: text(part.size.length), width: text(part.size.width),
      height: text(part.size.height), mass: text(part.mass), quantity: text(line.quantity), body: text(part.bodyDiameter),
    };
  }), text(order.shipping?.maxBoxMass));
}

/** The customer's own files, read by the service into rows. A part that is already in the form stays in its place and keeps whatever the files don't say. */
async function bring(files: File[]) {
  if (!files.length) return;
  const said = document.body.dataset.screen === 'check' ? 'imported' : 'reading'; // how it goes is said on the step the customer is on
  const body = new FormData();
  for (const file of files) body.append('files', file);
  put(said, loader(), ' Reading your files… ');
  put('unused');
  try {
    const response = await fetch('/api/import', { method: 'POST', body });
    const data: Imported & { detail?: unknown } = await response.json();
    if (!response.ok) {
      put(said, h('span', { class: 'fail' }, typeof data.detail === 'string' ? `${data.detail} ` : `We couldn't read those files (the service answered ${response.status}). `));
      return;
    }
    const unused = data.skipped.map((each) => h('li', {}, `Not used: ${each.name}. ${each.reason}`));
    if (!data.parts.length) {
      const none = 'No parts could be read from those files. You can type them in instead. ';
      if (said === 'reading') put('reading', none, h('ul', {}, ...unused));
      else {
        put('imported', none);
        put('unused', ...unused);
      }
      return;
    }
    const typedIn = (row: Row) => FIELDS.some((field) => field.key !== 'quantity' && row[field.key].trim());
    const same = (row: Row, number: string) => row.partNumber.trim() === number;
    const read = data.parts.map((part): Row => {
      const old = rows.find((row) => same(row, part.partNumber));
      const now: Row = {
        ...blank(), partNumber: part.partNumber, description: part.description || old?.description || '', material: part.material || old?.material || '', length: text(part.size?.length),
        width: text(part.size?.width), height: text(part.size?.height), mass: text(part.mass), quantity: '', body: text(part.bodyDiameter),
        imported: true, from: { ...old?.from, ...part.from }, notes: part.notes,
      };
      for (const field of FIELDS) now[field.key] ||= old?.[field.key] ?? '';
      return now;
    });
    rows = [
      ...rows.filter(typedIn).map((row) => read.find((part) => same(row, part.partNumber)) ?? row),
      ...read.filter((part) => !rows.some((row) => same(row, part.partNumber))),
    ];
    showErrors([]);
    drawRows();
    put('reading');
    put('imported', `We read ${many(read.length, 'part')} from your files. `);
    put('unused', ...unused);
    navigate('#/new/check');
  } catch (error) {
    put(said);
    failed(error);
  }
}

/** What was typed, for the service to judge: a number where it reads as one, null where blank, the text itself otherwise. */
function typed(text: string) {
  const trimmed = text.trim();
  return trimmed === '' ? null : Number.isFinite(Number(trimmed)) ? Number(trimmed) : trimmed;
}

const order = () => ({
  schema: 'order',
  schemaVersion: '1.0.0',
  units: { length: 'mm', mass: 'kg' },
  lines: rows.map((row, i) => ({ line: i + 1, partNumber: row.partNumber.trim(), quantity: typed(row.quantity) })),
  parts: rows.map((row) => ({
    partNumber: row.partNumber.trim(), description: row.description.trim(), material: row.material.trim(),
    size: { length: typed(row.length), width: typed(row.width), height: typed(row.height) },
    mass: typed(row.mass),
    bodyDiameter: typed(row.body), // blank = not a round part
  })),
  shipping: { maxBoxMass: typed(cap.value) },
});

let submitting = false;
async function submit(event: Event) {
  event.preventDefault();
  if (submitting) return;
  const button = $('form').querySelector<HTMLButtonElement>('button[type="submit"]');
  submitting = true;
  if (button) button.disabled = true;
  try {
    const { status, data } = await api<Job & { detail: Refused[] }>('jobs', order());
    if (status === 422) return showErrors(data.detail);
    load([blank()], ''); // the order is kept with its job, and Edit parts brings it back: New starts clean
    navigate(`#/orders/${data.id}`);
  } catch (error) {
    failed(error);
  } finally {
    submitting = false;
    if (button) button.disabled = false;
  }
}

$('form').addEventListener('submit', submit);
$('add').addEventListener('click', () => {
  rows.push(blank());
  drawRows();
});
$('files').addEventListener('change', (event) => {
  const input = event.target as HTMLInputElement;
  void bring(Array.from(input.files ?? []));
  input.value = ''; // so that choosing the same file again still counts as a change
});
// Step 1 and Step 2 take a drop anywhere on the page: missing the box must not make the browser open the file in place of the page
const onForm = () => document.body.dataset.screen === 'bring' || document.body.dataset.screen === 'check';
let dragDepth = 0;
window.addEventListener('dragenter', (event) => {
  if (!onForm()) return;
  event.preventDefault();
  if (++dragDepth === 1) $('drop').classList.add('over');
});
window.addEventListener('dragover', (event) => {
  if (!onForm()) return;
  event.preventDefault();
});
window.addEventListener('dragleave', () => {
  if (dragDepth > 0 && --dragDepth === 0) $('drop').classList.remove('over');
});
window.addEventListener('drop', (event) => {
  dragDepth = 0;
  $('drop').classList.remove('over');
  if (!onForm()) return;
  event.preventDefault();
  void bring(Array.from(event.dataTransfer?.files ?? []));
});
