import {
  DataTexture,
  RGBAFormat,
  RepeatWrapping,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  LineBasicMaterial,
  BoxGeometry,
  ConeGeometry,
  CylinderGeometry,
  SphereGeometry,
  TorusGeometry,
  EdgesGeometry,
  Shape,
  Path,
  ExtrudeGeometry,
  LatheGeometry,
  Vector2,
  PlaneGeometry,
  ShadowMaterial,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { cradle as C } from "./config/cradle";
import { dimensions as D } from "./config/dimensions";

function roundedProfile(
  path: Shape | Path,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  path.moveTo(x + r, y);
  path.lineTo(x + w - r, y);
  path.quadraticCurveTo(x + w, y, x + w, y + r);
  path.lineTo(x + w, y + h - r);
  path.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  path.lineTo(x + r, y + h);
  path.quadraticCurveTo(x, y + h, x, y + h - r);
  path.lineTo(x, y + r);
  path.quadraticCurveTo(x, y, x + r, y);
}

/** Local, deterministic machining texture; no remote HDRI or image requests. */
export function createResources() {
  const pixels = new Uint8Array(256 * 64 * 4);
  let seed = 173;
  for (let row = 0; row < 64; row++) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const band = seed % 26;
    for (let col = 0; col < 256; col++) {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      const shade = 174 + band + (seed % 9);
      const offset = (row * 256 + col) * 4;
      pixels[offset] = pixels[offset + 1] = pixels[offset + 2] = shade;
      pixels[offset + 3] = 255;
    }
  }
  const brushed = new DataTexture(pixels, 256, 64, RGBAFormat);
  brushed.wrapS = brushed.wrapT = RepeatWrapping;
  brushed.repeat.set(3, 6);
  brushed.needsUpdate = true;
  const aluminum = new MeshPhysicalMaterial({
    color: "#939da5",
    metalness: 0.86,
    roughness: 0.31,
    roughnessMap: brushed,
    bumpMap: brushed,
    bumpScale: 0.004,
    clearcoat: 0.15,
    transparent: true,
  });
  const frame = aluminum.clone();
  frame.color.set("#8d887b");
  frame.roughness = 0.38;
  const stageMetal = aluminum.clone();
  stageMetal.color.set("#bbc1c7");
  stageMetal.roughness = 0.24;
  const stageBody = aluminum.clone();
  stageBody.color.set("#6d767c");
  stageBody.roughness = 0.38;
  const floor = new ShadowMaterial({
    color: "#000000",
    opacity: 0.24,
    transparent: true,
    depthWrite: false,
  });
  const ceramic = new MeshPhysicalMaterial({
    color: "#f8f6ed",
    roughness: 0.32,
    metalness: 0,
    clearcoat: 0.22,
  });
  const housing = aluminum.clone();
  const table = aluminum.clone();
  table.color.set("#6d747b");
  table.roughness = 0.5;
  const housingSeam = new MeshStandardMaterial({
    color: "#262d33",
    roughness: 0.6,
    metalness: 0.65,
    transparent: true,
  });
  const poles = new MeshPhysicalMaterial({
    color: "#bfc5c6",
    metalness: 0.94,
    roughness: 0.2,
    bumpMap: brushed,
    bumpScale: 0.001,
    transparent: true,
  });
  const dark = new MeshStandardMaterial({
    color: "#0e141b",
    metalness: 0.5,
    roughness: 0.68,
    roughnessMap: brushed,
  });
  const stageDark = dark.clone();
  stageDark.transparent = true;
  const externalDark = dark.clone();
  externalDark.transparent = true;
  const gold = new MeshPhysicalMaterial({
    color: "#c79732",
    metalness: 0.94,
    roughness: 0.24,
    roughnessMap: brushed,
    bumpMap: brushed,
    bumpScale: 0.003,
    clearcoat: 0.14,
  });
  const substrate = new MeshStandardMaterial({
    color: "#ede9df",
    metalness: 0.03,
    roughness: 0.55,
  });
  const yig = new MeshPhysicalMaterial({
    color: "#10151a",
    metalness: 0.28,
    roughness: 0.055,
    clearcoat: 1,
    clearcoatRoughness: 0.025,
  });
  const black = new MeshStandardMaterial({
    color: "#05090c",
    metalness: 0.2,
    roughness: 0.54,
  });
  const rubber = new MeshStandardMaterial({
    color: "#3189da",
    roughness: 0.54,
  });
  const cradle = new MeshStandardMaterial({
    color: "#efbd19",
    metalness: 0,
    roughness: 0.72,
    transparent: true,
  });
  const retainer = new MeshPhysicalMaterial({
    color: "#d1dde2",
    metalness: 0,
    roughness: 0.35,
    transparent: true,
    opacity: 0.38,
    depthWrite: false,
  });
  const selection = new LineBasicMaterial({
    color: "#73d5e9",
    transparent: true,
    opacity: 0.8,
  });
  const box = new RoundedBoxGeometry(1, 1, 1, 3, 0.025);
  const cube = new BoxGeometry(1, 1, 1);
  const cylinder = new CylinderGeometry(1, 1, 1, 48);
  const bolt = new CylinderGeometry(1, 1, 1, 6);
  const sphere = new SphereGeometry(1, 48, 32);
  const torus = new TorusGeometry(1, 0.045, 8, 48);
  const fieldRing = new TorusGeometry(1, 0.014, 8, 72);
  const edge = new EdgesGeometry(box, 24);
  const hole = new CylinderGeometry(0.036, 0.036, 0.005, 12);
  const readout = new MeshStandardMaterial({
    color: "#82968c",
    roughness: 0.5,
    metalness: 0.08,
    transparent: true,
  });
  const materials = {
    aluminum,
    stageMetal,
    stageBody,
    floor,
    stageDark,
    ceramic,
    frame,
    housing,
    table,
    housingSeam,
    poles,
    dark,
    externalDark,
    gold,
    substrate,
    yig,
    black,
    rubber,
    cradle,
    retainer,
    readout,
    selection,
  };
  const cone = new ConeGeometry(0.029, 0.075, 12);
  const outline = new Shape();
  roundedProfile(
    outline,
    -D.frame.railWidth / 2,
    -D.frame.height / 2,
    D.frame.railWidth,
    D.frame.height,
    0.025,
  );
  const opening = new Path();
  roundedProfile(
    opening,
    -D.frame.openingWidth / 2,
    D.frame.openingBottom,
    D.frame.openingWidth,
    D.frame.openingHeight,
    D.frame.openingRadius,
  );
  const adjustment = new Path();
  roundedProfile(adjustment, -0.065, 1.3, 0.13, 1.05, 0.064);
  outline.holes.push(opening, adjustment);
  for (const x of [-0.68, 0.68])
    for (const y of [-2.94, 3.1]) {
      const boltHole = new Path();
      boltHole.absarc(x, y, 0.055, 0, Math.PI * 2, true);
      outline.holes.push(boltHole);
    }
  const sidePlate = new ExtrudeGeometry(outline, {
    depth: D.frame.depth,
    bevelEnabled: true,
    bevelThickness: 0.006,
    bevelSize: 0.006,
    bevelSegments: 2,
    curveSegments: 10,
  });
  sidePlate.translate(0, 0, -D.frame.depth / 2);
  const poleProfile = [
    new Vector2(0, -D.pole.length / 2),
    new Vector2(D.pole.radius - 0.016, -D.pole.length / 2),
    new Vector2(D.pole.radius, -D.pole.length / 2 + 0.016),
    new Vector2(D.pole.radius, D.pole.length / 2 - 0.016),
    new Vector2(D.pole.radius - 0.016, D.pole.length / 2),
    new Vector2(0, D.pole.length / 2),
  ];
  const smoothPole = new LatheGeometry(poleProfile, 72);
  const plateProfile = new Shape();
  roundedProfile(
    plateProfile,
    -D.positioning.width / 2,
    -D.positioning.depth / 2,
    D.positioning.width,
    D.positioning.depth,
    0.025,
  );
  for (const x of [-0.45, -0.15, 0.15, 0.45])
    for (const z of [-0.36, 0, 0.36]) {
      const bore = new Path();
      bore.absarc(x, z, 0.049, 0, Math.PI * 2, true);
      plateProfile.holes.push(bore);
    }
  const opticalPlate = new ExtrudeGeometry(plateProfile, {
    depth: D.positioning.plateThickness,
    bevelEnabled: true,
    bevelSize: 0.006,
    bevelThickness: 0.003,
    bevelSegments: 2,
    curveSegments: 8,
  });
  opticalPlate.translate(0, 0, -D.positioning.plateThickness / 2);
  opticalPlate.rotateX(-Math.PI / 2);
  const armProfile = new Shape();
  roundedProfile(
    armProfile,
    -D.holder.armWidth / 2,
    D.holder.tipZ,
    D.holder.armWidth,
    D.holder.endZ - D.holder.tipZ,
    0.008,
  );
  const sampleWindow = new Path();
  roundedProfile(
    sampleWindow,
    -D.holder.windowWidth / 2,
    D.holder.windowStartZ,
    D.holder.windowWidth,
    D.holder.windowEndZ - D.holder.windowStartZ,
    0.012,
  );
  const mountingHole = new Path();
  mountingHole.absarc(0, D.holder.throughHoleZ, 0.054, 0, Math.PI * 2, true);
  armProfile.holes.push(sampleWindow, mountingHole);
  const sampleArm = new ExtrudeGeometry(armProfile, {
    depth: D.holder.armThickness,
    bevelEnabled: false,
    curveSegments: 12,
  });
  sampleArm.translate(0, 0, -D.holder.armThickness / 2);
  sampleArm.rotateX(Math.PI / 2);
  // Open upper groove: the rod seats into the back adapter, with no solid cap.
  const groove = new Shape();
  const r = D.holder.grooveRadius;
  groove.moveTo(-0.17, -r);
  groove.lineTo(0.17, -r);
  groove.lineTo(0.17, 0.035);
  groove.lineTo(r, 0.035);
  groove.lineTo(r, 0);
  groove.absarc(0, 0, r, 0, Math.PI, true);
  groove.lineTo(-r, 0.035);
  groove.lineTo(-0.17, 0.035);
  groove.closePath();
  const sampleAdapter = new ExtrudeGeometry(groove, {
    depth: D.holder.adapterLength,
    bevelEnabled: false,
    curveSegments: 20,
  });
  sampleAdapter.translate(0, 0, -D.holder.adapterLength / 2);
  sampleAdapter.rotateZ(Math.PI);
  const printedCradle = new LatheGeometry(
    [
      new Vector2(C.innerRadius, C.bottomY),
      new Vector2(C.outerRadius, C.bottomY),
      new Vector2(C.outerRadius, C.topY - 0.018),
      new Vector2(C.outerRadius - 0.018, C.topY),
      new Vector2(0, C.topY),
      new Vector2(0, C.topY - C.roofThickness),
      new Vector2(C.innerRadius, C.topY - C.roofThickness),
      new Vector2(C.innerRadius, C.bottomY),
    ],
    96,
  );
  const carriageProfile = new Shape();
  roundedProfile(carriageProfile, -0.76, -0.28, 1.52, 0.56, 0.015);
  for (const x of [-0.56, -0.28, 0.28, 0.56])
    for (const y of [-0.15, 0.15]) {
      const hole = new Path();
      hole.absarc(x, y, 0.051, 0, Math.PI * 2, true);
      carriageProfile.holes.push(hole);
    }
  const actuatorCarriage = new ExtrudeGeometry(carriageProfile, {
    depth: 0.16,
    bevelEnabled: false,
    curveSegments: 10,
  });
  actuatorCarriage.translate(0, 0, -0.08);
  const geometry = {
    cone,
    box,
    cube,
    cylinder,
    bolt,
    sphere,
    torus,
    fieldRing,
    edge,
    hole,
    sidePlate,
    floorPlane: new PlaneGeometry(1, 1),
    smoothPole,
    opticalPlate,
    sampleArm,
    sampleAdapter,
    actuatorCarriage,
    printedCradle,
  };
  return {
    materials,
    geometry,
    dispose() {
      brushed.dispose();
      Object.values(materials).forEach((material) => material.dispose());
      Object.values(geometry).forEach((item) => item.dispose());
    },
  };
}
export type SceneResources = ReturnType<typeof createResources>;
