// The sidebars beside the 3D view: how wide the one with the crates is, and folding each away.
import { $ } from '../dom';

function saved(key: string) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}
function save(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // storage may be disabled in restricted browser contexts
  }
}

// the sidebar beside the crates: drag its edge, or use the arrow keys on it, from 320 to 640 px; kept for next time
const grip = $('grip'), side = () => $('result').querySelector('.side')!.getBoundingClientRect().width;
function widen(px: number) {
  const width = Math.round(Math.min(640, Math.max(320, px)));
  $('result').style.setProperty('--side', `${width}px`);
  grip.setAttribute('aria-valuenow', String(width));
  save('side', String(width));
}
if (Number(saved('side'))) widen(Number(saved('side')));
grip.addEventListener('pointerdown', (event) => {
  const from = event.clientX, width = side();
  const move = (each: PointerEvent) => widen(width + each.clientX - from);
  grip.setPointerCapture(event.pointerId);
  grip.classList.add('dragging');
  grip.addEventListener('pointermove', move);
  grip.addEventListener('lostpointercapture', () => {
    grip.removeEventListener('pointermove', move);
    grip.classList.remove('dragging');
  }, { once: true });
});
grip.addEventListener('keydown', (event) => {
  const step = { ArrowLeft: -16, ArrowRight: 16 }[event.key];
  if (step) {
    event.preventDefault();
    widen(side() + step);
  }
});

// each sidebar beside the 3D view folds away from a tab on its edge; kept for next time
for (const [fold, name] of [['fold-side', 'crates'], ['fold-details', 'specs']] as const) {
  const badge = $(fold), set = (folded: boolean) => {
    $('result').classList.toggle(fold, folded);
    badge.setAttribute('aria-expanded', String(!folded));
    badge.title = `${folded ? 'Show' : 'Hide'} ${name}`;
    badge.setAttribute('aria-label', badge.title);
    save(fold, folded ? '1' : '');
  };
  set(saved(fold) === '1');
  badge.addEventListener('click', () => set(!$('result').classList.contains(fold)));
}
