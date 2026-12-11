import * as THREE from 'three';
import { ledgerScene as design, ledgerCameraDistance } from '@/content/ledgerScene';

type Controls = { setPaused: (paused: boolean) => void; dispose: () => void };

function roundedRect(w: number, h: number, r: number) {
  const s = new THREE.Shape();
  const x = -w / 2, y = -h / 2;
  s.moveTo(x + r, y); s.lineTo(x + w - r, y);
  s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + h - r); s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  s.lineTo(x + r, y + h); s.quadraticCurveTo(x, y + h, x, y + h - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
  return s;
}

/** A decorative, client-only scene. No network requests or application data. */
export function createLedgerScene(host: HTMLDivElement, onFirstFrame: () => void, onFailure: () => void): Controls {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, .1, 100);
  const renderer = new THREE.WebGLRenderer({alpha: true, antialias: true, powerPreference: 'low-power'});
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  const disposers: (() => void)[] = [];
  let disposed = false, paused = false, visible = false, ready = false, frame = 0;
  let elapsed = 0, previous = 0, targetX = 0, targetY = 0, scroll = 0;
  const geom = <T extends THREE.BufferGeometry>(g: T): T => { geometries.add(g); return g; };
  const mat = <T extends THREE.Material>(m: T): T => { materials.add(m); return m; };
  function dispose() {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(frame); frame = 0;
    for (const stop of disposers.reverse()) stop();
    for (const g of geometries) g.dispose();
    for (const m of materials) m.dispose();
    scene.clear(); renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove();
  }
  function fail() { dispose(); onFailure(); }
  try {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, design.maxPixelRatio));
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    renderer.domElement.setAttribute('aria-hidden', 'true');
    host.appendChild(renderer.domElement);

    scene.add(new THREE.AmbientLight(0xb9c6ff, 1.7));
    const key = new THREE.DirectionalLight(0xe0ddff, 3.2); key.position.set(-3, 5, 6); scene.add(key);
    const rim = new THREE.DirectionalLight(design.colors.cyan, 2.8); rim.position.set(5, -2, -3); scene.add(rim);
    const fill = new THREE.DirectionalLight(0x9f7cff, 1.6); fill.position.set(3, 2, 4); scene.add(fill);

    const ledger = new THREE.Group(); scene.add(ledger);
    const plate = geom(new THREE.ExtrudeGeometry(roundedRect(3.35, 4.12, .30), {
      depth: .14, bevelEnabled: true, bevelSize: .075, bevelThickness: .065, bevelSegments: 3, curveSegments: 12, steps: 1,
    }));
    const border = geom(new THREE.EdgesGeometry(plate, 25));
    const borderMat = mat(new THREE.LineBasicMaterial({color: design.colors.lavender, transparent: true, opacity: .48}));
    for (const [i, p] of design.plates.entries()) {
      const layer = new THREE.Group(); layer.position.set(p.x, p.y, p.z); ledger.add(layer);
      const material = mat(new THREE.MeshPhysicalMaterial({color: p.color, roughness: .27, metalness: .46, clearcoat: 1, clearcoatRoughness: .18, transparent: true, opacity: i === 2 ? .96 : .72, depthWrite: i === 2}));
      const mesh = new THREE.Mesh(plate, material); mesh.renderOrder = i; layer.add(mesh);
      const outline = new THREE.LineSegments(border, borderMat); outline.renderOrder = i + 3; layer.add(outline);
    }
    // Front-face inset and decorative lines. No text, prices or user records.
    const face = new THREE.Group(); face.position.z = .17; ledger.add(face);
    const panel = new THREE.Mesh(geom(new THREE.ShapeGeometry(roundedRect(2.97, 3.75, .23), 16)), mat(new THREE.MeshBasicMaterial({color: design.colors.ink})));
    face.add(panel);
    const lineMat = mat(new THREE.MeshBasicMaterial({color: design.colors.lavender, transparent: true, opacity: .75}));
    const accentMat = mat(new THREE.MeshBasicMaterial({color: design.colors.cyan}));
    function bar(w: number, h: number, x: number, y: number, material: THREE.Material) {
      const item = new THREE.Mesh(geom(new THREE.ShapeGeometry(roundedRect(w, h, Math.min(h / 2, .06)), 6)), material);
      item.position.set(x, y, .025); face.add(item);
    }
    bar(.90, .08, -.84, 1.48, lineMat); bar(.24, .08, 1.09, 1.48, accentMat);
    bar(1.94, .08, -.20, -1.10, lineMat); bar(1.32, .08, -.51, -1.37, lineMat);
    bar(.64, .12, .86, -1.39, accentMat);
    const shield = new THREE.Shape();
    shield.moveTo(0, .94); shield.lineTo(.83, .60); shield.lineTo(.77, -.03);
    shield.quadraticCurveTo(.63, -.57, 0, -.84);
    shield.quadraticCurveTo(-.63, -.57, -.77, -.03); shield.lineTo(-.83, .60); shield.closePath();
    const shieldMesh = new THREE.Mesh(geom(new THREE.ExtrudeGeometry(shield, {depth: .11, bevelEnabled: true, bevelThickness: .035, bevelSize: .035, bevelSegments: 3, steps: 1})), mat(new THREE.MeshPhysicalMaterial({color: design.colors.violet, metalness: .35, roughness: .26, clearcoat: 1, emissive: 0x342475, emissiveIntensity: .35})));
    shieldMesh.position.set(0, .28, .08); face.add(shieldMesh);
    const checkPoints = [new THREE.Vector3(-.34, .29, .24), new THREE.Vector3(-.08, .02, .24), new THREE.Vector3(.41, .55, .24)];
    const check = new THREE.Mesh(geom(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(checkPoints, false, 'centripetal'), 24, .065, 8, false)), accentMat); face.add(check);

    const orbit = new THREE.Group(); orbit.position.z = -1.7; scene.add(orbit);
    const ringMat = mat(new THREE.MeshBasicMaterial({color: design.colors.lavender, transparent: true, opacity: .24, depthWrite: false}));
    for (const [i, radius] of [2.72, 3.05, 3.39].entries()) {
      const ring = new THREE.Mesh(geom(new THREE.TorusGeometry(radius, .011, 6, 96)), ringMat);
      ring.rotation.set(.24 + i * .12, -.28 + i * .15, i * .5); orbit.add(ring);
    }
    const satelliteGeom = geom(new THREE.IcosahedronGeometry(.14, 1));
    const satelliteMat = mat(new THREE.MeshStandardMaterial({color: design.colors.cyan, emissive: 0x2ea591, emissiveIntensity: .7, roughness: .34, metalness: .25}));
    const satellites = [0, 1, 2].map(() => {const m = new THREE.Mesh(satelliteGeom, satelliteMat); orbit.add(m); return m;});
    const positions: number[] = [];
    for (let i = 0; i < design.particleCount; i++) {
      const a = i * 2.39996323, r = 2.7 + (i % 9) * .17;
      positions.push(Math.cos(a) * r, Math.sin(a) * r, -2.0 - (i % 7) * .13);
    }
    const starsGeo = geom(new THREE.BufferGeometry()); starsGeo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    const stars = new THREE.Points(starsGeo, mat(new THREE.PointsMaterial({color: design.colors.white, size: .038, transparent: true, opacity: .55, depthWrite: false}))); scene.add(stars);
    const surface = host.closest('.ed-hero') ?? host;
    function pointer(e: Event) { const p = e as PointerEvent; if (p.pointerType !== 'mouse') return; const r = host.getBoundingClientRect(); targetX = THREE.MathUtils.clamp((p.clientX - r.left) / Math.max(1,r.width) - .5, -.5, .5); targetY = THREE.MathUtils.clamp((p.clientY - r.top) / Math.max(1,r.height) - .5, -.5, .5); }
    function reset() { targetX = 0; targetY = 0; }
    function updateScroll() { scroll = THREE.MathUtils.clamp(-surface.getBoundingClientRect().top / Math.max(1,surface.getBoundingClientRect().height), 0, 1); }
    function draw(time: number, advance: boolean) {
      if (advance && previous) elapsed += Math.min((time - previous) / 1000, .05);
      previous = advance ? time : 0;
      ledger.rotation.x = THREE.MathUtils.lerp(ledger.rotation.x, -.13 + targetY * .16, .065);
      ledger.rotation.y = THREE.MathUtils.lerp(ledger.rotation.y, -.39 + targetX * .28, .065);
      ledger.rotation.z = -.15 + Math.sin(elapsed * .45) * .055;
      ledger.position.y = Math.sin(elapsed * .85) * .16 + scroll * .35;
      orbit.rotation.z = elapsed * .045;
      satellites.forEach((m, i) => { const a = elapsed * (.20 + i * .025) + i * 2.09; const r = 2.8 + i * .25; m.position.set(Math.cos(a) * r, Math.sin(a) * r, .15); m.rotation.set(a, a * .5, 0); });
      renderer.render(scene, camera);
      if (!ready) { ready = true; onFirstFrame(); }
    }
    ledger.rotation.set(-.13, -.39, -.15);
    function tick(time: number) { frame = 0; if (disposed || paused || !visible || document.hidden) return; try { draw(time, true); frame = requestAnimationFrame(tick); } catch { fail(); } }
    function sync() { if (disposed) return; if (paused || !visible || document.hidden) {cancelAnimationFrame(frame); frame = 0; previous = 0;} else if (!frame) frame = requestAnimationFrame(tick); }
    function resize() { if (disposed) return; try { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; camera.aspect = w / h; camera.position.z = ledgerCameraDistance(camera.aspect); camera.updateProjectionMatrix(); renderer.setSize(w, h, false); draw(performance.now(), false); } catch { fail(); } }
    const observer = new IntersectionObserver(entries => { visible = entries.some(e => e.isIntersecting); sync(); }, {threshold: .01});
    observer.observe(host); disposers.push(() => observer.disconnect());
    const size = new ResizeObserver(resize); size.observe(host); disposers.push(() => size.disconnect());
    const lost = (e: Event) => { e.preventDefault(); fail(); };
    renderer.domElement.addEventListener('webglcontextlost', lost); disposers.push(() => renderer.domElement.removeEventListener('webglcontextlost', lost));
    surface.addEventListener('pointermove', pointer, {passive:true}); surface.addEventListener('pointerleave', reset); disposers.push(() => {surface.removeEventListener('pointermove',pointer); surface.removeEventListener('pointerleave',reset);});
    window.addEventListener('scroll', updateScroll, {passive:true}); disposers.push(() => window.removeEventListener('scroll', updateScroll));
    document.addEventListener('visibilitychange', sync); disposers.push(() => document.removeEventListener('visibilitychange', sync));
    updateScroll(); resize();
    return {setPaused(value) {paused = value; sync();}, dispose};
  } catch (err) { dispose(); throw err; }
}
