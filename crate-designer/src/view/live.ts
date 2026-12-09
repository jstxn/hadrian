// The 3D view of a plan's crates, drawn from the planner's layouts (pipeline/planner/layout.py): each box itself, then every piece in it.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

import { PITCH } from '../crate/box';
import type { Box } from '../schema/plan.schema';
import { ring } from './box';
import { glow } from './glow';
import { guide, seam, turnTags } from './guides';
import { fade, mark } from './highlight';
import { free, type Hit } from './shapes';
import { backdrop, stage, world } from './stage';

const LIFT = 3 * PITCH; // how far "View layers" lifts each layer from the one below it

/**
 * The live view of a plan's crates. onHover hears what the pointer is on, and where, as it moves; null once it is on nothing.
 * onPick hears which crate was clicked (not dragged: a drag turns the view).
 */
export function createView(host: HTMLElement, onHover: (hit: Hit | null, event?: MouseEvent) => void, onPick: (crate: number) => void) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  host.append(renderer.domElement);

  const scene = world();
  const camera = new THREE.PerspectiveCamera(35, 1, 10, 60_000);
  const controls = new OrbitControls(camera, renderer.domElement); // drag to orbit, wheel to zoom, right-drag to pan
  const render = () => {
    if (guides.some(Boolean)) { // the layer labels kept on the viewer's left of each stack
      camera.updateMatrixWorld();
      for (const guided of guides) if (guided) turnTags(guided, camera);
    }
    renderer.render(scene, camera);
  };

  let content: THREE.Group | null = null;
  let walls: ReturnType<typeof backdrop>['walls'] | null = null;
  /** Show the walls of the grid beyond the box, never one between the camera and it. The box is centred on the origin. */
  function face() {
    if (!walls) return;
    walls.east.visible = camera.position.x < 0;
    walls.west.visible = !walls.east.visible;
    walls.north.visible = camera.position.z > 0;
    walls.south.visible = !walls.north.visible;
  }
  controls.addEventListener('change', () => { // nothing moves by itself, so draw only when the view changes
    face();
    render();
  });
  let shown: Box[] = [], rings: THREE.LineLoop[] = [], levels: THREE.Group[][] = [], seams: THREE.Group[][] = [];
  let apart = 0, frame = 0, risen = 0, backed = 0, tilted = 0; // how far apart the layers are, 0 to 1; how the view has moved for them
  let guides: (ReturnType<typeof guide> | null)[] = [];
  let outer: THREE.Object3D[] = [], bare = false; // each box's walls, cleats, skids and lid outline, and whether "Hide box" hides them
  /** "Hide box": the boxes' walls hidden, or shown again, so their contents show plainly. */
  function hideBox(on: boolean) {
    bare = on;
    for (const each of outer) each.visible = !on;
    render();
  }
  let pieces: THREE.Mesh[] = [], shells: THREE.Mesh[][] = [], shell: THREE.Mesh[] = [];
  let lit: THREE.Mesh[] = []; // the piece under the pointer, or every mesh of its box when it is on a box

  new ResizeObserver(() => {
    const width = host.clientWidth, height = host.clientHeight;
    if (!width || !height) return;
    renderer.setSize(width, height);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    render();
  }).observe(host);

  let focused: { crate: number; layer: number } | null = null; // the layer whose label was clicked last: the crate's others are faded
  const faded = (hit: Hit) => focused != null && hit.crate === focused.crate && hit.layer != null && hit.layer - 1 !== focused.layer;
  let pressing = false, glows: THREE.Mesh[] = [], mass: Record<string, number> = {}; // "View pressure points", its glow, and what each part weighs
  /** Fade what the focused layer and "View pressure points" call for. A focused crate's other layers go to a tenth, their labels to a third so they
   *  can still be read and clicked, with their guides and every separator but the one under the focused layer. Pressure fades every piece but leaves
   *  the glow, the parts a little stronger so their layers still show. */
  function refade() {
    light(null);
    const dim = (crate: number, layer: number) => focused != null && focused.crate === crate && focused.layer !== layer;
    levels.forEach((layered, i) => layered.forEach((layer, k) => layer.traverse((object) => {
      const kind = ((object.userData as Hit).piece ?? (object.parent?.userData as Hit | undefined)?.piece)?.kind; // a piece, or its edges
      if (dim(i, k)) fade(object, object.userData.tag != null ? 0.35 : 0.1);
      else fade(object, pressing && kind ? (kind === 'part' ? 0.35 : 0.12) : 1);
    })));
    seams.forEach((lines, i) => lines.forEach((line, k) => line.traverse((object) => fade(object, dim(i, k + 1) ? 0.1 : pressing ? 0.4 : 1)))); // seam k is under layer k + 1
    guides.forEach((each, i) => each?.drops.forEach((drop) => fade(drop, dim(i, drop.userData.k) ? 0.1 : 1)));
    render();
  }
  /** A layer's label toggles it: the crate's other layers fade, so it is plain to see. */
  function focus(next: typeof focused) {
    focused = next;
    refade();
  }
  /** "View pressure points": every piece faded, and a glow where packing presses on packing, brighter and whiter the harder. */
  function pressure(on: boolean) {
    pressing = on;
    if (on && !glows.length) glows = levels.flatMap((layered, i) => glow(shown[i], layered, mass));
    for (const each of glows) each.visible = on;
    refade();
  }

  const ray = new THREE.Raycaster(), pointer = new THREE.Vector2();
  function aim(event: MouseEvent) {
    const area = renderer.domElement.getBoundingClientRect();
    pointer.set(((event.clientX - area.left) / area.width) * 2 - 1, 1 - ((event.clientY - area.top) / area.height) * 2);
    ray.setFromCamera(pointer, camera);
  }
  /** Light what the pointer is on and tell onHover; -> the layer label it is on, if it is on one. */
  function pick(event: MouseEvent) {
    aim(event);
    const labels = guides.flatMap((each) => each?.tags.map((tag) => tag.label).filter((label) => label.visible) ?? []);
    const tag = (ray.intersectObjects(labels, false)[0]?.object as THREE.Sprite | undefined) ?? null;
    renderer.domElement.style.cursor = tag ? 'grab' : '';
    if (tag) {
      light(null);
      onHover(null);
      return tag;
    }
    // the walls are see-through, so a piece behind one is what the pointer is on; so are decks, which are what it is on only where nothing else is.
    // A faded layer is not there to point at.
    const hits = ray.intersectObjects(pieces, false).filter((each) => !faded(each.object.userData as Hit));
    const box = ray.intersectObjects(shell, false).find((each) => each.object.visible); // a hidden wall is not there to point at
    const hit = ((hits.find((each) => (each.object.userData as Hit).piece?.kind !== 'deck') ?? hits[0] ?? box)?.object ?? null) as THREE.Mesh | null;
    light(hit);
    onHover(hit && (hit.userData as Hit), event);
  }
  function light(hit: THREE.Mesh | null) {
    const box = hit && shells[(hit.userData as Hit).crate ?? 0];
    const now = !hit ? [] : box?.includes(hit) ? box : [hit];
    if (now[0] === lit[0]) return;
    for (const mesh of lit) mark(mesh, false);
    for (const mesh of now) mark(mesh, true);
    lit = now;
    render();
  }
  /** The crate and layer a label is for. */
  const labelled = (tag: THREE.Sprite) => ({ crate: guides.findIndex((each) => each?.tags.some((one) => one.label === tag)), layer: tag.userData.tag as number });
  let down = { x: 0, y: 0 };
  const still = (event: MouseEvent) => Math.hypot(event.clientX - down.x, event.clientY - down.y) < 5; // since the button went down; or it was a drag, which turned the view
  /** A layer's label, dragged: the space under its layer grows or shrinks, and the layers on it go with it, so no layer passes through another. */
  let held: { crate: number; layer: number; plane: THREE.Plane; from: number; gap: number } | null = null;
  const reached = new THREE.Vector3();
  host.addEventListener('pointerdown', (event) => { // heard before the orbit controls: on a label, a drag moves the layer, not the view
    if (apart < 0.999 || event.button !== 0) return; // not while the layers are still moving apart
    const tag = pick(event), facing = camera.getWorldDirection(new THREE.Vector3()).setY(0);
    if (!tag || facing.lengthSq() < 1e-6) return; // looking straight down, up is toward the viewer: nothing to drag along
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(facing.normalize(), tag.getWorldPosition(new THREE.Vector3()));
    if (!ray.ray.intersectPlane(plane, reached)) return;
    const { crate, layer } = labelled(tag);
    held = { crate, layer, plane, from: reached.y, gap: gaps[crate][layer] };
    controls.enabled = false;
    renderer.domElement.setPointerCapture(event.pointerId);
    renderer.domElement.style.cursor = 'grabbing';
  }, { capture: true });
  function lift(event: PointerEvent) {
    if (!held || still(event) && gaps[held.crate][held.layer] === held.gap) return; // a click, so far
    aim(event);
    if (!ray.ray.intersectPlane(held.plane, reached)) return;
    gaps[held.crate][held.layer] = Math.min(4 * LIFT, Math.max(0, held.gap + reached.y - held.from)); // at most 4 gaps, so a flick can't throw it out of sight
    place();
    render();
  }
  const release = () => {
    held = null;
    controls.enabled = true;
  };
  renderer.domElement.addEventListener('pointermove', (event) => (held ? lift(event) : pick(event)));
  renderer.domElement.addEventListener('pointerup', release);
  renderer.domElement.addEventListener('pointercancel', release);
  renderer.domElement.addEventListener('pointerdown', (event) => { down = { x: event.clientX, y: event.clientY }; });
  renderer.domElement.addEventListener('click', (event) => {
    const tag = pick(event);
    if (tag && still(event)) {
      const { crate, layer } = labelled(tag);
      focus(focused?.crate === crate && focused.layer === layer ? null : { crate, layer });
      return;
    }
    const crate = (lit[0]?.userData as Hit | undefined)?.crate;
    if (crate != null && still(event)) onPick(crate);
  });
  renderer.domElement.addEventListener('pointerleave', () => {
    light(null);
    onHover(null);
  });

  /** The most layers in any crate shown: 1 when none is stacked. */
  const most = () => Math.max(1, ...levels.map((each) => each.length));
  let gaps: number[][] = []; // each crate's space under each layer once apart: LIFT, or what dragging its label made it; the floor layer starts on the floor
  const rest = () => levels.map((layered) => layered.map((_, k) => (k ? LIFT : 0)));
  const raised = (crate: number, layer: number) => gaps[crate].slice(0, layer + 1).reduce((sum, gap) => sum + gap, 0);
  /** Each crate's layers `apart` of the way to their gaps above the one below, each with its slides, fillers and the deck it stands on,
   *  each seam midway between its two layers, and each layer's guides as tall as it is lifted. */
  function place() {
    levels.forEach((layered, i) => layered.forEach((layer, k) => { layer.position.y = raised(i, k) * apart; }));
    seams.forEach((lines, i) => lines.forEach((line, k) => { line.position.y = line.userData.z + ((raised(i, k) + raised(i, k + 1)) / 2) * apart; }));
    guides.forEach((each, i) => {
      if (!each) return;
      for (const drop of each.drops) {
        const tall = Math.max(1, raised(i, drop.userData.k)), dashes = drop.material as THREE.LineDashedMaterial;
        drop.scale.y = Math.max(0.001, tall * apart);
        [dashes.dashSize, dashes.gapSize] = [18 / tall, 12 / tall]; // drawn 1 mm tall and stretched: the dashes stay 18 mm however high it goes
      }
      for (const mark of each.marks) mark.visible = apart > 0.01;
    });
  }
  /** The layers apart as place() puts them. The view rises and steps back as the stack grows, so all of it stays in sight. */
  function spread() {
    place();
    // the view rises to the stack's middle, steps back by half its growth and looks a little less steeply down, so the gaps read
    const growth = (most() - 1) * LIFT * apart, tilt = 0.25 * apart, view = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
    view.radius += growth / 2 - backed;
    view.phi = Math.min(1.4, view.phi + tilt - tilted);
    controls.target.y += growth / 2 - risen;
    camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(view));
    [risen, backed, tilted] = [growth / 2, growth / 2, tilt];
    controls.update();
    render();
  }
  /** "View layers": the layers move apart, or back together, over most of a second; at once for anyone who asks for less motion or when resetting. */
  function explode(on: boolean, instant = false) {
    cancelAnimationFrame(frame);
    if (!on && focused) focus(null); // the labels go with the gaps, so nothing would bring the faded layers back
    if (instant) {
      apart = on ? 1 : 0;
      if (!on) gaps = rest();
      if (content) spread();
      return;
    }
    const from = apart, to = on ? 1 : 0, start = performance.now(), ms = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 700;
    const step = (now: number) => {
      const u = ms ? Math.min(1, (now - start) / ms) : 1;
      apart = from + (to - from) * (u < 0.5 ? 2 * u * u : 1 - (2 - 2 * u) ** 2 / 2); // eased in and out
      if (u === 1 && !on) gaps = rest(); // back together, the layers' dragged gaps are forgotten
      spread();
      if (u < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
  }

  /** The ring round the picked crate; one crate needs no ring to say which it is. */
  const ringed = (picked: number) => rings.forEach((each, i) => { each.visible = i === picked && rings.length > 1; });
  /** Draw these crates in a row, the picked one ringed; or clear the view with none. The same list again only moves the ring.
   *  weights: each part's kg, by part number, for "View pressure points". -> the most layers in any of them. */
  function show(boxes: Box[], picked = 0, weights: Record<string, number> = {}) {
    mass = weights;
    if (boxes === shown && boxes.length) {
      ringed(picked);
      render();
      return most();
    }
    shown = boxes;
    const old = content; // freed once the new crates are drawn: three.js keeps a shader only while some material uses it
    if (old) scene.remove(old);
    content = walls = null;
    lit = [];
    pieces = shell = rings = [];
    shells = levels = seams = outer = [];
    guides = [];
    focused = null;
    glows = [];
    risen = backed = tilted = 0;
    onHover(null);
    if (boxes.length) {
      const staged = stage(boxes, host.clientWidth && host.clientHeight ? host.clientWidth / host.clientHeight : 1.8);
      ({ content, pieces, shells, levels, outer } = staged);
      gaps = rest();
      for (const each of outer) each.visible = !bare;
      seams = boxes.map((box, i) => { // deck seams live in the live view only: still pictures stay plain and leak nothing
        const lines = box.pieces.filter((p) => p.kind === 'deck').map((p) => seam(box, p.at[2]));
        if (lines.length) staged.crates[i].add(...lines);
        return lines;
      });
      guides = levels.map((layered, i) => (layered.length > 1 ? guide(boxes[i], layered) : null));
      guides.forEach((each, i) => each?.drops.length && staged.crates[i].add(...each.drops));
      shell = shells.flat();
      rings = boxes.map((box, i) => {
        const each = ring(box);
        staged.crates[i].add(each);
        return each;
      });
      ringed(picked);
      const behind = backdrop(staged.cells);
      walls = behind.walls;
      scene.add(staged.content.add(behind.grid)); // the grid goes with the live view only: the still pictures stay plain
      controls.target.copy(staged.target);
      camera.position.copy(staged.eye);
      controls.update();
      face();
      if (apart) spread();
      if (pressing) pressure(true);
    }
    render();
    if (old) free(old);
    return most();
  }

  return { show, explode, hideBox, pressure };
}
