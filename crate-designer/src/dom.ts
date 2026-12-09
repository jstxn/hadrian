// Building the page: elements made from data and put in place by id, and going to an address.
export type Child = Node | string | null | false | undefined;
export const real = (children: Child[]) => children.filter((child): child is Node | string => child != null && child !== false);
/** An element with attributes, listeners and children. Text goes in as text, never as markup. */
export function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Record<string, string | boolean | ((event: Event) => void)> = {}, ...children: Child[]) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (typeof value === 'function') element.addEventListener(name, value);
    else if (value !== false) element.setAttribute(name, value === true ? '' : value);
  }
  element.append(...real(children));
  return element;
}
/** An SVG element, made as h() makes an HTML one. */
export function svg(tag: string, attrs: Record<string, string | number> = {}, ...children: Child[]) {
  const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, String(value));
  element.append(...real(children));
  return element;
}
export const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
export const put = (id: string, ...children: Child[]) => $(id).replaceChildren(...real(children));
export const tr = (cell: 'th' | 'td', ...cells: Child[]) => h('tr', {}, ...cells.map((each) => h(cell, {}, each)));
/** Labelled facts, one to a line; a fact with no value is left out. */
export const facts = (rows: [label: string, value: string | false | null | undefined][]) =>
  h('dl', { class: 'facts' }, ...rows.filter(([, value]) => value).flatMap(([label, value]) => [h('dt', {}, label), h('dd', {}, value as string)]));

/** Something still on its way: Hadrian's mark turning and three dots (style.css fades them in after a moment). The words are for screen readers. */
export const loader = (what?: string) => h('span', { class: 'loader', role: what ? 'status' : false },
  h('span', { class: 'mark' }, document.querySelector('#rail h1 svg')!.cloneNode(true)), h('span', { class: 'dots' }, h('i'), h('i'), h('i')),
  what && h('span', { class: 'hidden' }, what));
/** Once the page has shown what changed: wait for this before drawing that holds the page up, so a loader is on screen first. */
export const painted = () => new Promise((done) => requestAnimationFrame(() => setTimeout(done)));

/** Go to an address (see route() in main.ts); the one already open is routed again, as a new one would be. */
export const navigate = (to: string) => (location.hash === to ? void dispatchEvent(new HashChangeEvent('hashchange')) : (location.hash = to));
