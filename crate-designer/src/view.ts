// The 3D view of one box, drawn from the planner's layout (pipeline/planner.py): the box itself, then every piece in it.
// A layout is in mm from the box's inside north-west corner at floor level: x east, y south, z up.
// The scene has Y up, so a layout point (x, y, z) is drawn at (x, z, y), and the box is centred under the camera's target.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

type Vec = [number, number, number];

// The shapes below follow the plan the service sends: pipeline/schema.py declares it, and docs/schema/plan.schema.json is that.
// A field a piece doesn't have comes as null.
export interface Piece {
  kind: 'slide' | 'part' | 'wedges' | 'packing' | 'bar' | 'cradle' | 'holddown';
  piece: string;
  label: string;
  at: Vec; // low corner
  size: Vec; // along x, y, z
  groove: string | null;
  thicknessIn: number | null; // packing
  turn: 0 | 90 | null;
  bay: [number, number] | null;
  gaps: [number, number] | null;
  body: number | null; // a round part: its body diameter, inside the envelope that at and size give
  cuts: { edge: 'top' | 'bottom'; wide: number; deep: number; at: number[] } | null; // V cuts, each centred at this y
}

export interface Pick { piece: string; thicknessIn: number | null; count: number }

export interface Box {
  box: number;
  count: number; // how many boxes are packed exactly like this one
  boxType: 'B16' | 'B24' | 'B40' | 'B64';
  cells: [number, number];
  inside: Vec;
  outside: Vec;
  limitKg: number;
  netKg: number;
  contents: { partNumber: string; count: number; turn: 0 | 90; side: 'W' | 'E' | null }[];
  pieces: Piece[];
  pickList: Pick[];
  loose: string[];
  unheld: string[];
  warnings: string[];
}

const PAPER = 0x0f3b73, FLOOR = 0x0b2c57, LINE = 0xf1f6fc, FADE = 0x9fc6ea, AMBER = 0xf2b866;
const IN = 25.4, PITCH = 4 * IN, BOARD = 0.75 * IN, SLOT = BOARD + 1, CLEAT = 0.5 * IN, PLY = 0.5 * IN, SKID = 89;
// parts are see-through so that the fillers and slides between them show
const LOOK: Record<Piece['kind'], [color: number, opacity: number, edge: number]> = {
  part: [FADE, 0.5, LINE],
  slide: [AMBER, 0.85, LINE],
  cradle: [AMBER, 0.85, LINE],
  holddown: [AMBER, 0.4, LINE],
  wedges: [AMBER, 0.65, AMBER],
  packing: [AMBER, 0.3, AMBER],
  bar: [LINE, 1, LINE],
};

const mm = (v: number) => String(Math.round(v * 10) / 10);

function describe(p: Piece) {
  if (p.kind !== 'part' || !p.gaps) return p.label;
  const fit = p.body
    ? `${p.body} mm body on V cradles, ${mm(p.gaps[0])} mm to close at its end`
    : `gaps of ${mm(p.gaps[0])} mm along the box and ${mm(p.gaps[1])} mm across it`;
  return `${p.label} · ${p.size.map(mm).join(' × ')} mm${p.turn ? ' · turned a quarter turn' : ''} · ${fit}`;
}

/** A mesh with its edges drawn, placed by its low corner in layout axes. */
function solid(geometry: THREE.BufferGeometry, [x, y, z]: Vec, color: number, opacity: number, edge: number, label: string) {
  // a see-through piece must not hide what is behind it from the depth test
  const mesh = new THREE.Mesh(geometry, new THREE.MeshLambertMaterial({ color, opacity, transparent: opacity < 1, depthWrite: opacity > 0.6 }));
  mesh.position.set(x, z, y);
  mesh.userData.label = label;
  mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 30), new THREE.LineBasicMaterial({ color: edge })));
  return mesh;
}

const block = ([sx, sy, sz]: Vec) => new THREE.BoxGeometry(sx, sz, sy).translate(sx / 2, sz / 2, sy / 2);

/** A cradle or hold-down: a board across the box with a V cut for each lane, in its top or its bottom edge. */
function notched([thick, long, high]: Vec, y0: number, cuts: NonNullable<Piece['cuts']>) {
  const outline = new THREE.Shape().moveTo(0, 0);
  const vee = (y: number, edge: number, way: number) =>
    outline.lineTo(y - y0 - (way * cuts.wide) / 2, edge).lineTo(y - y0, edge + way * cuts.deep).lineTo(y - y0 + (way * cuts.wide) / 2, edge);
  if (cuts.edge === 'bottom') cuts.at.forEach((y) => vee(y, 0, 1));
  outline.lineTo(long, 0).lineTo(long, high);
  if (cuts.edge === 'top') [...cuts.at].reverse().forEach((y) => vee(y, high, -1));
  outline.lineTo(0, high);
  // drawn along X and extruded along Z; turn it so that it runs south and is as thick as the board along x
  return new THREE.ExtrudeGeometry(outline, { depth: thick, bevelEnabled: false }).rotateY(-Math.PI / 2).translate(thick, 0, 0);
}

function drawPiece(p: Piece) {
  const look = LOOK[p.kind];
  const [sx, sy, sz] = p.size;
  if (p.cuts) return solid(notched(p.size, p.at[1], p.cuts), p.at, ...look, describe(p));
  if (!p.body) return solid(block(p.size), p.at, ...look, describe(p));
  // a round part: its body as a cylinder along the box, and the envelope its collars reach as an outline
  const body = new THREE.CylinderGeometry(p.body / 2, p.body / 2, sx, 40).rotateZ(Math.PI / 2).translate(sx / 2, sz / 2, sy / 2);
  const mesh = solid(body, p.at, FADE, 1, LINE, describe(p));
  mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(block(p.size)), new THREE.LineBasicMaterial({ color: FADE, transparent: true, opacity: 0.5 })));
  return mesh;
}

/** The stock box: skids, floor with its grid, plywood walls, and the cleats that leave a slot at every grid line. */
function drawBox(box: Box) {
  const [L, W, H] = box.inside, [nx, ny] = box.cells;
  const wall = CLEAT + PLY;
  const label = `${box.boxType} box · ${mm(L)} × ${mm(W)} × ${mm(H)} mm inside · ${nx} × ${ny} cells of 4 in`;
  const ply = (at: Vec, size: Vec, opacity = 0.12) => solid(block(size), at, FLOOR, opacity, FADE, label);
  // the wood between the slots along one wall: from lo to hi, less a slot at each of the n - 1 grid lines
  const strips = (n: number, lo: number, hi: number) =>
    Array.from({ length: n }, (_, i) => [i ? i * PITCH + SLOT / 2 : lo, i < n - 1 ? (i + 1) * PITCH - SLOT / 2 : hi]);

  const skids = Math.max(2, 1 + Math.ceil((W + 2 * wall - SKID) / 600));
  const parts = [
    ply([-wall, -wall, -BOARD], [L + 2 * wall, W + 2 * wall, BOARD], 1),
    ...Array.from({ length: skids }, (_, i) =>
      ply([-wall, -wall + (i * (W + 2 * wall - SKID)) / (skids - 1), -BOARD - SKID], [L + 2 * wall, SKID, SKID], 0.5)),
    ...[-wall, W + CLEAT].map((y) => ply([-wall, y, 0], [L + 2 * wall, PLY, H])),
    ...[-wall, L + CLEAT].map((x) => ply([x, -CLEAT, 0], [PLY, W + 2 * CLEAT, H])),
    ...[-CLEAT, W].flatMap((y) => strips(nx, -CLEAT, L + CLEAT).map(([a, b]) => ply([a, y, 0], [b - a, CLEAT, H], 0.25))),
    ...[-CLEAT, L].flatMap((x) => strips(ny, 0, W).map(([a, b]) => ply([x, a, 0], [CLEAT, b - a, H], 0.25))),
  ];

  const grid: number[] = [];
  for (let k = 1; k < nx; k++) grid.push(k * PITCH, 0.5, 0, k * PITCH, 0.5, W);
  for (let k = 1; k < ny; k++) grid.push(0, 0.5, k * PITCH, L, 0.5, k * PITCH);
  const lines = new THREE.LineSegments(
    new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(grid, 3)),
    new THREE.LineBasicMaterial({ color: FADE, transparent: true, opacity: 0.45 }),
  );
  // the lid is left off so the inside shows: only its outline is drawn
  const lid = new THREE.LineSegments(
    new THREE.EdgesGeometry(block([L + 2 * wall, W + 2 * wall, BOARD]).translate(-wall, H, -wall)),
    new THREE.LineBasicMaterial({ color: FADE, transparent: true, opacity: 0.6 }),
  );
  return { parts, extras: [lines, lid] };
}

/** The paper every box is drawn on, and its light. */
function world() {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(PAPER);
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(-1, 2.5, 1.5);
  scene.add(new THREE.HemisphereLight(0xffffff, PAPER, 1.8), sun);
  return scene;
}

/** A box and its pieces centred on the origin, and where to stand to see all of it in a view of this width over height. */
function stage(box: Box, aspect: number) {
  const [L, W, H] = box.inside;
  const drawn = drawBox(box);
  const pieces = box.pieces.map(drawPiece);
  const content = new THREE.Group().add(...drawn.parts, ...drawn.extras, ...pieces);
  content.position.set(-L / 2, 0, -W / 2);
  // from the south-west and above: north is away, as on the plan drawings.
  // The height counts twice, or a box about as tall as it is wide would not fit the view.
  // A view narrower than about 9:5 sees less to the sides, so stand further back there.
  const reach = Math.hypot(L, W, 2 * H) * Math.max(1, 1.8 / (aspect || 1.8));
  return { content, pieces, shell: drawn.parts, target: new THREE.Vector3(0, H / 4, 0), eye: new THREE.Vector3(-0.5 * reach, 0.9 * reach, 1.1 * reach) };
}

/** A still picture of each box, as image addresses: the crate tiles and the packing plan show these. */
export function pictures(boxes: Box[], width = 660, height = 420) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(2);
  renderer.setSize(width, height, false);
  const camera = new THREE.PerspectiveCamera(35, width / height, 10, 60_000);
  const urls = boxes.map((box) => {
    const { content, target, eye } = stage(box, width / height);
    camera.position.copy(eye);
    camera.lookAt(target);
    renderer.render(world().add(content), camera);
    return renderer.domElement.toDataURL(); // right after drawing, while the frame is still there to read
  });
  renderer.dispose();
  renderer.forceContextLoss(); // a browser keeps only so many 3D canvases alive, and the live view must not be the one it drops
  return urls;
}

export function createView(host: HTMLElement, onHover: (text: string) => void) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  host.append(renderer.domElement);

  const scene = world();
  const camera = new THREE.PerspectiveCamera(35, 1, 10, 60_000);
  const controls = new OrbitControls(camera, renderer.domElement); // drag to orbit, wheel to zoom, right-drag to pan
  const render = () => renderer.render(scene, camera);
  controls.addEventListener('change', render); // nothing moves by itself, so draw only when the view changes

  let content: THREE.Group | null = null;
  let pieces: THREE.Mesh[] = [], shell: THREE.Mesh[] = [];
  let lit: THREE.Mesh | null = null;

  new ResizeObserver(() => {
    renderer.setSize(host.clientWidth, host.clientHeight);
    camera.aspect = host.clientWidth / host.clientHeight;
    camera.updateProjectionMatrix();
    render();
  }).observe(host);

  const ray = new THREE.Raycaster(), pointer = new THREE.Vector2();
  function pick(event: MouseEvent) {
    const area = renderer.domElement.getBoundingClientRect();
    pointer.set(((event.clientX - area.left) / area.width) * 2 - 1, 1 - ((event.clientY - area.top) / area.height) * 2);
    ray.setFromCamera(pointer, camera);
    // the walls are see-through, so a piece behind one is what the pointer is on
    const hit = ((ray.intersectObjects(pieces, false)[0] ?? ray.intersectObjects(shell, false)[0])?.object ?? null) as THREE.Mesh | null;
    if (hit === lit) return;
    for (const [mesh, glow] of [[lit, 0x000000], [hit, 0x4a4a4a]] as const) (mesh?.material as THREE.MeshLambertMaterial | undefined)?.emissive.set(glow);
    lit = hit;
    onHover(hit ? hit.userData.label : '');
    render();
  }
  renderer.domElement.addEventListener('pointermove', pick);
  renderer.domElement.addEventListener('click', pick);

  /** Draw this box, or clear the view. */
  function show(box: Box | null) {
    content?.traverse((object) => {
      const drawn = object as THREE.Mesh;
      drawn.geometry?.dispose();
      (drawn.material as THREE.Material | undefined)?.dispose();
    });
    if (content) scene.remove(content);
    content = lit = null;
    pieces = shell = [];
    onHover('');
    if (box) {
      const staged = stage(box, host.clientWidth / host.clientHeight);
      ({ content, pieces, shell } = staged);
      scene.add(staged.content);
      controls.target.copy(staged.target);
      camera.position.copy(staged.eye);
      controls.update();
    }
    render();
  }

  return { show };
}
