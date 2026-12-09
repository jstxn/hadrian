// The plan as the service sends it (docs/schema/plan.schema.json), to read, edit, copy or download for another system.
import { $ } from '../dom';
import type { Plan } from '../schema/plan.schema';

const dialog = $<HTMLDialogElement>('json'), text = $<HTMLTextAreaElement>('json-text'), said = $('json-said');
let name = 'plan.json';

/** Whether the text still reads as JSON, said under it as the customer edits. */
function check() {
  try {
    JSON.parse(text.value);
    said.textContent = 'Valid JSON';
    said.className = '';
  } catch (error) {
    said.textContent = `Not valid JSON: ${(error as Error).message}`;
    said.className = 'bad';
  }
}

/** Open the viewer on one order's plan. */
export function showJson(id: string, plan: Plan) {
  name = `${id}-plan.json`;
  $('json-title').textContent = `Plan JSON · ${id}`;
  text.value = JSON.stringify(plan, null, 2);
  check();
  dialog.showModal();
  text.scrollTop = 0;
}

text.addEventListener('input', check);
$('json-copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(text.value);
  } catch {
    text.select(); // no clipboard access (a page not served from localhost or https): the old way
    document.execCommand('copy');
  }
  said.textContent = 'Copied';
  said.className = '';
});
$('json-download').addEventListener('click', () => {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([text.value], { type: 'application/json' }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
});
$('json-close').addEventListener('click', () => dialog.close());
