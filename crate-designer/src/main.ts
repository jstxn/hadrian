// The planner's page, one screen at a time: bring your parts (files, or typed), check the details, then your crates.
// The crates show all at once as pictures; from there one opens in 3D, and the plan opens as a sheet to print.
// What a packer needs (piece codes, checks, other plans) and earlier runs are folded away.
// Every rule lives in the service (pipeline/app.py and planner.py); this only sends an order and shows what comes back.
import { createView, pictures, type Box, type Pick } from './view.ts';

interface Check { n: number; name: string; result: 'pass' | 'flag' | 'fail' | 'skipped'; reason: string }
interface Strategy {
  rank: number; name: string; how: string; boxes: Box[]; boxCount: number; netKg: number; volumeM3: number;
  pickList: Pick[]; checks: Check[]; warnings: string[];
}
interface Result {
  schema: 'plan'; schemaVersion: '1.0.0';
  outcome: 'crates' | 'carton' | 'ask_customer' | 'custom_crate' | 'over_limit'; summary: string; checks: Check[]; strategies: Strategy[];
  dropped: { name: string; how: string; reason: string }[]; tried: number; found: number;
}
interface Order {
  schema: 'order'; schemaVersion: '1.0.0';
  lines: { line: number; partNumber: string; quantity: number }[];
  parts: { partNumber: string; description: string; size: { length: number; width: number; height: number }; mass: number | null; bodyDiameter: number | null }[];
  shipping: { maxBoxMass: number | null };
}
interface Job {
  id: string; submittedAt: string; status: 'running' | 'done' | 'failed'; tried: number; total: number; error: string | null;
  title?: string; summary?: string | null; order?: Order; result?: Result | null;
}
// one row of the form is one order line and its part, as typed or as read from the customer's files. The description has no field: it rides along.
type Key = 'partNumber' | 'length' | 'width' | 'height' | 'mass' | 'quantity' | 'body';
interface Row extends Record<Key, string> {
  description: string;
  imported: boolean; // read from files: what it still needs is marked, and a line under it says where its values came from
  from: Record<string, string>; // where a value was read, in the service's words, until it is typed over
  notes: string[]; // what the files disagree on or leave open
}
interface Imported {
  parts: { partNumber: string; description: string; size: Order['parts'][0]['size'] | null; mass: number | null; bodyDiameter: number | null; from: Record<string, string>; notes: string[] }[];
  skipped: { name: string; reason: string }[];
}

type Child = Node | string | null | false | undefined;
const real = (children: Child[]) => children.filter((child): child is Node | string => child != null && child !== false);
/** An element with attributes, listeners and children. Text goes in as text, never as markup. */
function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Record<string, string | boolean | ((event: Event) => void)> = {}, ...children: Child[]) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (typeof value === 'function') element.addEventListener(name, value);
    else if (value !== false) element.setAttribute(name, value === true ? '' : value);
  }
  element.append(...real(children));
  return element;
}
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const put = (id: string, ...children: Child[]) => $(id).replaceChildren(...real(children));

// source: the name the import gives the value this field shows. needed: the planner can't do without it.
const FIELDS: { key: Key; label: string; name: string; source: string; needed: boolean; loc: (i: number) => string }[] = [
  { key: 'partNumber', label: 'Part number', name: 'part number', source: 'partNumber', needed: true, loc: (i) => `parts.${i}.partNumber` },
  { key: 'length', label: 'Length mm', name: 'length', source: 'size', needed: true, loc: (i) => `parts.${i}.size.length` },
  { key: 'width', label: 'Width mm', name: 'width', source: 'size', needed: true, loc: (i) => `parts.${i}.size.width` },
  { key: 'height', label: 'Height mm', name: 'height', source: 'size', needed: true, loc: (i) => `parts.${i}.size.height` },
  { key: 'mass', label: 'Kg each', name: 'weight', source: 'mass', needed: true, loc: (i) => `parts.${i}.mass` },
  { key: 'quantity', label: 'How many', name: 'how many', source: '', needed: true, loc: (i) => `lines.${i}.quantity` },
  { key: 'body', label: 'Ø mm, if round', name: 'diameter if round', source: 'bodyDiameter', needed: false, loc: (i) => `parts.${i}.bodyDiameter` },
];
const blank = (): Row => ({ partNumber: '', description: '', length: '', width: '', height: '', mass: '', quantity: '1', body: '', imported: false, from: {}, notes: [] });
const text = (value: number | null | undefined) => (value == null ? '' : String(value));

type Screen = 'bring' | 'check' | 'crates' | 'crate' | 'sheet';

let rows: Row[] = [blank()];
let screen: Screen = 'bring';
let open: { job: Job; strategy: number; box: number } | null = null;
let shots = { of: '', urls: [] as string[] }; // still pictures of the crates of the open plan, taken once per plan
let watching = 0; // the newest poll loop; an older one stops when it sees it has been replaced

const cap = $<HTMLInputElement>('cap');
const view = createView($('canvas'), (text) => ($('hover').textContent = text || 'Drag to turn, scroll to zoom. Point at a piece to see what it is.'));

/** Show one screen of the flow. One crate in 3D and the packing plan both belong to step 3. */
function go(to: Screen) {
  screen = to;
  for (const each of document.querySelectorAll<HTMLElement>('[data-on]')) each.hidden = !each.dataset.on!.split(' ').includes(to);
  for (const button of document.querySelectorAll<HTMLButtonElement>('#steps button')) {
    const step = button.dataset.go;
    button.disabled = step === 'crates' && !open; // nothing to show there before a first run
    if (step === to || (step === 'crates' && (to === 'crate' || to === 'sheet'))) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  }
  scrollTo(0, 0);
  document.querySelector('main')!.focus({ preventScroll: true }); // the button that brought us here may be gone: keyboard and screen reader go on from the top of the new screen
  if (open) drawResult(); // the 3D view can only be drawn once its screen is showing
}

// ---- the form ----

const SOURCES: Record<string, string> = { drawing: 'your drawing', model: 'your model', 'parts list': 'your parts list', 'parts file': 'your parts file', 'file name': 'the file name' };
const READ: Record<string, string> = { partNumber: 'part number', size: 'size', mass: 'weight', bodyDiameter: 'round body' };

/** The line under an imported row: where its values were read, what it still needs and what the files leave open. */
function note(row: Row) {
  const read = new Map<string, string[]>(); // where -> what was read there
  for (const [what, where] of Object.entries(row.from)) read.set(where, [...(read.get(where) ?? []), READ[what] ?? what]);
  const needs = FIELDS.filter((field) => field.needed && !row[field.key].trim()).map((field) => field.name);
  return [
    read.size > 0 && h('span', {}, capital([...read].map(([where, what]) => `${what.join(', ')} from ${SOURCES[where] ?? where}`).join(' · '))),
    needs.length > 0 && h('span', { class: 'flag' }, `Still needed: ${needs.join(', ')}.`),
    ...row.notes.map((each) => h('span', { class: 'flag' }, each)),
  ];
}

/** One row per part: what it is called, then its number, three sizes, weight, count and round body. */
function drawRows() {
  put('lines', ...rows.map((row, i) => {
    const name = h('h3', {}), under = h('p', { class: 'note' });
    const mark = () => { // redone as the customer types, without redrawing the row they are typing in
      inputs.forEach((input, n) => input.classList.toggle('needed', row.imported && FIELDS[n].needed && !row[FIELDS[n].key].trim()));
      name.textContent = row.description;
      name.hidden = !row.description;
      under.replaceChildren(...real(note(row)));
    };
    const inputs = FIELDS.map((field) => h('input', {
      value: row[field.key], 'data-loc': field.loc(i), 'aria-label': `Part ${i + 1} ${field.name}`, autocomplete: 'off',
      inputmode: field.key === 'partNumber' ? 'text' : 'decimal',
      input: (event) => {
        row[field.key] = (event.target as HTMLInputElement).value;
        if (field.key === 'partNumber') row.description = ''; // it described the part this row had before
        delete row.from[field.source]; // typed now, not read
        mark();
      },
    }));
    mark();
    return h('div', { class: 'part', role: 'group', 'aria-label': `Part ${i + 1}` },
      name,
      ...FIELDS.map((field, n) => h('label', {}, h('span', {}, field.label), inputs[n])),
      h('button', { type: 'button', 'aria-label': `Remove part ${i + 1}`, disabled: rows.length === 1, click: () => {
        rows.splice(i, 1);
        drawRows();
      } }, '×'),
      row.imported && under);
  }));
}

function fill(order: Order) {
  rows = order.lines.map((line) => {
    const part = order.parts.find((each) => each.partNumber === line.partNumber)!;
    return {
      ...blank(), partNumber: part.partNumber, description: part.description, length: text(part.size.length), width: text(part.size.width),
      height: text(part.size.height), mass: text(part.mass), quantity: text(line.quantity), body: text(part.bodyDiameter),
    };
  });
  cap.value = text(order.shipping.maxBoxMass);
  put('imported');
  put('unused');
  showErrors([]);
  drawRows();
}

/** The customer's own files, read by the service into rows. A part that is already in the form stays in its place and keeps whatever the files don't say. */
async function bring(files: File[]) {
  if (!files.length) return;
  const body = new FormData();
  for (const file of files) body.append('files', file);
  put('imported', 'Reading your files…');
  put('unused');
  try {
    const response = await fetch('/api/import', { method: 'POST', body });
    const data: Imported & { detail?: unknown } = await response.json();
    if (!response.ok) {
      put('imported', h('span', { class: 'fail' }, typeof data.detail === 'string' ? data.detail : `We couldn't read those files (the service answered ${response.status}).`));
      return;
    }
    const typedIn = (row: Row) => FIELDS.some((field) => field.key !== 'quantity' && row[field.key].trim());
    const same = (row: Row, number: string) => row.partNumber.trim() === number;
    const read = data.parts.map((part): Row => {
      const old = rows.find((row) => same(row, part.partNumber));
      const now: Row = {
        ...blank(), partNumber: part.partNumber, description: part.description || old?.description || '', length: text(part.size?.length),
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
    if (!rows.length) rows = [blank()];
    showErrors([]);
    drawRows();
    put('imported', read.length ? `Read ${read.length} part${read.length > 1 ? 's' : ''} from your files.` : 'No parts could be read from those files. You can type them in instead.');
    put('unused', ...data.skipped.map((each) => h('li', {}, `Not used: ${each.name}. ${each.reason}`)));
    if (read.length) go('check');
  } catch (error) {
    put('imported');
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
    partNumber: row.partNumber.trim(), description: row.description.trim(),
    size: { length: typed(row.length), width: typed(row.width), height: typed(row.height) },
    mass: typed(row.mass),
    bodyDiameter: typed(row.body), // blank = not a round part
  })),
  shipping: { maxBoxMass: typed(cap.value) },
});

/** Mark the fields the service refused, and say why in its words. */
function showErrors(errors: { loc: (string | number)[]; msg: string }[]) {
  document.querySelectorAll('[aria-invalid]').forEach((field) => field.removeAttribute('aria-invalid'));
  put('errors', ...errors.map((error) => {
    const field = document.querySelector<HTMLInputElement>(`[data-loc="${CSS.escape(error.loc.slice(1).join('.'))}"]`);
    field?.setAttribute('aria-invalid', 'true');
    return h('li', {}, `${field?.getAttribute('aria-label') ?? error.loc.slice(1).join(' ')}: ${field && !field.value.trim() ? 'please fill this in' : error.msg}`);
  }));
  if (errors.length) $('errors').scrollIntoView({ block: 'nearest' });
}

async function api<T>(path: string, body?: unknown): Promise<{ status: number; data: T }> {
  const response = await fetch(`/api/${path}`, body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) } : {});
  if (!response.ok && response.status !== 422) throw new Error(`the planner service answered ${response.status}`);
  return { status: response.status, data: await response.json() };
}
const failed = (error: unknown) => showErrors([{ loc: ['', 'Planner service'], msg: `${(error as Error).message}. Is it running on port 8000?` }]);

async function submit(event: Event) {
  event.preventDefault();
  try {
    const { status, data } = await api<Job & { detail: { loc: (string | number)[]; msg: string }[] }>('jobs', order());
    showErrors(status === 422 ? data.detail : []);
    if (status === 422) return;
    await watch(data.id);
  } catch (error) {
    failed(error);
  }
}

// ---- runs and results ----

/** Go to the crates screen with this job, and follow it there until the workers are done with it. */
async function watch(id: string) {
  const mine = ++watching;
  for (let first = true; ; first = false) {
    const { data: job } = await api<Job>(`jobs/${id}`);
    if (mine !== watching) return;
    open = { job, strategy: 0, box: 0 };
    if (first) go('crates'); // which draws it
    else drawResult();
    void drawRuns();
    if (job.status !== 'running') return;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
}

async function drawRuns() {
  const { data: jobs } = await api<Job[]>('jobs');
  $('history').hidden = jobs.length === 0;
  put('history', h('summary', {}, `Earlier runs (${jobs.length})`), h('ol', { class: 'list' }, ...jobs.map((job) => h('li', {}, h('button', {
    type: 'button', 'aria-pressed': String(job.id === open?.job.id),
    click: () => watch(job.id).then(() => open?.job.order && fill(open.job.order)).catch(failed), // back in the form, to edit and send again
  }, job.title ?? job.id, h('small', {}, `${new Date(job.submittedAt).toLocaleTimeString()} · ${job.summary ?? job.error ?? job.status}`))))));
}

const num = (value: number) => String(Math.round(value * 10) / 10);
const kg = (value: number) => `${num(value)} kg`;
const dims = (values: number[]) => values.map((value) => Math.round(value)).join(' × ');
const named = (box: Box) => `Crate ${box.box}${box.count > 1 ? ` · ${box.count} alike` : ''}`;
const contents = (box: Box) => box.contents.map((c) => `${c.count} × ${c.partNumber}${c.turn ? ' turned a quarter turn' : ''}${c.side ? ` at the ${c.side === 'W' ? 'west' : 'east'} wall` : ''}`).join(', ');
const holds = (box: Box, order?: Order) => box.contents.map((c) => {
  const name = order?.parts.find((part) => part.partNumber === c.partNumber)?.description;
  return `${c.count} × ${c.partNumber}${name ? ` (${name.toLowerCase()})` : ''}`;
}).join(', ') + (box.count > 1 ? ' each' : '');
const capital = (sentence: string) => sentence.charAt(0).toUpperCase() + sentence.slice(1);
const crates = (n: number) => `${n === 1 ? 'One' : n} crate${n === 1 ? '' : 's'}`;
const picks = (list: Pick[]) => h('table', {}, h('tbody', {}, ...list.map((pick) =>
  h('tr', {}, h('td', {}, pick.thicknessIn == null ? pick.piece : `${pick.piece} ${pick.thicknessIn} in`), h('td', {}, String(pick.count))))));
const tr = (cell: 'th' | 'td', ...cells: Child[]) => h('tr', {}, ...cells.map((each) => h(cell, {}, each)));

/** Everything the open job has to show: the answer and its crates, one crate in 3D, and the sheet to print. */
function drawResult() {
  const job = open!.job, result = job.result, order = job.order;
  const plans = result?.strategies ?? [];
  const strategy = plans[open!.strategy];
  const boxes = strategy?.boxes ?? [];
  const box = boxes[open!.box] ?? null;
  const plan = `${job.id}/${open!.strategy}`;
  if (boxes.length && shots.of !== plan) shots = { of: plan, urls: pictures(boxes) };
  const picture = (i: number) => h('img', { src: shots.urls[i] ?? '', alt: '' });

  const checks = strategy?.checks ?? result?.checks ?? [];
  const count = (kind: Check['result']) => checks.filter((c) => c.result === kind).length;
  const trouble = checks.filter((c) => c.result === 'flag' || c.result === 'fail');
  const verdict = trouble.length ? `Checks: ${trouble.map((c) => c.name.toLowerCase()).join(', ')} flagged` : 'Checks: all clear';
  const tally = `${count('pass')} passed${count('skipped') ? `, ${count('skipped')} not run` : ''}`;

  // the answer, and every crate of it at once
  put('rank', strategy && plans.length > 1 ? (open!.strategy ? `Option ${strategy.rank} of ${plans.length}` : `Best of ${plans.length} plans`) : null);
  $('headline').textContent = job.status === 'running' ? 'Working out your crates…' : job.status === 'failed' ? 'We couldn’t plan this order'
    : !strategy ? 'No crate plan yet'
    : strategy.boxCount ? crates(strategy.boxCount) : 'A carton will do';
  $('status').textContent = job.status === 'running' ? `Tried ${job.tried} of ${job.total} ways to pack it so far.`
    : job.status === 'failed' ? String(job.error)
    : !strategy ? result!.summary
    : !strategy.boxCount ? `No crate needed. ${capital(strategy.how)} · ${kg(strategy.netKg)} of parts`
    : `${kg(strategy.netKg)} of parts · ${trouble.length ? `${trouble.length} check${trouble.length > 1 ? 's' : ''} flagged` : 'no checks flagged'}`;
  put('ordered', ...(order ? [
    h('p', { class: 'kicker' }, 'Your order'),
    h('ul', {}, ...order.lines.map((line) => h('li', {}, `${line.quantity} × ${order.parts.find((part) => part.partNumber === line.partNumber)?.description || line.partNumber}`))),
    h('button', { type: 'button', click: () => go('check') }, 'Edit parts'),
  ] : []));
  put('boxes', ...boxes.map((b, i) => h('button', { type: 'button', class: 'tile', click: () => {
    open!.box = i;
    go('crate');
  } }, picture(i),
  h('span', {}, h('strong', {}, named(b)), h('small', {}, `Holds ${holds(b, order)}`)),
  h('span', {}, h('strong', {}, `${dims(b.outside)} mm`), h('small', {}, `${kg(b.netKg)} of parts${b.count > 1 ? ' each' : ''}`)))));
  $('tosheet').hidden = !boxes.length; // a carton, or no plan at all, has nothing to print

  $('checks').hidden = checks.length === 0;
  if (trouble.length) $<HTMLDetailsElement>('checks').open = true; // a flag is worth reading; ten passes are not
  put('checks',
    h('summary', {}, verdict, h('small', {}, ` · ${tally}`)),
    h('ul', {}, ...checks.map((c) => h('li', {}, h('span', { class: `badge ${c.result}` }, c.result), h('span', {}, `${c.n}. ${c.name}. ${c.reason}`)))),
    strategy?.warnings.length ? h('h3', {}, 'Known limits') : null,
    h('ul', { class: 'notes' }, ...(strategy?.warnings ?? []).map((text) => h('li', {}, text))),
  );

  const flags = (s: Strategy) => s.checks.filter((c) => c.n >= 8 && c.result === 'flag').map((c) => c.name.toLowerCase()); // its own, not the order's
  $('plans').hidden = plans.length < 2 && !result?.dropped.length;
  put('plans',
    h('summary', {}, plans.length > 1 ? `Compare plans (${plans.length})` : `Crate plans not offered (${result?.dropped.length})`),
    result ? h('p', { class: 'dim' }, `${result.tried} options tried, ${result.found} distinct plans, the best ${plans.length} kept.`) : null,
    h('ol', { class: 'list' }, ...(plans.length > 1 ? plans : []).map((s, i) => h('li', {}, h('button', {
      type: 'button', 'aria-pressed': String(i === open!.strategy), click: () => {
        open = { job, strategy: i, box: 0 };
        drawResult();
      },
    }, `${s.rank}. ${s.name}`, h('small', {}, `${s.how}${s.boxes.length ? ` · ${s.volumeM3} m³ shipped` : ''}`),
    ...s.boxes.map((b) => h('small', {}, `${b.count > 1 ? `${b.count} × ` : ''}${b.boxType}: ${contents(b)}`)),
    flags(s).length > 0 && h('small', { class: 'flag' }, `flagged: ${flags(s).join(', ')}`))))),
    result?.dropped.length ? h('p', { class: 'dim' }, `${result.dropped.length} crate plans not offered: a carton may do, and these would leave parts loose.`) : null,
    ...(result?.dropped ?? []).map((d) => h('p', { class: 'dim' }, `${d.name}: ${d.reason}`)),
  );

  // one crate in 3D, with what a packer needs folded away beside it
  put('details', ...(box ? [
    h('p', { class: 'kicker' }, named(box)),
    h('h2', {}, dims(box.outside)),
    h('p', { class: 'dim' }, 'mm, measured outside'),
    h('h3', {}, 'Holds'),
    h('p', {}, holds(box, order)),
    h('h3', {}, 'Weight of parts'),
    h('p', {}, `${kg(box.netKg)}${box.count > 1 ? ' each' : ''}`),
    h('details', {}, h('summary', {}, 'For the packer'),
      h('p', {}, `${box.boxType} box, ${box.cells.join(' × ')} cells: ${contents(box)}`),
      h('p', { class: 'dim' }, `Limit ${box.limitKg} kg of parts (placeholder)`),
      h('h3', {}, box.count > 1 ? 'Pick list, each crate' : 'Pick list'),
      picks(box.pickList),
      strategy!.boxCount > 1 && h('h3', {}, `Pick list, all ${strategy!.boxCount} crates`),
      strategy!.boxCount > 1 && picks(strategy!.pickList)),
  ] : []));
  put('switch', ...(boxes.length > 1 ? boxes : []).map((b, i) => h('button', { type: 'button', 'aria-pressed': String(i === open!.box), click: () => {
    open!.box = i;
    drawResult();
  } }, picture(i), named(b))));
  if (screen === 'crate') view.show(box);

  // the same plan as a sheet to print
  const pieces = order?.lines.reduce((sum, line) => sum + line.quantity, 0) ?? 0;
  put('paper', ...(order && strategy && boxes.length ? [
    h('div', { class: 'top' },
      h('div', {}, h('h2', {}, 'Packing plan'), h('p', { class: 'dim' }, `${order.lines.length} part type${order.lines.length > 1 ? 's' : ''} · ${pieces} piece${pieces > 1 ? 's' : ''} · ${new Date(job.submittedAt).toLocaleDateString()}`)),
      h('div', {}, h('p', { class: 'big' }, crates(strategy.boxCount)), h('p', { class: 'dim' }, `${kg(strategy.netKg)} of parts`))),
    h('h3', {}, 'What you are shipping'),
    h('table', {},
      h('thead', {}, tr('th', 'Part', 'Size, mm', 'kg each', 'Qty', 'kg')),
      h('tbody', {}, ...order.lines.map((line) => {
        const part = order.parts.find((each) => each.partNumber === line.partNumber);
        return tr('td', h('span', {}, h('small', {}, line.partNumber), part?.description), part && dims([part.size.length, part.size.width, part.size.height]),
          part?.mass != null && num(part.mass), String(line.quantity), part?.mass != null && num(part.mass * line.quantity));
      })),
      h('tfoot', {}, tr('td', 'Total', null, null, String(pieces), num(strategy.netKg)))),
    h('h3', {}, 'Your crates'),
    h('table', {},
      h('thead', {}, tr('th', 'Crate', null, 'Outside, mm', 'kg of parts')),
      h('tbody', {}, ...boxes.map((b, i) => tr('td', picture(i), h('span', {}, h('strong', {}, named(b)), h('small', {}, `Holds ${holds(b, order)}`)),
        dims(b.outside), `${num(b.netKg)}${b.count > 1 ? ' each' : ''}`)))),
    h('p', { class: 'dim' }, `${verdict} · ${tally}`),
  ] : []));
}

// ---- start ----

$('form').addEventListener('submit', submit);
for (const button of document.querySelectorAll<HTMLElement>('[data-go]')) button.addEventListener('click', () => go(button.dataset.go as Screen));
$('print').addEventListener('click', () => window.print());
$('add').addEventListener('click', () => {
  rows.push(blank());
  drawRows();
});
$('files').addEventListener('change', (event) => {
  const input = event.target as HTMLInputElement;
  void bring(Array.from(input.files ?? []));
  input.value = ''; // so that choosing the same file again still counts as a change
});
// the whole page takes a drop: missing the box must not make the browser open the file in place of the page
window.addEventListener('dragover', (event) => {
  event.preventDefault();
  $('drop').classList.add('over');
});
window.addEventListener('dragleave', () => $('drop').classList.remove('over'));
window.addEventListener('drop', (event) => {
  event.preventDefault();
  $('drop').classList.remove('over');
  void bring(Array.from(event.dataTransfer?.files ?? []));
});
drawRows();
go('bring');
api<{ name: string; order: Order }[]>('presets')
  .then(({ data }) => {
    const samples = $<HTMLSelectElement>('presets');
    samples.append(...data.map((sample, i) => h('option', { value: String(i) }, sample.name)));
    samples.addEventListener('change', () => {
      if (samples.value) {
        fill(data[Number(samples.value)].order);
        go('check');
      }
      samples.value = ''; // back to the prompt: the rows now show what was loaded
    });
  })
  .then(drawRuns)
  .catch(failed);
