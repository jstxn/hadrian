// The planner's pages, one at a time, each at its own address (see route()): New is bring your parts (files, or typed) and check the details;
// Orders lists what was sent, and one order opens on its crates: a list beside the open crate, live in 3D, and that crate's figures.
// Its picked plan prints two ways: a plan for the customer, and a packet for the packing floor. What a packer needs (piece codes, checks, other plans) is folded away.
// Every rule lives in the service (pipeline/app.py and pipeline/planner/); this only sends an order and shows what comes back.
import './screens/sides';
import { navigate } from './dom';
import { drawRows } from './screens/form';
import { drawResult, open, stopWatching, waiting, watch } from './screens/order';
import { drawRuns } from './screens/orders';
import { drawSamples } from './screens/samples';
import { failed, showErrors } from './service';

type Screen = 'bring' | 'check' | 'orders' | 'crates' | 'customer' | 'factory';

/** Show one screen. Steps 1 and 2 are the New page; an order's crates and what it prints belong to Orders. */
function go(to: Screen) {
  for (const each of document.querySelectorAll<HTMLElement>('[data-on]')) each.hidden = !each.dataset.on!.split(' ').includes(to);
  document.body.dataset.screen = to; // for what a screen lays out its own way, as step 1 does
  waiting(null); // drawResult covers the crates again while they are still being planned
  const page = to === 'bring' || to === 'check' ? 'new' : 'orders';
  for (const link of document.querySelectorAll<HTMLAnchorElement>('#rail a')) {
    if (link.dataset.page === page) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  scrollTo(0, 0);
  document.querySelector('main')!.focus({ preventScroll: true }); // the button that brought us here may be gone: keyboard and screen reader go on from the top of the new screen
  if (open && (to === 'crates' || to === 'customer' || to === 'factory')) drawResult(); // only draw order screens when showing one
}

async function missingOrder() {
  history.replaceState(null, '', '#/orders'); // the address of an order that is gone is not one to come back to
  await route();
  showErrors([{ loc: ['', 'Order'], msg: 'the planner no longer has this one. It keeps the latest 50 orders, and only until it restarts.' }]);
}

let routed = 0;
/** Where each screen lives: #/new, #/new/check, #/orders, #/orders/<id>, #/orders/<id>/customer and #/orders/<id>/factory. Anything else is New. */
async function route() {
  const turn = ++routed;
  const [, page, id, part] = location.hash.split('/');
  showErrors([]); // what went wrong belongs to the page it went wrong on
  if (page !== 'orders') {
    stopWatching();
    if (id === 'check') return go('check');
    go('bring');
    return drawSamples();
  }
  if (!id) {
    stopWatching();
    go('orders');
    return drawRuns();
  }
  if (open?.job.id !== id && !(await watch(id, () => void missingOrder().catch(failed)))) {
    if (turn !== routed) return;
    return missingOrder();
  }
  if (turn !== routed) return;
  go(part === 'customer' || part === 'factory' ? part : 'crates');
}
const where = (to: Screen) => ({ bring: '#/new', check: '#/new/check', orders: '#/orders', crates: `#/orders/${open?.job.id}`,
  customer: `#/orders/${open?.job.id}/customer`, factory: `#/orders/${open?.job.id}/factory` })[to];

for (const button of document.querySelectorAll<HTMLElement>('[data-go]')) button.addEventListener('click', () => navigate(where(button.dataset.go as Screen)));
for (const button of document.querySelectorAll('[data-print]')) button.addEventListener('click', () => print());
window.addEventListener('hashchange', () => void route().catch(failed));
drawRows();
void route().catch(failed);
