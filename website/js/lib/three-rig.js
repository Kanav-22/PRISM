/* ============================================================================
   three-rig.js -- interactive 3D model of the ZHT1 rotor rig for the Twin page.
   Built from three.js primitives (no asset file) mirroring the 2D bench schematic:
   motor + velocity sensor, shaft, rotor disc, two pillow-block bearings (DE/NDE),
   eddy-probe rail, base rail on a blueprint floor, and a load weight on the shaft.

   Click targets carry userData.part = "bearing" | "shaft" | "load"; a raycaster
   fires opts.onPick(part, clientX, clientY) so the page can open a context menu.
   setState({condition,rpm,load,running,severity}) drives the visuals: rotor spin
   speed ~ rpm, the bearings glow in the fault-family colour, the load weight shows
   magnitude. Reduced-motion pauses the spin; no-WebGL reports supported=false.
   ESM module -> window.PrismRig. ASCII-only.
   ========================================================================== */
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const REDUCE = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function cssVar(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}
function col(name, fallback) { return new THREE.Color(cssVar(name, fallback)); }

// fault-family colour per condition (matches tokens.css + the 2D schematic)
const CONDITION_COLOR = {
  normal:     ["--trace", "#5ef2a6"],
  outer_race: ["--bpfo",  "#ff9f45"],
  inner_race: ["--bpfi",  "#ff5d6c"],
  ball_fault: ["--bsf",   "#c08cff"],
};
const LOAD_LEVEL = { none: 0, light: 1, heavy: 2 };

// machined-metal palette (reads well under the phosphor lighting)
const STEEL_LIGHT = 0xaeb8bf, STEEL = 0x7c878e, STEEL_DARK = 0x39434a;

function webglOK() {
  try {
    const c = document.createElement("canvas");
    return !!(window.WebGLRenderingContext &&
      (c.getContext("webgl") || c.getContext("experimental-webgl")));
  } catch (e) { return false; }
}

function create(canvas, opts) {
  opts = opts || {};
  if (!canvas || !webglOK()) return { supported: false };

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  } catch (e) { return { supported: false }; }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(new THREE.Color(cssVar("--bg", "#04070a")), 22, 46);

  // environment map -> realistic reflections on every metal surface (the single
  // biggest realism win; without it MeshStandardMaterial metals render flat).
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 200);
  camera.position.set(7.5, 5.0, 11.5);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.minDistance = 7;
  controls.maxDistance = 34;
  controls.maxPolarAngle = Math.PI * 0.5;     // don't dip under the floor
  controls.target.set(0.4, 0.1, 0);

  // --- lights (env map carries the ambient/reflections; these add shape) -----
  scene.add(new THREE.HemisphereLight(0x9fb6c4, 0x0a1014, 0.22));
  const key = new THREE.DirectionalLight(0xffffff, 1.5);
  key.position.set(7, 13, 7);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.0004;
  key.shadow.radius = 3;
  const sc = key.shadow.camera;
  sc.near = 1; sc.far = 50; sc.left = -12; sc.right = 12; sc.top = 9; sc.bottom = -9;
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x8fd6ff, 0.25);
  fill.position.set(-9, 5, -5);
  scene.add(fill);
  const rim = new THREE.PointLight(col("--trace", "#5ef2a6"), 0.5, 50);
  rim.position.set(-7, 3, -6);
  scene.add(rim);

  // --- materials (realistic metals; envMapIntensity tunes reflection) --------
  const std = (c, m, r, env) => new THREE.MeshStandardMaterial({
    color: c, metalness: m == null ? 0.9 : m, roughness: r == null ? 0.4 : r,
    envMapIntensity: env == null ? 1.0 : env });
  const shaftMat = std(col("--shaft", "#ffb454"), 1.0, 0.16, 1.3);   // polished brass
  const motorMat = std(new THREE.Color(STEEL_LIGHT), 0.55, 0.5, 0.9); // cast-iron housing
  const steelMat = std(new THREE.Color(STEEL), 0.95, 0.28, 1.2);      // machined steel
  const darkMat = std(new THREE.Color(STEEL_DARK), 0.85, 0.42, 0.9);
  const baseMat = std(new THREE.Color(0x2b3338), 0.8, 0.55, 0.7);     // machine bed
  const probeMat = new THREE.MeshStandardMaterial({
    color: col("--ion", "#6fd9ff"), emissive: col("--ion", "#6fd9ff"),
    emissiveIntensity: 0.4, metalness: 0.5, roughness: 0.4 });

  // --- floor: blueprint grid + shadow-catcher ------------------------------
  const FLOOR_Y = -1.75;
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(60, 30),
    new THREE.MeshStandardMaterial({ color: new THREE.Color(0x0a1116), metalness: 0.4, roughness: 0.55 }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = FLOOR_Y;
  floor.receiveShadow = true;
  scene.add(floor);
  const grid = new THREE.GridHelper(48, 48, col("--trace", "#5ef2a6"), col("--line", "#1d2a2f"));
  grid.position.y = FLOOR_Y + 0.01;
  grid.material.opacity = 0.08; grid.material.transparent = true;
  scene.add(grid);

  const rig = new THREE.Group();
  scene.add(rig);
  const clickable = [];
  const shadowCasters = [];
  function mesh(geo, mat, cast) {
    const m = new THREE.Mesh(geo, mat);
    if (cast !== false) { m.castShadow = true; m.receiveShadow = true; shadowCasters.push(m); }
    return m;
  }
  function tag(obj, part) { obj.traverse(o => { o.userData.part = part; }); clickable.push(obj); }

  // machine bedplate (heavy steel slab with T-slots + corner mounting bolts)
  const bed = mesh(new THREE.BoxGeometry(15.5, 0.7, 3.5), baseMat);
  bed.position.set(0.2, -1.45, 0);
  rig.add(bed);
  for (const dz of [-1.05, 0, 1.05]) {        // T-slot grooves down the bed top
    const slot = mesh(new THREE.BoxGeometry(15.0, 0.14, 0.22), darkMat, false);
    slot.position.set(0.2, -1.11, dz); rig.add(slot);
  }
  [[-6.9, -1.45], [-6.9, 1.45], [7.1, -1.45], [7.1, 1.45]].forEach(([x, z]) => {
    const boltHead = mesh(new THREE.CylinderGeometry(0.17, 0.17, 0.16, 6), steelMat, false);
    boltHead.position.set(x, -1.06, z); rig.add(boltHead);
  });
  // motor saddle mount bridging the bed to the motor
  const saddle = mesh(new THREE.BoxGeometry(2.6, 0.45, 1.9), darkMat);
  saddle.position.set(-6.1, -1.28, 0); rig.add(saddle);

  // --- motor (left): body + fins + end caps + terminal box + velocity sensor
  const motor = new THREE.Group();
  const body = mesh(new THREE.CylinderGeometry(1.25, 1.25, 2.8, 36).rotateZ(Math.PI / 2), motorMat);
  motor.add(body);
  for (let i = -1; i <= 1; i++) {     // cooling fins
    const fin = mesh(new THREE.TorusGeometry(1.27, 0.06, 10, 32).rotateY(Math.PI / 2), steelMat);
    fin.position.x = i * 0.7; motor.add(fin);
  }
  [-1.45, 1.45].forEach(x => {        // end caps
    const cap = mesh(new THREE.CylinderGeometry(1.28, 1.28, 0.18, 36).rotateZ(Math.PI / 2), darkMat);
    cap.position.x = x; motor.add(cap);
  });
  const term = mesh(new THREE.BoxGeometry(1.1, 0.5, 0.8), darkMat);  // terminal box
  term.position.set(-0.2, 1.15, 0); motor.add(term);
  motor.position.set(-6.1, 0, 0);
  rig.add(motor);
  // velocity sensor block on the motor (ISO-tinted)
  const velMat = new THREE.MeshStandardMaterial({
    color: col("--ok", "#5ef2a6"), emissive: col("--ok", "#5ef2a6"),
    emissiveIntensity: 0.25, metalness: 0.4, roughness: 0.5 });
  const vel = mesh(new THREE.BoxGeometry(0.55, 0.55, 0.55), velMat);
  vel.position.set(-5.4, 1.35, 0); rig.add(vel);

  // --- shaft + rotor disc (spin together about X) --------------------------
  const spin = new THREE.Group();
  const shaft = mesh(new THREE.CylinderGeometry(0.26, 0.26, 11, 28).rotateZ(Math.PI / 2), shaftMat);
  shaft.position.set(0.6, 0, 0);
  spin.add(shaft);
  // flexible jaw coupling between the motor drive-end and the test shaft
  const couplMat = std(new THREE.Color(0x32383d), 0.95, 0.3, 1.1);
  [-4.65, -4.05].forEach(cx => {        // two hubs
    const hub = mesh(new THREE.CylinderGeometry(0.46, 0.46, 0.32, 28).rotateZ(Math.PI / 2), couplMat);
    hub.position.set(cx, 0, 0); spin.add(hub);
  });
  const spider = mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.34, 24).rotateZ(Math.PI / 2),
    std(col("--signal", "#ffb454"), 0.1, 0.6, 0.4));   // elastomer spider (matte)
  spider.position.set(-4.35, 0, 0); spin.add(spider);
  const disc = mesh(new THREE.CylinderGeometry(1.55, 1.55, 0.4, 48).rotateZ(Math.PI / 2), steelMat);
  spin.add(disc);
  const hub = mesh(new THREE.CylinderGeometry(0.5, 0.5, 0.5, 28).rotateZ(Math.PI / 2), darkMat);
  spin.add(hub);
  for (let i = 0; i < 6; i++) {       // bolt holes (rotation cue)
    const a = (i / 6) * Math.PI * 2;
    const hole = mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.5, 14).rotateZ(Math.PI / 2), darkMat);
    hole.position.set(0, Math.cos(a) * 1.0, Math.sin(a) * 1.0);
    spin.add(hole);
  }
  rig.add(spin);
  tag(spin, "shaft");

  // --- two pillow-block bearings (DE near motor, NDE far) ------------------
  const bearings = [];
  function pedestal(x, label) {
    const g = new THREE.Group();
    // bolt-down foot with two mounting bolts to the bed
    const foot = mesh(new THREE.BoxGeometry(1.0, 0.4, 2.5), steelMat);
    foot.position.set(x, -1.2, 0); g.add(foot);
    [-1.0, 1.0].forEach(dz => {
      const fb = mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.16, 6), darkMat, false);
      fb.position.set(x, -0.96, dz); g.add(fb);
    });
    // body rising to the split housing bore
    const body = mesh(new THREE.BoxGeometry(1.05, 1.05, 1.35), steelMat);
    body.position.set(x, -0.5, 0); g.add(body);
    [-0.62, 0.62].forEach(dz => {      // vertical split-cap bolts either side of the bore
      const b = mesh(new THREE.CylinderGeometry(0.07, 0.07, 1.2, 8), darkMat, false);
      b.position.set(x, -0.1, dz); g.add(b);
    });
    // dark housing frame around the (visible) colored bearing race
    const housing = mesh(new THREE.TorusGeometry(0.72, 0.15, 18, 40).rotateY(Math.PI / 2), darkMat, false);
    housing.position.set(x, 0, 0); g.add(housing);
    const bmat = new THREE.MeshStandardMaterial({
      color: col("--trace", "#5ef2a6"), emissive: col("--trace", "#5ef2a6"),
      emissiveIntensity: 0.2, metalness: 0.45, roughness: 0.4, envMapIntensity: 0.8 });
    const ring = mesh(new THREE.TorusGeometry(0.55, 0.2, 22, 44).rotateY(Math.PI / 2), bmat, false);
    ring.position.set(x, 0, 0); g.add(ring);                               // bearing race (shows the condition)
    const nip = mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.24, 8), darkMat, false);  // grease nipple
    nip.position.set(x, 0.82, 0); g.add(nip);
    rig.add(g);
    tag(g, "bearing");
    bearings.push({ mat: bmat });
  }
  pedestal(-3.3, "DE");
  pedestal(4.0, "NDE");

  // --- eddy-probe rail (right) ---------------------------------------------
  const probes = new THREE.Group();
  probes.add(mesh(new THREE.BoxGeometry(0.5, 1.7, 1.5), darkMat));
  for (const dz of [-0.45, 0.45]) {
    const p = mesh(new THREE.CylinderGeometry(0.07, 0.07, 1.0, 12), probeMat, false);
    p.position.set(0, 0.7, dz); probes.add(p);
  }
  probes.position.set(6.0, 0, 0);
  rig.add(probes);

  // --- load element: a collar on the shaft + rod + hanging weight ----------
  const loadGroup = new THREE.Group();
  const loadMat = new THREE.MeshStandardMaterial({
    color: col("--signal", "#ffb454"), emissive: col("--signal", "#ffb454"),
    emissiveIntensity: 0.0, metalness: 0.6, roughness: 0.4 });
  const collar = mesh(new THREE.CylinderGeometry(0.44, 0.44, 0.45, 24).rotateZ(Math.PI / 2), darkMat);
  const rod = mesh(new THREE.CylinderGeometry(0.11, 0.11, 1.0, 12), steelMat);
  rod.position.set(0, -0.85, 0);
  const weight = mesh(new THREE.BoxGeometry(1.05, 0.85, 1.05), loadMat);
  weight.position.set(0, -1.6, 0);
  loadGroup.add(collar); loadGroup.add(rod); loadGroup.add(weight);
  loadGroup.position.set(1.7, 0, 0);
  rig.add(loadGroup);
  tag(loadGroup, "load");

  // --- state ----------------------------------------------------------------
  const st = { condition: "normal", rpm: 0, load: "none", running: false };
  let angVel = 0, faulted = false;

  function applyState(s) {
    Object.assign(st, s || {});
    const cc = CONDITION_COLOR[st.condition] || CONDITION_COLOR.normal;
    const c = col(cc[0], cc[1]);
    faulted = st.condition !== "normal";
    bearings.forEach(b => { b.mat.color.copy(c); b.mat.emissive.copy(c); });
    vel.material.color.copy(faulted ? col("--warn", "#ff9f45") : col("--ok", "#5ef2a6"));
    vel.material.emissive.copy(vel.material.color);
    angVel = st.running && st.rpm > 0 ? (st.rpm / 60) * 2 * Math.PI * 0.03 : 0;
    const lv = LOAD_LEVEL[st.load] || 0;            // load -> rod length + weight + glow
    const rodLen = 0.7 + lv * 0.55;
    rod.scale.y = rodLen; rod.position.y = -0.4 - rodLen * 0.5;
    weight.position.y = -0.4 - rodLen - 0.35;
    weight.scale.setScalar(1 + lv * 0.32);
    loadMat.emissiveIntensity = lv === 0 ? 0.0 : 0.15 + lv * 0.12;
  }
  applyState(st);

  // --- picking + hover ------------------------------------------------------
  const ray = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  function pickPart(ev) {
    const r = canvas.getBoundingClientRect();
    ndc.x = ((ev.clientX - r.left) / r.width) * 2 - 1;
    ndc.y = -((ev.clientY - r.top) / r.height) * 2 + 1;
    ray.setFromCamera(ndc, camera);
    const hits = ray.intersectObjects(clickable, true);
    if (!hits.length) return null;
    let o = hits[0].object;
    while (o && !o.userData.part) o = o.parent;
    return o ? o.userData.part : null;
  }
  let downXY = null;
  function onDown(ev) { downXY = [ev.clientX, ev.clientY]; }
  function onUp(ev) {
    if (!downXY) return;
    const moved = Math.hypot(ev.clientX - downXY[0], ev.clientY - downXY[1]);
    downXY = null;
    if (moved > 6) return;                     // a drag (orbit), not a click
    const part = pickPart(ev);
    if (part && opts.onPick) opts.onPick(part, ev.clientX, ev.clientY);
  }
  function onMove(ev) { canvas.style.cursor = pickPart(ev) ? "pointer" : "grab"; }
  renderer.domElement.addEventListener("pointerdown", onDown);
  renderer.domElement.addEventListener("pointerup", onUp);
  renderer.domElement.addEventListener("pointermove", onMove);

  // --- lifecycle: DPI fit, resize, offscreen pause --------------------------
  function fit() {
    const w = canvas.clientWidth || canvas.parentElement.clientWidth || 320;
    const h = canvas.clientHeight || 360;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(h, 1);
    camera.updateProjectionMatrix();
  }
  const clock = new THREE.Clock();
  let raf = 0, visible = true;
  function loop() {
    raf = requestAnimationFrame(loop);
    const dt = clock.getDelta();
    controls.update();
    if (angVel && !REDUCE) spin.rotation.x += angVel * dt;
    const pulse = 0.5 + 0.5 * Math.sin(performance.now() * 0.004);
    bearings.forEach(b => { b.mat.emissiveIntensity = faulted ? 0.3 + 0.55 * pulse : 0.16; });
    renderer.render(scene, camera);
  }
  function start() { if (!raf && visible) { clock.start(); loop(); } }
  function stop() { if (raf) cancelAnimationFrame(raf); raf = 0; }

  const ro = new ResizeObserver(() => { fit(); });
  ro.observe(canvas);
  const io = new IntersectionObserver(es => {
    visible = es[0].isIntersecting;
    if (visible) start(); else stop();
  }, { threshold: 0.02 });
  io.observe(canvas);

  fit();
  start();

  return {
    supported: true,
    setState: applyState,
    stop: function () {
      stop(); ro.disconnect(); io.disconnect();
      renderer.domElement.removeEventListener("pointerdown", onDown);
      renderer.domElement.removeEventListener("pointerup", onUp);
      renderer.domElement.removeEventListener("pointermove", onMove);
      controls.dispose(); renderer.dispose();
    },
    canvas: canvas,
  };
}

window.PrismRig = { create: create, webglOK: webglOK };
