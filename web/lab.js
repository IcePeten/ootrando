import * as THREE from "./three/three.module.js";
import { OrbitControls } from "./three/OrbitControls.js";

const api = window.OOT_ENGINE;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const T = window.T || ((s, ...a) => s.replace(/\{(\d+)\}/g, (m, i) => (i < a.length ? a[i] : m)));

const TARGETS = [
  { id: "link_child", label: "Young Link", desc: "Player · Child", kind: "body", replaces: "Young Link's Body" },
  { id: "link_adult", label: "Adult Link", desc: "Player · Adult", kind: "body", replaces: "Adult Link's Body" },
  { id: "zelda", label: "Young Zelda", desc: "Child · Castle Courtyard", kind: "body", replaces: "Young Zelda's Body and Outfit" },
  { id: "impa", label: "Impa", desc: "Adult · Hyrule Castle", kind: "body" },
  { id: "navi", label: "Navi", desc: "Fairy · Any model or image", kind: "prop" },
];
const MODEL_TYPES = ".glb,.gltf,.vrm";
const PROP_TYPES = ".glb,.gltf,.vrm,.png,.jpg,.jpeg,.webp,.bmp";
const KEEP = { navi: ["Mt_Wings"] };
const BONE_COLOR = 0xf0c060;

const state = {
  ready: false, busy: false, target: null, originals: {}, models: {},
  show: "original", pose: "rest", bones: true, wire: false, spin: false, view: "front",
};
const viewer = { renderer: null, scene: null, camera: null, controls: null, rig: null, running: false, clock: new THREE.Clock() };

function target(id) { return TARGETS.find(t => t.id === id); }

function setLabStatus(text, kind) {
  const el = $("lab-status");
  el.className = "status" + (kind === "error" ? " error" : "");
  el.innerHTML = kind === "busy" ? `<span class="spinner"></span>${esc(text)}` : esc(text || "");
}

function overlay(text) {
  const el = $("lab-overlay");
  el.hidden = !text;
  if (text) el.innerHTML = `<span><span class="spinner"></span>${esc(text)}</span>`;
}

function setBusy(on) {
  state.busy = on;
  document.querySelectorAll("#lab-targets .preset").forEach(b => { b.disabled = on || !state.ready; });
  $("lab-file").disabled = on;
  document.querySelector(".lab-pick").classList.toggle("disabled", on);
}

function renderTargets() {
  $("lab-targets").innerHTML = TARGETS.map(t => `
    <button type="button" class="preset${state.target === t.id ? " on" : ""}" data-target="${t.id}"${state.ready && !state.busy ? "" : " disabled"}>
      <div class="name">${esc(t.label)}</div>
      <div class="desc">${esc(t.desc)}</div>
      ${state.models[t.id] ? `<span class="queued">Custom model added</span>` : ""}
    </button>`).join("");
  document.querySelectorAll("#lab-targets .preset").forEach(b => b.onclick = () => selectTarget(b.dataset.target));
  $("lab-locked").hidden = state.ready;
}

function renderQueue() {
  const keys = Object.keys(state.models);
  $("lab-queue-part").hidden = !keys.length;
  $("lab-queue").innerHTML = keys.map(k => `
    <div class="lab-queue-row">
      <span class="who">${esc(target(k).label)}</span>
      <span class="what">${esc(state.models[k].name)}</span>
      <button type="button" data-open="${k}" class="lab-open">View</button>
      <button type="button" data-remove="${k}">Remove</button>
    </div>`).join("");
  document.querySelectorAll("#lab-queue [data-remove]").forEach(b => b.onclick = () => removeModel(b.dataset.remove));
  document.querySelectorAll("#lab-queue [data-open]").forEach(b => b.onclick = () => {
    selectTarget(b.dataset.open, "custom");
    $("lab-work").scrollIntoView({ behavior: "smooth" });
  });
  const summary = $("lab-summary");
  summary.hidden = !keys.length;
  if (keys.length) {
    const list = keys.map(k => `${esc(target(k).label)} (${esc(state.models[k].name)})`).join(", ");
    const replaced = keys.map(k => target(k).replaces).filter(Boolean);
    summary.innerHTML = `<b>Custom models in this seed:</b> ${list}.<a href="#" id="lab-edit">Edit</a>` +
      (replaced.length ? `<div class="note">These take the place of the ${esc(replaced.join(", "))} choice in Cosmetics.</div>` : "");
    $("lab-edit").onclick = e => { e.preventDefault(); window.showView("models"); $("views").scrollIntoView({ behavior: "smooth" }); };
  }
  renderTargets();
}

function renderReport() {
  const m = state.models[state.target];
  const box = $("lab-report");
  box.hidden = !m;
  if (!m) return;
  const s = m.stats;
  const how = s.method === "rig" ? `${s.mapped} of ${s.bones}` : s.method === "prop" ? `${s.size_cm} cm` : "By shape";
  const howLabel = s.method === "rig" ? "Bones matched" : s.method === "prop" ? "Size" : "Fitted";
  box.innerHTML = `
    <h3>${esc(T("{0} as {1}", m.name, target(state.target).label))}</h3>
    <div class="stats">
      <div class="stat"><div class="n">${s.tris.toLocaleString()}</div><div class="l">Triangles</div></div>
      <div class="stat"><div class="n">${Math.round(s.tris / s.budget * 100)}%</div><div class="l">Of memory budget</div></div>
      <div class="stat"><div class="n">${how}</div><div class="l">${howLabel}</div></div>
    </div>
    ${s.source_tris > s.tris ? `<p class="note">Reduced from ${s.source_tris.toLocaleString()} triangles to fit.</p>` : ""}
    ${s.warnings.length ? `<ul>${s.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
    <p class="note">Added to your next seed. Upload another file to replace it.</p>
    <div class="row center"><button type="button" class="ghost" id="lab-remove">Remove this model</button></div>`;
  $("lab-remove").onclick = () => removeModel(state.target);
}

function setupViewer() {
  if (viewer.renderer) return;
  const canvas = $("lab-canvas");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, 0.01, 100);
  scene.add(new THREE.HemisphereLight(0xfff4e0, 0x2a3329, 1.6));
  const key = new THREE.DirectionalLight(0xffffff, 2.2);
  key.position.set(1.5, 3, 2.5);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xbfd8ff, 1.0);
  rim.position.set(-2, 2, -2.5);
  scene.add(rim);
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.48, 0.5, 64), new THREE.MeshBasicMaterial({ color: 0x6b8a72, side: THREE.DoubleSide, transparent: true, opacity: 0.6 }));
  ring.rotation.x = -Math.PI / 2;
  scene.add(ring);
  viewer.ring = ring;
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.enablePan = false;
  Object.assign(viewer, { renderer, scene, camera, controls });
  new ResizeObserver(resize).observe($("lab-viewer"));
  resize();
}

function resize() {
  if (!viewer.renderer) return;
  const canvas = $("lab-canvas");
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  viewer.renderer.setSize(w, h, false);
  viewer.camera.aspect = w / h;
  viewer.camera.updateProjectionMatrix();
}

function loop() {
  if (!viewer.running) return;
  requestAnimationFrame(loop);
  const t = viewer.clock.getElapsedTime();
  if (viewer.rig) {
    if (state.spin) viewer.rig.group.rotation.y += 0.01;
    applyPose(viewer.rig, state.pose, t);
    updateBones(viewer.rig);
  }
  viewer.controls.update();
  viewer.renderer.render(viewer.scene, viewer.camera);
}

function decode(b64, Type) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Type(bytes.buffer);
}

function texture(png) {
  const tex = new THREE.TextureLoader().load("data:image/png;base64," + png);
  tex.flipY = false;
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.anisotropy = 4;
  return tex;
}

function buildMesh(m, textures, skeleton, cache) {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(decode(m.position, Float32Array), 3));
  g.setAttribute("normal", new THREE.BufferAttribute(decode(m.normal, Float32Array), 3));
  g.setAttribute("uv", new THREE.BufferAttribute(decode(m.uv, Float32Array), 2));
  g.setAttribute("skinIndex", new THREE.BufferAttribute(decode(m.skinIndex, Uint16Array), 4));
  g.setAttribute("skinWeight", new THREE.BufferAttribute(decode(m.skinWeight, Float32Array), 4));
  g.setIndex(new THREE.BufferAttribute(decode(m.index, Uint32Array), 1));
  const masked = m.alpha || /alpha|hair|lash|brow|feather|fur|wing/i.test(m.material || "");
  const mat = new THREE.MeshStandardMaterial({
    roughness: 0.85, metalness: 0, side: THREE.DoubleSide, alphaTest: masked ? 0.4 : 0,
    transparent: false, color: m.color ? new THREE.Color().setRGB(...m.color, THREE.SRGBColorSpace) : 0xffffff,
  });
  if (m.tex && textures[m.tex]) {
    cache[m.tex] = cache[m.tex] || texture(textures[m.tex]);
    mat.map = cache[m.tex];
    mat.color.set(0xffffff);
  } else if (!m.color) {
    mat.color.set(0xb8ad98);
  }
  const mesh = new THREE.SkinnedMesh(g, mat);
  mesh.frustumCulled = false;
  mesh.bind(skeleton, new THREE.Matrix4());
  mesh.userData.material = m.material || "";
  return mesh;
}

function buildRig(payload) {
  const group = new THREE.Group();
  const worlds = payload.bones.map(b => new THREE.Matrix4().set(...b.matrix));
  const bones = payload.bones.map(b => Object.assign(new THREE.Bone(), { name: b.name }));
  const restWorld = worlds.map(w => new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().extractRotation(w)));
  payload.bones.forEach((b, i) => {
    const local = b.parent >= 0 ? worlds[b.parent].clone().invert().multiply(worlds[i]) : worlds[i].clone();
    local.decompose(bones[i].position, bones[i].quaternion, bones[i].scale);
    (b.parent >= 0 ? bones[b.parent] : group).add(bones[i]);
  });
  group.updateMatrixWorld(true);
  const skeleton = new THREE.Skeleton(bones);
  const rest = bones.map(b => b.quaternion.clone());
  const byName = Object.fromEntries(bones.map((b, i) => [b.name, i]));
  const cache = {};
  const original = new THREE.Group();
  payload.meshes.forEach(m => original.add(buildMesh(m, payload.textures, skeleton, cache)));
  group.add(original);

  const inFace = i => { for (let k = payload.bones[i].parent; k >= 0; k = payload.bones[k].parent) if (payload.bones[k].name === "Face_Root") return true; return false; };
  const shown = payload.bones.map((b, i) => i).filter(i => payload.bones[i].parent >= 0 && !/^(Ph_|Root$|Skl_Root$|Face_Root$)/.test(payload.bones[i].name) && !inFace(i));
  const lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(shown.length * 6), 3));
  const lines = new THREE.LineSegments(lineGeo, new THREE.LineBasicMaterial({ color: BONE_COLOR, depthTest: false, transparent: true, opacity: 0.95 }));
  lines.renderOrder = 10;
  lines.frustumCulled = false;
  const dotGeo = new THREE.BufferGeometry();
  dotGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(shown.length * 3), 3));
  const dots = new THREE.Points(dotGeo, new THREE.PointsMaterial({ color: 0xfff1c8, size: 4, sizeAttenuation: false, depthTest: false, transparent: true }));
  dots.renderOrder = 11;
  dots.frustumCulled = false;
  viewer.scene.add(lines, dots);

  const box = new THREE.Box3();
  payload.meshes.forEach((m, k) => {
    const pos = original.children[k].geometry.attributes.position;
    for (let i = 0; i < pos.count; i += 7) box.expandByPoint(new THREE.Vector3().fromBufferAttribute(pos, i));
  });
  return { payload, group, bones, skeleton, rest, restWorld, byName, original, custom: null, lines, dots, shown, box, kind: payload.kind, id: payload.id };
}

function disposeRig(rig) {
  if (!rig) return;
  viewer.scene.remove(rig.group, rig.lines, rig.dots);
  rig.group.traverse(o => {
    if (o.geometry) o.geometry.dispose();
    if (o.material) { if (o.material.map) o.material.map.dispose(); o.material.dispose(); }
  });
  rig.lines.geometry.dispose();
  rig.dots.geometry.dispose();
}

function updateBones(rig) {
  rig.lines.visible = rig.dots.visible = state.bones;
  if (!state.bones) return;
  const lp = rig.lines.geometry.attributes.position, dp = rig.dots.geometry.attributes.position;
  const a = new THREE.Vector3(), b = new THREE.Vector3();
  rig.shown.forEach((i, k) => {
    rig.bones[i].getWorldPosition(a);
    rig.bones[i].parent.isBone ? rig.bones[i].parent.getWorldPosition(b) : b.copy(a);
    lp.setXYZ(k * 2, b.x, b.y, b.z);
    lp.setXYZ(k * 2 + 1, a.x, a.y, a.z);
    dp.setXYZ(k, a.x, a.y, a.z);
  });
  lp.needsUpdate = dp.needsUpdate = true;
}

const tmpQ = new THREE.Quaternion();
function turn(rig, name, axis, angle) {
  const i = rig.byName[name];
  if (i === undefined) return;
  const parent = rig.payload.bones[i].parent;
  const pq = parent >= 0 ? rig.restWorld[parent] : new THREE.Quaternion();
  tmpQ.setFromAxisAngle(axis, angle);
  rig.bones[i].quaternion.copy(pq.clone().invert().multiply(tmpQ).multiply(pq).multiply(rig.rest[i]));
}

const X = new THREE.Vector3(1, 0, 0), Z = new THREE.Vector3(0, 0, 1);
function applyPose(rig, pose, t) {
  rig.bones.forEach((b, i) => b.quaternion.copy(rig.rest[i]));
  if (rig.kind === "prop" || pose === "rest") return;
  const drop = 1.2;
  turn(rig, "Arm_1_L", Z, -drop);
  turn(rig, "Arm_1_R", Z, drop);
  turn(rig, "Arm_2_L", Z, -0.15);
  turn(rig, "Arm_2_R", Z, 0.15);
  if (pose === "walk") {
    const s = Math.sin(t * 4.2);
    turn(rig, "Leg_1_L", X, -0.55 * s);
    turn(rig, "Leg_1_R", X, 0.55 * s);
    turn(rig, "Leg_2_L", X, 0.7 * Math.max(0, s));
    turn(rig, "Leg_2_R", X, 0.7 * Math.max(0, -s));
    const swing = new THREE.Quaternion();
    for (const [side, sign, dir] of [["L", 1, -1], ["R", -1, 1]]) {
      const i = rig.byName[`Arm_1_${side}`];
      if (i === undefined) continue;
      swing.setFromAxisAngle(X, 0.45 * s * sign);
      const parent = rig.payload.bones[i].parent;
      const pq = parent >= 0 ? rig.restWorld[parent] : new THREE.Quaternion();
      const down = new THREE.Quaternion().setFromAxisAngle(Z, drop * dir);
      rig.bones[i].quaternion.copy(pq.clone().invert().multiply(swing).multiply(down).multiply(pq).multiply(rig.rest[i]));
    }
  }
}

function frame(rig) {
  const box = rig.box.clone();
  if (rig.custom) rig.custom.children.forEach(m => box.union(new THREE.Box3().setFromBufferAttribute(m.geometry.attributes.position)));
  const size = box.getSize(new THREE.Vector3()), center = box.getCenter(new THREE.Vector3());
  const h = Math.max(size.y, size.x * 0.8, 0.05);
  const dist = h / (2 * Math.tan(THREE.MathUtils.degToRad(viewer.camera.fov / 2))) * 1.25;
  const dir = { front: [0, 0.08, 1], side: [1, 0.08, 0], back: [0, 0.08, -1] }[state.view];
  viewer.controls.target.copy(center);
  viewer.camera.position.copy(center).add(new THREE.Vector3(...dir).normalize().multiplyScalar(dist));
  viewer.camera.near = dist / 100;
  viewer.camera.far = dist * 20;
  viewer.camera.updateProjectionMatrix();
  viewer.ring.scale.setScalar(Math.max(size.x, size.z, h * 0.5) * 1.1);
  viewer.ring.position.set(center.x, box.min.y, center.z);
  viewer.controls.update();
}

function attachCustom(rig, fit) {
  if (rig.custom) {
    rig.group.remove(rig.custom);
    rig.custom.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) { if (o.material.map) o.material.map.dispose(); o.material.dispose(); } });
    rig.custom = null;
  }
  if (!fit) return;
  const custom = new THREE.Group();
  const cache = {};
  fit.preview.meshes.forEach(m => custom.add(buildMesh(m, fit.preview.textures, rig.skeleton, cache)));
  rig.group.add(custom);
  rig.custom = custom;
}

function applyShow() {
  const rig = viewer.rig;
  const has = !!(rig && rig.custom);
  if (!has && state.show === "custom") state.show = "original";
  document.querySelector('[data-show="custom"]').disabled = !has;
  document.querySelectorAll("[data-show]").forEach(b => b.classList.toggle("on", b.dataset.show === state.show));
  if (!rig) return;
  const keep = KEEP[rig.id] || [];
  rig.original.children.forEach(m => { m.visible = state.show === "original" || keep.some(k => m.userData.material.startsWith(k)); });
  if (rig.custom) rig.custom.visible = state.show === "custom";
  rig.group.traverse(o => { if (o.material) o.material.wireframe = state.wire; });
  const t = target(rig.id);
  const fit = state.models[rig.id];
  $("lab-caption").textContent = state.show === "custom" && fit ? T("{0} as {1}", fit.name, t.label) : T("{0} · Original", t.label);
}

async function selectTarget(id, show) {
  if (state.busy || !state.ready) return;
  state.target = id;
  renderTargets();
  $("lab-work").hidden = false;
  const t = target(id);
  $("lab-file").accept = t.kind === "prop" ? PROP_TYPES : MODEL_TYPES;
  $("lab-upload-title").textContent = state.models[id] ? `Replace the model for ${t.label}` : `Add a model for ${t.label}`;
  $("lab-upload-hint").textContent = (t.kind === "prop" ? T(".glb, .gltf, .vrm, or any picture.") : ".glb, .gltf or .vrm.") + " " + T("Drop a file here, or");
  document.querySelector("[data-pose]").parentElement.hidden = t.kind === "prop";
  setLabStatus("");
  renderReport();
  setupViewer();
  startLoop();
  if (viewer.rig && viewer.rig.id !== id) { disposeRig(viewer.rig); viewer.rig = null; }
  if (!viewer.rig) {
    setBusy(true);
    overlay(`Reading ${t.label} from your game`);
    try {
      state.originals[id] = state.originals[id] || await api.labTarget(id);
      viewer.rig = buildRig(state.originals[id]);
      viewer.scene.add(viewer.rig.group);
    } catch (e) {
      overlay("");
      setLabStatus(`Couldn't load ${t.label}: ${e.message}`, "error");
      if (window.reportError) window.reportError("lab-target", e, { detail: id });
      setBusy(false);
      return;
    }
    overlay("");
    setLabStatus("");
    setBusy(false);
  }
  attachCustom(viewer.rig, state.models[id]);
  state.show = show || (state.models[id] ? "custom" : "original");
  applyShow();
  frame(viewer.rig);
}

async function fitFile(file) {
  if (!file || state.busy || !state.target) return;
  const id = state.target, t = target(id);
  const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  const allowed = (t.kind === "prop" ? PROP_TYPES : MODEL_TYPES).split(",");
  if (!allowed.includes(ext)) {
    setLabStatus(`${ext || "That file"} can't be used for ${t.label}. Use ${allowed.join(", ")}.`, "error");
    return;
  }
  setBusy(true);
  setLabStatus("Reading your model", "busy");
  overlay(`Fitting ${file.name} onto ${t.label}`);
  try {
    const result = await api.labFit(id, file);
    state.models[id] = { name: file.name, stats: result, preview: result.preview };
    if (viewer.rig && viewer.rig.id === id) {
      attachCustom(viewer.rig, state.models[id]);
      state.show = "custom";
      applyShow();
      frame(viewer.rig);
    }
    setLabStatus("");
    $("lab-upload-title").textContent = `Replace the model for ${t.label}`;
  } catch (e) {
    setLabStatus(e.message, "error");
  } finally {
    overlay("");
    setBusy(false);
    renderReport();
    renderQueue();
  }
}

async function removeModel(id) {
  if (state.busy) return;
  delete state.models[id];
  try { await api.labDrop(id); } catch {}
  if (viewer.rig && viewer.rig.id === id) {
    attachCustom(viewer.rig, null);
    state.show = "original";
    applyShow();
  }
  if (state.target === id) {
    $("lab-upload-title").textContent = `Add a model for ${target(id).label}`;
    renderReport();
  }
  renderQueue();
}

function startLoop() {
  if (viewer.running || !viewer.renderer) return;
  viewer.running = true;
  resize();
  loop();
}

function setupControls() {
  document.querySelectorAll("[data-show]").forEach(b => b.onclick = () => { state.show = b.dataset.show; applyShow(); });
  document.querySelectorAll("[data-view3d]").forEach(b => b.onclick = () => {
    state.view = b.dataset.view3d;
    document.querySelectorAll("[data-view3d]").forEach(x => x.classList.toggle("on", x === b));
    if (viewer.rig) { viewer.rig.group.rotation.y = 0; frame(viewer.rig); }
  });
  document.querySelectorAll("[data-pose]").forEach(b => b.onclick = () => {
    state.pose = b.dataset.pose;
    document.querySelectorAll("[data-pose]").forEach(x => x.classList.toggle("on", x === b));
  });
  const toggle = (id, key, after) => $(id).onclick = () => { state[key] = !state[key]; $(id).classList.toggle("on", state[key]); if (after) after(); };
  toggle("lab-bones", "bones");
  toggle("lab-wire", "wire", applyShow);
  toggle("lab-spin", "spin", () => { if (!state.spin && viewer.rig) viewer.rig.group.rotation.y = 0; });
  $("lab-file").onchange = () => { const f = $("lab-file").files[0]; $("lab-file").value = ""; fitFile(f); };
  const drop = $("lab-drop");
  drop.addEventListener("dragover", e => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", e => { e.preventDefault(); drop.classList.remove("over"); fitFile(e.dataTransfer.files[0]); });
}

function init() {
  const tab = document.querySelector('#views [data-view="models"]');
  if (!api || !api.lab) {
    if (tab) tab.hidden = true;
    return;
  }
  window.OOT_LAB = {
    queued: () => Object.keys(state.models),
    usage: () => Object.fromEntries(Object.entries(state.models).map(([k, m]) => [k, m.name.slice(m.name.lastIndexOf(".") + 1).toLowerCase()])),
    busy: () => state.busy,
    status: text => { setLabStatus(text, "busy"); if (!$("lab-overlay").hidden) overlay(text); },
  };
  setupControls();
  renderTargets();
  renderQueue();
  window.addEventListener("oot-game", () => {
    state.ready = true;
    state.models = {};
    state.originals = {};
    if (viewer.rig) { disposeRig(viewer.rig); viewer.rig = null; }
    state.target = null;
    $("lab-work").hidden = true;
    renderQueue();
  });
  window.addEventListener("oot-view", e => {
    if (e.detail === "models") { if (viewer.renderer) startLoop(); }
    else viewer.running = false;
  });
}

init();
