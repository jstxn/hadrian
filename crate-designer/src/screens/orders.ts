// Orders: every order the service holds, each a link to its crates.
import { $, h, loader, painted, put } from '../dom';
import { boxName, kg, NO_CRATE, when } from '../format';
import { api, type Job } from '../service';
import { pictures } from '../view/pictures';

const thumbs = new Map<string, string>(); // a picture of each finished order's first crate, for the Orders page, taken once per order

/** The Orders page: every job the service holds, newest first, each with a picture of its first crate, chips for its crates, and an edge and badge for how it went. */
export async function drawRuns() {
  if (!$('runs').children.length) put('runs', h('li', { class: 'loading' }, loader('Loading the orders')));
  const { data: jobs } = await api<Job[]>('jobs');
  const todo = jobs.filter((job) => job.crates?.length && !thumbs.has(job.id));
  if (todo.length) {
    await painted(); // drawing the pictures holds the page up: the loader shows first
    pictures(todo.map((job) => job.crates![0]), 288, 184).forEach((url, i) => thumbs.set(todo[i].id, url));
  }
  put('runs', ...(jobs.length ? jobs.map((job) => {
    const flagged = job.outcome === 'crates' ? job.flagged ?? [] : [], none = NO_CRATE[job.outcome ?? ''] ?? 'No crate plan'; // a carton's flag is why it is one
    const label = job.status === 'running' ? 'Planning…' : job.status === 'failed' ? 'Not planned' : flagged.length ? `${flagged.length} flagged` : job.outcome === 'crates' ? 'All clear' : none;
    // the edge and badge colour: running, failed, flag, or the outcome (crates, carton, custom_crate, ask_customer, over_limit)
    const state = job.status !== 'done' ? job.status : flagged.length ? 'flag' : job.outcome ?? 'failed';
    return h('li', {}, h('a', { href: `#/orders/${job.id}`, 'data-state': state },
      h('span', { class: 'thumb' }, thumbs.has(job.id) ? h('img', { src: thumbs.get(job.id)!, alt: '' }) : job.status === 'done' ? none : label),
      h('span', { class: 'text' }, h('strong', {}, job.name ?? job.title ?? job.id),
        job.name && h('span', { class: 'parts' }, job.title?.replaceAll(', ', ' · ')),
        h('span', { class: 'what' }, ...(job.crates ?? []).map((b) => h('b', {}, boxName(b))),
          h('span', {}, job.status === 'running' ? `Working out the crates: ${job.tried} of ${job.total} ways tried`
            : flagged.length ? flagged.map((c) => `${c.name}: ${c.reason}`).join(' · ')
            : job.outcome === 'crates' && job.how ? `${job.how} · ${kg(job.netKg!)}` : job.summary ?? job.error ?? job.status))),
      h('span', { class: 'end' }, h('span', { class: 'pill' }, label), h('small', {}, when(job.submittedAt)))));
  }) : [h('li', { class: 'empty' }, 'No orders yet. ', h('a', { href: '#/new' }, 'Start one'), '.')]));
}
