// Step 1's examples, all of them the service's own answers: the first sample order's best plan drawn large beside what to do,
// and, opened in place under the buttons, every sample order as a card that loads it. The service plans each sample as it starts (pipeline/app.py).
import { $, h, loader, navigate, painted, put } from '../dom';
import { boxName, crates, dims, kg, NO_CRATE } from '../format';
import type { Order } from '../schema/order.schema';
import type { Box } from '../schema/plan.schema';
import { api, failed, oneByOne, partOf, type Job } from '../service';
import { scene } from '../view/pictures';
import { fill } from './form';

type Sample = { name: string; order: Order };
const HERO = [640, 400] as const, CARD = [144, 72] as const; // the pictures' sizes in CSS pixels, as the page shows them at 1440 wide

let samples: Sample[] = [];
let hero: string | null = null; // the job the large picture was drawn from: drawn once
const shots = new Map<string, string>(); // a picture of each sample's crates, by job: drawn once
let again = 0; // the next look at samples still being planned

/** What a crate holds, by part, and what that weighs: 2 × Hydraulic cylinder · 44 kg. */
function holds(box: Box, order: Order | undefined) {
  const counts = new Map<string, number>();
  for (const each of box.contents) counts.set(each.partNumber, (counts.get(each.partNumber) ?? 0) + each.count);
  return `${[...counts].map(([number, n]) => `${n} × ${partOf(order, number)?.description || number}`).join(', ')} · ${kg(box.netKg)}`;
}

/** The first sample's best plan, large: its crates as the 3D view draws them, a label over each, and the plan in four figures. */
async function drawHero(sample: Sample, brief: Job | undefined) {
  if (!brief || brief.status !== 'done' || hero === brief.id) return;
  const { data: job } = await api<Job>(`jobs/${brief.id}`);
  const plans = job.result?.strategies ?? [], plan = plans[0];
  if (!plan?.boxes.length) return;
  hero = job.id;
  const each = oneByOne(plan.boxes), { url, tops } = scene(each, ...HERO, 0.9);
  const figures: [string, string][] = [[crates(each.length), plan.boxes.map(boxName).join(' + ')], [`${plan.volumeM3} m³`, 'shipped, outside'], [kg(plan.netKg), 'of parts']];
  if (plan.score != null) figures.push([String(plan.score), `best of ${plans.length} plans`]);
  put('hero',
    h('p', { class: 'kicker' }, 'What you get · a sample order'),
    h('h3', {}, sample.name),
    h('div', { class: 'shot' }, h('img', { src: url, alt: `${sample.name}. ${job.result!.summary}` }),
      // the row runs east, away from the camera, each crate's top higher than the last: the first label goes highest, so no line crosses a label
      ...each.map((box, i) => h('span', { class: 'tag', style: `left: ${100 * tops[i][0]}%; top: ${100 * tops[i][1]}%; --up: ${40 + 48 * (each.length - 1 - i)}px` }, h('b', {}, `${box.boxType} · ${dims(box.outside)} mm`), holds(box, job.order)))),
    h('dl', {}, ...figures.map(([value, what]) => h('div', {}, h('dt', {}, what), h('dd', {}, value)))));
}

/** One sample as a card: its crates as the planner packed them, its name, and what it came to. Picking it fills step 2 with its parts. */
function card(sample: Sample, job: Job | undefined) {
  const each = job?.status === 'done' ? oneByOne(job.crates ?? []) : [];
  if (each.length && !shots.has(job!.id)) shots.set(job!.id, scene(each, ...CARD, 0.85).url);
  const outcome = !job ? '' : job.status === 'running' ? 'Planning…' : NO_CRATE[job.outcome ?? ''] ?? 'No crate plan';
  return h('li', {}, h('button', { type: 'button', class: 'sample', click: () => { fill(sample.order); navigate('#/new/check'); } },
    h('span', { class: 'thumb' }, each.length ? h('img', { src: shots.get(job!.id)!, alt: '' }) : outcome),
    h('strong', {}, sample.name),
    h('small', {}, each.length ? `${job!.crates!.map(boxName).join(' + ')} · ${kg(job!.netKg!)}` : job && `${outcome} · ${job.title}`)));
}

/** Step 1's samples, drawn each time it shows: the large one, and the cards when they are open. Just after the service starts some are still being planned: they are looked at again until done. */
export async function drawSamples() {
  if (!$('hero').children.length) put('hero', loader('Drawing a sample order'));
  if (!$('samples').hidden && !$('samples').children.length) put('samples', h('li', { class: 'loading' }, loader('Drawing the sample orders')));
  await painted(); // drawing the pictures holds the page up: the loaders show first
  if (!samples.length) samples = (await api<Sample[]>('presets')).data;
  const { data: jobs } = await api<Job[]>('jobs');
  const jobOf = (sample: Sample) => jobs.find((job) => job.name === sample.name);
  const shown = $('samples').hidden ? [] : samples;
  put('samples', ...shown.map((sample) => card(sample, jobOf(sample))));
  if (samples.length) await drawHero(samples[0], jobOf(samples[0]));
  clearTimeout(again);
  if ([samples[0], ...shown].some((sample) => jobOf(sample)?.status === 'running') && document.body.dataset.screen === 'bring') again = window.setTimeout(() => void drawSamples().catch(failed), 1000);
}

$('tosamples').addEventListener('click', () => { // the samples open in step 1's own space, under the buttons: nothing moves away
  const open = $('samples').hidden;
  $('samples').hidden = !open;
  $('tosamples').setAttribute('aria-expanded', String(open));
  $('tosamples').textContent = open ? 'hide the sample orders' : 'open a sample order';
  if (open) void drawSamples().catch(failed);
});
