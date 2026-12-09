// One order, opened on its crates: a list beside the open crate, live in 3D, and that crate's figures (details.ts).
// The list holds the order and its plans; the picked plan holds its crates, its print buttons and its checks.
import { $, h, loader, navigate, put } from '../dom';
import { answer, capital, dims, kg, many, when } from '../format';
import type { Order } from '../schema/order.schema';
import type { Box, Check, Plan, Strategy } from '../schema/plan.schema';
import { api, failed, flagged, oneByOne, partOf, type Job } from '../service';
import { createView } from '../view/live';
import { picture } from '../view/pictures';
import { drawCustomer } from './customer';
import { drawDetails } from './details';
import { drawFactory } from './factory';
import { fill } from './form';
import { showJson } from './plan-json';
import { most, scorecard, why } from './scores';
import { tooltip } from './tooltip';

export let open: { job: Job; strategy: number; box: number } | null = null; // box: the crate picked, counted one by one along the plan
// still pictures of the open plan's box types, taken once per plan as fetched, and its crates one by one: a box type of three alike is three crates
let row = { of: null as Box[] | null, crates: [] as Box[] };
let tab = { of: null as unknown, on: '' }; // the checks group on show, for the plan it was picked on: another plan opens on its own default
let listed: unknown = null; // the plans on show, by the result they came in: a pick only moves the highlight, so open scorecards stay open
let watching = 0; // the newest poll loop; an older one stops when it sees it has been replaced

const view = createView($('canvas'), (hit, event) => tooltip(hit, event, row.crates, open?.job.order), (crate) => { // a crate clicked in the 3D view is picked, as from the list
  if (!open) return;
  open.box = crate;
  drawResult();
});
const pressed = (id: string) => $(id).getAttribute('aria-pressed') === 'true';
const press = (id: string, on: boolean) => $(id).setAttribute('aria-pressed', String(on));
let wasBare = false; // whether "Hide box" was on before "View layers" turned it on
function setExplode(apart: boolean, instant = false) {
  press('explode', apart);
  $('explode').textContent = apart ? 'Put layers back' : 'View layers';
  if (apart) wasBare = pressed('bare');
  press('bare', apart || wasBare);
  view.hideBox(pressed('bare'));
  view.explode(apart, instant);
}
$('explode').addEventListener('click', () => setExplode(!pressed('explode')));
$('tojson').addEventListener('click', () => open?.job.result && showJson(open.job.id, open.job.result));
$('bare').addEventListener('click', () => {
  press('bare', !pressed('bare'));
  wasBare = pressed('bare'); // a choice made by hand is the one "Put layers back" goes back to
  view.hideBox(pressed('bare'));
});
$('press').addEventListener('click', () => {
  press('press', !pressed('press'));
  $('pressures').hidden = !pressed('press');
  view.pressure(pressed('press'));
});

put('wait', loader(), h('p', {}));
/** Cover the page with the loader and these words while an order is on its way or still being planned, so it never shows half of itself; null uncovers it. */
export function waiting(words: string | null) {
  $('wait').hidden = words == null;
  $('wait').lastElementChild!.textContent = words;
}

/** Stop any active poll loop when leaving an order screen; drop an unfinished job so returning resumes polling. */
export function stopWatching() {
  watching++;
  if (open?.job.status === 'running') open = null;
}

/** Open this job, and keep it up to date until the workers are done with it. False when the service no longer has it. */
export async function watch(id: string, onGone?: () => void) {
  const mine = ++watching;
  waiting('Opening the order');
  const first = await api<Job>(`jobs/${id}`);
  if (mine !== watching) return true;
  if (first.status === 404) {
    waiting(null);
    return false;
  }
  open = { job: first.data, strategy: 0, box: 0 };
  void (async () => {
    for (let job = first.data; job.status === 'running'; ) {
      await new Promise((resolve) => setTimeout(resolve, 250));
      if (mine !== watching) return;
      const next = await api<Job>(`jobs/${id}`);
      if (mine !== watching) return;
      if (next.status === 404) {
        open = null;
        waiting(null);
        onGone?.();
        return;
      }
      job = next.data;
      open = { job, strategy: 0, box: 0 };
      drawResult();
    }
  })().catch(failed);
  return true;
}

/** Everything the open job has to show: the answer and its crates, the open crate in 3D and in figures, and the sheets to print. */
export function drawResult() {
  const job = open!.job, result = job.result, order = job.order;
  const plans = result?.strategies ?? [];
  const strategy = plans[open!.strategy];
  const boxes = strategy?.boxes ?? [];
  if (boxes.length && row.of !== boxes) row = { of: boxes, crates: oneByOne(boxes) };
  const all = boxes.length ? row.crates : [];
  const box = all[open!.box] ?? null;
  const checks = strategy?.checks ?? result?.checks ?? [];

  waiting(job.status === 'running' && !$('result').hidden ? `Working out your crates: ${job.tried} of ${job.total} ways tried` : null);
  drawJob(job, strategy);
  put('boxes', ...all.map((b, i) => h('button', { type: 'button', 'aria-pressed': String(i === open!.box), 'aria-label': `Crate ${i + 1}: ${b.boxType}, ${kg(b.netKg)} of parts`, click: () => {
    open!.box = i;
    drawResult();
  } }, picture(b), `${i + 1} · ${b.boxType} · ${kg(b.netKg)}`)));
  $('toprint').hidden = !result; // nothing to print till the plan is in
  $('tofactory').hidden = !boxes.length; // a carton, or no plan at all, has no crates to pack
  drawChecks(checks, strategy, result);
  drawPlans(job, plans);

  drawDetails(all, open!.box, strategy, order);
  $('result').classList.toggle('open', box != null); // no crate to show (a carton, or still planning): the answer takes the whole screen
  const weights = Object.fromEntries((order?.parts ?? []).map((part) => [part.partNumber, part.mass as number])); // there are crates only once every part has a mass: check 5
  if (!$('result').hidden) {
    const crates = box ? all : [];
    const layered = crates.some((each) => each.pieces.some((p) => p.kind === 'deck'));
    if (!layered && pressed('explode')) { // reset exploded/hidden box state before showing a single-layer crate whose toggle is hidden
      wasBare = false;
      setExplode(false, true);
    }
    $('explode').hidden = view.show(crates, open!.box, weights) < 2; // only crates of layers can be pulled apart
  }
  if (!$('customer').hidden) drawCustomer(job, strategy, checks); // the sheets to print are drawn only while on show
  if (!$('factory').hidden) drawFactory(job, strategy, checks);
}

/** The order: its number and when it came, its name (or the answer), what it holds. */
function drawJob(job: Job, strategy: Strategy | undefined) {
  const result = job.result, order = job.order;
  const ordered = (line: Order['lines'][0]) => `${line.quantity} × ${partOf(order, line.partNumber)?.description || line.partNumber}`;
  put('rank', `${job.id} · ${when(job.submittedAt)}`, order && h('button', { type: 'button', class: 'link', click: () => {
    fill(order); // back in the form, to change it and send it again as a new order
    navigate('#/new/check');
  } }, 'Edit parts'));
  $('headline').textContent = job.name ?? (job.status === 'running' ? 'Working out your crates…' : job.status === 'failed' ? 'We couldn’t plan this order'
    : answer(result?.outcome, strategy));
  $('status').textContent = job.status === 'running' ? `Tried ${job.tried} of ${job.total} ways to pack it so far.`
    : job.status === 'failed' ? String(job.error)
    : !strategy ? result!.summary
    : !strategy.boxCount ? `No crate needed. ${capital(strategy.how)} · ${kg(strategy.netKg)} of parts`
    : `${kg(strategy.netKg)} of parts: ${order!.lines.map(ordered).join(' · ')}`;
  put('ordered', ...(order ? [
    h('p', { class: 'kicker' }, 'Parts ordered'),
    h('ul', {}, ...order.lines.map((line) => {
      const part = partOf(order, line.partNumber);
      return h('li', {}, ordered(line), part && h('small', {},
        [part.partNumber, `${dims([part.size.length, part.size.width, part.size.height])} mm`, part.mass != null && `${part.mass} kg each`].filter(Boolean).join(' · ')));
    })),
  ] : []));
}

/**
 * One line says how the checks went; a switch with a count for each group lists one group at a time, so the panel stays short.
 * It opens on the flags when there are any, else on the passes. Each check has a dot for its result; checks skipped for the
 * same reason share one line.
 */
function drawChecks(checks: Check[], strategy: Strategy | undefined, result: Plan | null | undefined) {
  $('checks').hidden = checks.length === 0;
  const MARK: Record<Check['result'], string> = { pass: '✓', flag: '!', fail: '✕', skipped: '–' };
  const trouble = flagged(checks), limits = strategy?.warnings ?? [];
  const groups = [['flagged', 'Flagged', trouble], ['passed', 'Passed', checks.filter((c) => c.result === 'pass')],
    ['skipped', 'Not run', checks.filter((c) => c.result === 'skipped')], ['limits', 'Limits', limits]] as const;
  if (tab.of !== (strategy ?? result) || !groups.some(([key, , list]) => key === tab.on && list.length)) {
    tab = { of: strategy ?? result, on: trouble.length ? 'flagged' : 'passed' };
  }
  const named = (list: Check[]) => list.map((c) => h('span', {}, h('span', { class: 'n', 'aria-hidden': 'true' }, MARK[c.result]), c.name));
  const lines = (list: Check[]) => [...list.reduce((by, c) => by.set(c.reason, [...(by.get(c.reason) ?? []), c]), new Map<string, Check[]>()).values()]
    .map((same) => h('li', { class: same[0].result }, h('b', {}, ...named(same)), h('small', {}, same[0].reason)));
  put('checks',
    h('p', { class: trouble.length ? 'verdict' : 'verdict clear' }, trouble.length ? `${many(trouble.length, 'check')} flagged` : 'All checks clear'),
    h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'Checks' }, ...groups.map(([key, label, list]) => h('button', {
      type: 'button', role: 'tab', class: key, 'aria-selected': String(key === tab.on), disabled: !list.length, click: () => {
        tab.on = key;
        drawResult();
      } }, h('b', {}, String(list.length)), label))),
    h('ul', { role: 'tabpanel', 'aria-label': groups.find(([key]) => key === tab.on)![1], class: tab.on },
      ...(tab.on === 'limits' ? limits.map((text) => h('li', { class: 'limit' }, h('b', {}, h('span', {}, h('span', { class: 'n', 'aria-hidden': 'true' }, 'i'), text))))
        : lines(groups.find(([key]) => key === tab.on)![2] as Check[]))),
  );
}

/** Every plan, best first, each with its score and why it ranks there; the picked one open with its crates, its print buttons and its checks. */
function drawPlans(job: Job, plans: Strategy[]) {
  const result = job.result;
  const flags = (s: Strategy) => s.checks.filter((c) => c.n >= 8 && c.result === 'flag').map((c) => c.name); // its own, not the order's
  const shown = plans.some((s) => s.boxes.length) ? plans : [], best = shown.find((s) => s.score != null); // a carton has no score
  $('plans').hidden = !shown.length && !result?.dropped.length;
  if (listed !== result) {
    listed = result;
    $('plans').before($('boxes'), $('toprint'), $('checks')); // out of the open plan before the list is drawn again
    put('plans',
      shown.length ? h('div', { class: 'head' }, h('h3', {}, shown.length > 1 ? `${shown.length} plans, best first` : 'One plan'), best && h('small', {}, `score out of ${most(best)}`))
        : h('h3', {}, `Crate plans not offered (${result?.dropped.length})`),
      h('ol', { class: 'list' }, ...shown.map((s, i) => {
        const trouble = flagged(s.checks).length;
        return h('li', { class: 'plan' }, h('button', { type: 'button', class: 'pick', 'aria-pressed': 'false', click: () => {
          open = { job, strategy: i, box: 0 };
          drawResult();
        } }, h('b', { class: 'rank' }, String(s.rank)), h('span', { class: 'name' }, s.name),
          s.score != null && h('span', { class: 'score' }, String(s.score)),
          s.score != null && h('span', { class: 'bar' }, h('span', { style: `width: ${Math.max(0, (100 * s.score) / most(s))}%` })),
          // open, how it packs; closed, its flags and why it ranks here
          h('small', { class: 'how' }, [s.how, s.boxes.length > 0 && `${s.volumeM3} m³`, trouble ? `${many(trouble, 'check')} flagged` : 'all checks clear'].filter(Boolean).join(' · ')),
          h('small', { class: 'why' }, ...flags(s).map((name) => h('span', { class: 'pill' }, name)), best && s.score != null ? why(s, best) : s.how)),
        h('div', { class: 'act' }, best && s.score != null && h('button', { type: 'button', class: 'more', 'aria-expanded': 'false', click: (event) => {
          const more = event.currentTarget as HTMLElement, card = more.parentElement!.nextElementSibling as HTMLElement;
          card.hidden = !card.hidden;
          more.setAttribute('aria-expanded', String(!card.hidden));
        } }, 'Scorecard')),
        best && s.score != null && h('div', { class: 'card', hidden: true }, scorecard(s, best)));
      })),
      result && shown.length > 1 ? h('p', { class: 'dim' }, `${result.tried} options tried, ${result.found} distinct plans, the best ${plans.length} kept. Each rule rates a plan 1 to 5; the highest total ranks first.`) : null,
      result?.dropped.length ? h('p', { class: 'dim' }, `${result.dropped.length} crate plans not offered: a carton may do, and these would leave parts loose.`) : null,
      ...(result?.dropped ?? []).map((d) => h('p', { class: 'dim' }, `${d.name}: ${d.reason}`)),
    );
  }
  // only the picked plan is open: it holds its crates, the print buttons and its checks; the list itself is not drawn again
  const rows = [...$('plans').querySelectorAll<HTMLElement>('.plan')];
  rows.forEach((each, i) => {
    each.classList.toggle('open', i === open!.strategy);
    each.querySelector('.pick')!.setAttribute('aria-pressed', String(i === open!.strategy));
  });
  const picked = rows[open!.strategy];
  if (picked) {
    picked.querySelector('.pick')!.after($('boxes'));
    picked.querySelector('.act')!.prepend($('toprint'));
    picked.append($('checks'));
  }
}
