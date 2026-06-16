/* scene.js — PRISM landing hero (Three.js, ES module).
   A rotor made of particle rings spins about its axis; at the bearing plane,
   the REAL measured shaft orbit (window.PRISM_DATA.orbit, band-passed dis1/dis2
   from the ZHT1 bench) traces as a glowing loop. Degrades safely: any failure
   hides the canvas and the CSS gradient hero remains. */
import * as THREE from 'three';

(function () {
  'use strict';

  var canvas = document.getElementById('hero-canvas');
  if (!canvas) return;

  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var mobile = window.matchMedia('(max-width: 860px)').matches;
  var D = window.PRISM_DATA || null;

  var renderer, scene, camera, shaft, orbitLine, orbitHead, dust;
  var running = false, heroVisible = true;
  var mouse = { x: 0, y: 0 }, cam = { x: 0, y: 0 };
  var clock = new THREE.Clock();

  try {
    renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: !mobile });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, mobile ? 1.5 : 2));
  } catch (e) {
    canvas.style.display = 'none';
    return;
  }

  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(45, 1, 0.1, 60);
  camera.position.set(0, 0.55, 7.4);

  /* ------------------------------------------------ shaft of particle rings */
  var RINGS = mobile ? 26 : 42;
  var PER_RING = mobile ? 48 : 80;
  var LEN = 6.4, RADIUS = 0.62;
  var nPts = RINGS * PER_RING;
  var pos = new Float32Array(nPts * 3);
  var col = new Float32Array(nPts * 3);
  var c1 = new THREE.Color('#2f5d96'), c2 = new THREE.Color('#6ee7ff');
  var k = 0;
  for (var r = 0; r < RINGS; r++) {
    var x = -LEN / 2 + (r / (RINGS - 1)) * LEN;
    var tint = c1.clone().lerp(c2, r / (RINGS - 1));
    for (var p = 0; p < PER_RING; p++) {
      var th = (p / PER_RING) * Math.PI * 2 + r * 0.21;   // helical offset
      pos[k * 3] = x;
      pos[k * 3 + 1] = Math.cos(th) * RADIUS;
      pos[k * 3 + 2] = Math.sin(th) * RADIUS;
      col[k * 3] = tint.r; col[k * 3 + 1] = tint.g; col[k * 3 + 2] = tint.b;
      k++;
    }
  }
  var shaftGeo = new THREE.BufferGeometry();
  shaftGeo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  shaftGeo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  shaft = new THREE.Points(shaftGeo, new THREE.PointsMaterial({
    size: mobile ? 0.03 : 0.024, vertexColors: true, transparent: true,
    opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false,
    sizeAttenuation: true
  }));

  /* --------------------------------- the REAL shaft orbit, at bearing plane */
  var rotor = new THREE.Group();
  rotor.add(shaft);
  if (D && D.orbit && D.orbit.x.length > 2) {
    var ox = D.orbit.x, oy = D.orbit.y, n = ox.length;
    var oPos = new Float32Array(n * 3);
    var OS = 1.15, OX = LEN * 0.31;            // orbit scale + bearing position
    for (var i = 0; i < n; i++) {
      oPos[i * 3] = OX;
      oPos[i * 3 + 1] = oy[i] * OS;
      oPos[i * 3 + 2] = ox[i] * OS;
    }
    var oGeo = new THREE.BufferGeometry();
    oGeo.setAttribute('position', new THREE.BufferAttribute(oPos, 3));
    orbitLine = new THREE.LineLoop(oGeo, new THREE.LineBasicMaterial({
      color: 0x6ee7ff, transparent: true, opacity: 0.55,
      blending: THREE.AdditiveBlending
    }));
    rotor.add(orbitLine);
    orbitHead = new THREE.Mesh(
      new THREE.SphereGeometry(0.035, 10, 10),
      new THREE.MeshBasicMaterial({ color: 0xbdf3ff }));
    rotor.add(orbitHead);
    // a faint counterpart ring at the other bearing
    var ring2 = orbitLine.clone();
    ring2.material = orbitLine.material.clone();
    ring2.material.opacity = 0.18;
    ring2.position.x = -2 * OX;
    rotor.add(ring2);
  }
  rotor.rotation.z = -0.16;
  rotor.rotation.y = 0.55;
  rotor.position.set(mobile ? 0 : 1.15, mobile ? 1.25 : 0.15, 0);
  if (mobile) rotor.scale.setScalar(0.72);
  scene.add(rotor);

  /* ------------------------------------------------------------- dust field */
  var ND = mobile ? 200 : 520;
  var dPos = new Float32Array(ND * 3);
  for (var d = 0; d < ND; d++) {
    dPos[d * 3] = (Math.random() - 0.5) * 22;
    dPos[d * 3 + 1] = (Math.random() - 0.5) * 12;
    dPos[d * 3 + 2] = (Math.random() - 0.5) * 10 - 2;
  }
  var dGeo = new THREE.BufferGeometry();
  dGeo.setAttribute('position', new THREE.BufferAttribute(dPos, 3));
  dust = new THREE.Points(dGeo, new THREE.PointsMaterial({
    color: 0x5b9bd5, size: 0.016, transparent: true, opacity: 0.45,
    blending: THREE.AdditiveBlending, depthWrite: false
  }));
  scene.add(dust);

  /* ---------------------------------------------------------------- sizing */
  function resize() {
    var w = canvas.clientWidth || canvas.parentElement.clientWidth;
    var h = canvas.clientHeight || canvas.parentElement.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  resize();
  window.addEventListener('resize', resize);

  /* ------------------------------------------------------------- animation */
  var headIdx = 0;
  function frame() {
    var dt = Math.min(clock.getDelta(), 0.05);
    rotor.rotation.x += dt * 0.55;                       // shaft spin
    dust.rotation.y += dt * 0.015;
    if (orbitHead && D) {
      var nOrb = D.orbit.x.length;
      headIdx = (headIdx + Math.max(1, Math.round(dt * 220))) % nOrb;
      var attr = orbitLine.geometry.getAttribute('position');
      orbitHead.position.set(attr.getX(headIdx), attr.getY(headIdx), attr.getZ(headIdx));
    }
    // gentle pointer parallax
    cam.x += (mouse.x * 0.5 - cam.x) * 0.04;
    cam.y += (mouse.y * 0.3 - cam.y) * 0.04;
    camera.position.x = cam.x;
    camera.position.y = 0.55 + cam.y;
    camera.lookAt(0.6, 0, 0);
    renderer.render(scene, camera);
  }
  function loop() {
    if (!running) return;
    frame();
    window.requestAnimationFrame(loop);
  }
  function setRunning(on) {
    if (on && !running && !reduce) { running = true; clock.getDelta(); loop(); }
    else if (!on) { running = false; }
  }

  if (!mobile) {
    window.addEventListener('pointermove', function (e) {
      mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
      mouse.y = -((e.clientY / window.innerHeight) * 2 - 1);
    });
  }

  if ('IntersectionObserver' in window) {
    new IntersectionObserver(function (es) {
      heroVisible = es[0].isIntersecting;
      setRunning(heroVisible && !document.hidden);
    }, { threshold: 0.02 }).observe(canvas);
  }
  document.addEventListener('visibilitychange', function () {
    setRunning(heroVisible && !document.hidden);
  });

  if (reduce) { frame(); }          // single static frame
  else { setRunning(true); }
})();
