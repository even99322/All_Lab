import * as THREE from "three";

/**
 * Glowing particle field behind the home page. One set of particles morphs
 * through six shapes as the reader scrolls:
 *
 * 0 YIG sphere — spins (gold arrows) precess around the bias field and the
 *   phase travels round the sphere: a magnon, drawn as an illustration.
 * 1 microwave — a travelling wave sheet.
 * 2 coupled modes — two rings that drift together and apart while energy
 *   flows between them (mode hybridisation, illustrative).
 * 3 ring — a light ring that opens the apparatus view.
 * 4 drift — a calm star field behind the learning resources.
 * 5 orbit — particles circling the call-to-action button.
 *
 * Plain three.js (no React); the home page hook drives it every frame.
 */
export type FieldFrame = {
  stage: number; // 0..5, fractional while morphing
  time: number; // seconds
  ring: { x: number; y: number; r: number }; // world units
  orbit: { x: number; y: number; r: number };
  pointer: { x: number; y: number } | null; // world units
  tilt: { x: number; y: number }; // -0.5..0.5 from the pointer
  fade: number; // 0..1 global opacity
};

const SHAPES = 6;
/** Overall particle strength: kept faint so the text stays the focus. */
const FIELD_OPACITY = 0.5;
/** How strongly the pointer stirs the particles (0.2 = a fifth of before). */
const POINTER_STRENGTH = 0.2;
const VERT = /* glsl */ `
  attribute float aSize; attribute float aPhase; attribute float aRole; attribute vec3 color;
  uniform float uTime; uniform float uScale; uniform float uSpin; uniform float uLight;
  varying vec3 vColor; varying float vAlpha; varying float vStar;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vec3 wp = (modelMatrix * vec4(position, 1.0)).xyz;
    float tw = 0.6 + 0.4 * sin(uTime * (1.1 + aPhase * 2.2) + aPhase * 40.0);
    vStar = step(2.6, aSize);
    vec3 c = mix(color, vec3(0.73, 0.65, 1.0), smoothstep(-1.0, 8.0, wp.x) * 0.5);
    c = mix(c, vec3(1.0, 0.53, 0.72), smoothstep(1.5, 5.0, wp.y) * 0.35);
    c = mix(c, vec3(1.0, 0.83, 0.45), aRole * uSpin * 0.85);
    // light theme: inks matched to the site's paper theme — navy and slate
    // with rust and ochre warmth; spins in copper so they stand apart
    vec3 navy = vec3(0.12, 0.22, 0.36);
    vec3 slate = vec3(0.27, 0.43, 0.5);
    vec3 rust = vec3(0.6, 0.33, 0.17);
    vec3 ochre = vec3(0.76, 0.55, 0.25);
    vec3 ink = mix(navy, slate, aPhase);
    ink = mix(ink, rust, smoothstep(0.0, 8.0, wp.x) * 0.55);
    ink = mix(ink, ochre, smoothstep(2.0, 5.5, wp.y) * 0.35);
    ink = mix(ink, rust, step(0.9, aPhase) * 0.8);
    ink = mix(ink, vec3(0.62, 0.3, 0.1), aRole * uSpin * 0.95);
    vColor = mix(c, ink, uLight);
    vAlpha = (vStar > 0.5 ? 0.75 + 0.25 * tw : tw) * smoothstep(-28.0, -5.0, mv.z);
    gl_PointSize = aSize * uScale * (0.85 + 0.3 * tw) / -mv.z;
    gl_Position = projectionMatrix * mv;
  }`;
const FRAG = /* glsl */ `
  uniform float uOpacity; uniform float uSoft; uniform float uLight;
  varying vec3 vColor; varying float vAlpha; varying float vStar;
  void main() {
    vec2 uv = gl_PointCoord - 0.5;
    float d = length(uv);
    if (d > 0.5) discard;
    float core = exp(-d * d * 110.0);
    float halo = exp(-d * d * 16.0) * 0.5;
    float rays = vStar * (exp(-abs(uv.x) * 70.0) * exp(-abs(uv.y) * 4.5) + exp(-abs(uv.y) * 70.0) * exp(-abs(uv.x) * 4.5));
    float a = mix(core * 1.3 + halo + rays * 0.9, exp(-d * d * 9.0) * 0.6, uSoft);
    vec3 c = mix(vColor, vec3(1.0), clamp(core * 0.75 + rays * 0.5, 0.0, 1.0) * (1.0 - uSoft));
    float al = mix(core * 1.4 + halo * 0.95 + rays * 0.8, exp(-d * d * 9.0) * 0.5, uSoft);
    gl_FragColor = vec4(mix(c, vColor, uLight), mix(a, al, uLight) * vAlpha * uOpacity);
  }`;

const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const smooth = (t: number) => t * t * (3 - 2 * t);

export function canUseWebGL() {
  if (typeof window === "undefined" || !("WebGLRenderingContext" in window))
    return false;
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") ?? c.getContext("webgl"));
  } catch {
    return false;
  }
}

export class ParticleField {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(50, 1, 0.1, 100);
  private geo = new THREE.BufferGeometry();
  private nebGeo = new THREE.BufferGeometry();
  private mat: THREE.ShaderMaterial;
  private nebMat: THREE.ShaderMaterial;
  private pts: THREE.Points;
  private neb: THREE.Points;
  private pos: Float32Array;
  private seed: Float32Array;
  private n: number;
  private narrow = false;
  private out = new THREE.Vector3();
  private a = new THREE.Vector3();
  private inv = new THREE.Matrix4();
  private local = new THREE.Vector3();
  private nebBase = 0.09;
  /** pointer position in the field, following the real one slowly (a glide) */
  private glide: { x: number; y: number } | null = null;
  /** world units per CSS pixel on the z = 0 plane */
  unit = 0.01;

  constructor(canvas: HTMLCanvasElement, count: number) {
    this.n = count;
    this.renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: false,
      powerPreference: "high-performance",
    });
    this.renderer.setClearColor(0x000000, 0);
    this.camera.position.set(0, 0, 10);
    const n = count;
    this.pos = new Float32Array(n * 3);
    this.seed = new Float32Array(n * 4);
    const col = new Float32Array(n * 3),
      size = new Float32Array(n),
      phase = new Float32Array(n),
      role = new Float32Array(n);
    const teal = new THREE.Color("#75d6c2"),
      sky = new THREE.Color("#8fc7ff"),
      white = new THREE.Color("#ffffff");
    const pink = new THREE.Color("#ff86b4"),
      gold = new THREE.Color("#ffd98a"),
      lav = new THREE.Color("#b9a6ff");
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < 4; j++) this.seed[i * 4 + j] = Math.random();
      const r = this.seed[i * 4 + 3]!,
        q = Math.random();
      const star = q < 0.03,
        mid = q < 0.12;
      const c = star
        ? r < 0.5
          ? gold
          : white
        : r < 0.06
          ? pink
          : r < 0.14
            ? lav
            : teal
                .clone()
                .lerp(r < 0.55 ? sky : white, this.seed[i * 4 + 2]! * 0.75);
      col.set([c.r, c.g, c.b], i * 3);
      size[i] = star
        ? 3 + Math.random() * 1.4
        : mid
          ? 1.8 + Math.random() * 0.6
          : 0.7 + Math.random() * 0.9;
      phase[i] = Math.random();
      const s0 = this.seed[i * 4]!;
      role[i] = s0 >= 0.32 && s0 < 0.8 ? 1 : 0;
      this.pos.set(
        [
          (Math.random() - 0.5) * 24,
          (Math.random() - 0.5) * 14,
          (Math.random() - 0.5) * 6,
        ],
        i * 3,
      );
    }
    this.geo.setAttribute("position", new THREE.BufferAttribute(this.pos, 3));
    this.geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    this.geo.setAttribute("aSize", new THREE.BufferAttribute(size, 1));
    this.geo.setAttribute("aPhase", new THREE.BufferAttribute(phase, 1));
    this.geo.setAttribute("aRole", new THREE.BufferAttribute(role, 1));
    const mk = (soft: number, opacity: number) =>
      new THREE.ShaderMaterial({
        vertexShader: VERT,
        fragmentShader: FRAG,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uScale: { value: 1 },
          uOpacity: { value: opacity },
          uSoft: { value: soft },
          uSpin: { value: 0 },
          uLight: { value: 0 },
        },
      });
    this.mat = mk(0, 1);
    this.pts = new THREE.Points(this.geo, this.mat);

    const nb = 70,
      nPos = new Float32Array(nb * 3),
      nCol = new Float32Array(nb * 3),
      nSize = new Float32Array(nb),
      nPh = new Float32Array(nb);
    const palette = [teal, lav, sky, pink];
    for (let i = 0; i < nb; i++) {
      nPos.set(
        [
          (Math.random() - 0.5) * 22,
          (Math.random() - 0.5) * 12,
          -2 - Math.random() * 5,
        ],
        i * 3,
      );
      const c = palette[i % 4]!;
      nCol.set([c.r, c.g, c.b], i * 3);
      nSize[i] = 40 + Math.random() * 60;
      nPh[i] = Math.random();
    }
    this.nebGeo.setAttribute("position", new THREE.BufferAttribute(nPos, 3));
    this.nebGeo.setAttribute("color", new THREE.BufferAttribute(nCol, 3));
    this.nebGeo.setAttribute("aSize", new THREE.BufferAttribute(nSize, 1));
    this.nebGeo.setAttribute("aPhase", new THREE.BufferAttribute(nPh, 1));
    this.nebGeo.setAttribute(
      "aRole",
      new THREE.BufferAttribute(new Float32Array(nb), 1),
    );
    this.nebMat = mk(1, 0.09);
    this.neb = new THREE.Points(this.nebGeo, this.nebMat);
    this.scene.add(this.neb, this.pts);
  }

  resize(width: number, height: number, dpr: number) {
    this.narrow = width < 700;
    this.renderer.setPixelRatio(Math.min(dpr, this.narrow ? 1.5 : 2));
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / Math.max(1, height);
    this.camera.position.z = this.narrow ? 15 : 10;
    this.camera.updateProjectionMatrix();
    const tan = Math.tan((this.camera.fov * Math.PI) / 360);
    this.unit = (2 * tan * this.camera.position.z) / Math.max(1, height);
    const scale = ((height * this.renderer.getPixelRatio()) / (2 * tan)) * 0.05;
    this.mat.uniforms.uScale!.value = scale;
    this.nebMat.uniforms.uScale!.value = scale;
  }

  private fib(i: number, total: number, r: number) {
    const y = 1 - (2 * (i + 0.5)) / total,
      rr = Math.sqrt(1 - y * y),
      a = i * 2.39996;
    return this.out.set(Math.cos(a) * rr * r, y * r, Math.sin(a) * rr * r);
  }

  private shape(
    index: number,
    i: number,
    t: number,
    s: number[],
    f: FieldFrame,
  ) {
    const out = this.out;
    switch (index) {
      case 0: {
        const R = 2.25;
        if (s[0]! < 0.32) {
          this.fib(i, this.n, R);
          const az = Math.atan2(out.z, out.x),
            lat = Math.asin(out.y / R);
          return out.multiplyScalar(
            1 + 0.04 * Math.sin(5 * az - 2.2 * t) * Math.cos(lat),
          );
        }
        if (s[0]! < 0.8) {
          const n = 42,
            k = Math.floor(s[1]! * n),
            y = 1 - (2 * (k + 0.5)) / n,
            rr = Math.sqrt(1 - y * y),
            a = k * 2.39996;
          const px = Math.cos(a) * rr * R,
            py = y * R,
            pz = Math.sin(a) * rr * R;
          const ph = 2.4 * t - 3 * Math.atan2(pz, px) - 1.5 * y,
            cone = 0.5,
            L = 0.15 + 1.05 * s[2]!;
          return out.set(
            px + Math.sin(cone) * Math.cos(ph) * L,
            py + Math.cos(cone) * L,
            pz + Math.sin(cone) * Math.sin(ph) * L,
          );
        }
        if (s[0]! < 0.93 && !this.narrow) {
          // desktop: the sphere sits behind the centred title, so these
          // particles become microwave streams down both sides of the screen
          const lane = Math.floor(s[1]! * 6),
            side = lane < 3 ? -1 : 1,
            x0 = side * (3.75 + (lane % 3) * 0.5);
          const u = (s[2]! + t * (0.05 + (lane % 3) * 0.012)) % 1,
            yy = (u - 0.5) * 8;
          return out.set(
            x0 + 0.28 * Math.sin(yy * 1.3 - t * 1.6 + lane),
            yy,
            (s[3]! - 0.5) * 0.6 - 0.8,
          );
        }
        if (s[0]! >= 0.93 && !this.narrow) {
          // desktop: drifting dust that fills the outer margins
          const side = s[1]! < 0.5 ? -1 : 1;
          return out.set(
            side * (3.6 + s[2]! * 2.6) + Math.sin(t * 0.25 + s[3]! * 17) * 0.15,
            (((s[3]! * 7.3 + t * 0.03) % 1) - 0.5) * 7.6,
            (s[1]! - 0.5) * 2,
          );
        }
        if (s[0]! < 0.93) {
          const lane = Math.floor(s[1]! * 4),
            side = lane < 2 ? -1 : 1,
            x0 = side * (lane % 2 ? 3.9 : 3.2);
          const u = (s[2]! + t * 0.07) % 1,
            yy = (u - 0.5) * 7.5;
          return out.set(
            x0 - side * 0.35 * Math.cos((yy / 7.5) * Math.PI),
            yy,
            (s[3]! - 0.5) * 0.5,
          );
        }
        const a = s[1]! * Math.PI * 2,
          r = R * (1.25 + s[2]! * 0.5);
        return out.set(Math.cos(a) * r, (s[3]! - 0.5) * 2.4, Math.sin(a) * r);
      }
      case 1: {
        const x = (s[0]! - 0.5) * 16,
          z = (s[1]! - 0.5) * 5.5;
        return out.set(
          x,
          Math.sin(x * 1.05 - t * 2.4) * 1.1 * Math.cos(z * 0.45) +
            Math.sin(x * 0.35 + t) * 0.25,
          z,
        );
      }
      case 2: {
        const d = 1.55 * (0.55 + 0.45 * Math.cos(t * 0.55)),
          R = 1.85 + (s[2]! - 0.5) * 0.22;
        if (s[0]! < 0.44) {
          const a = s[1]! * 6.2832 + t * 0.45;
          return out.set(
            -d + Math.cos(a) * R,
            Math.sin(a) * R,
            (s[3]! - 0.5) * 0.3,
          );
        }
        if (s[0]! < 0.88) {
          const a = s[1]! * 6.2832 - t * 0.45;
          return out.set(
            d + Math.cos(a) * R,
            Math.sin(a) * R,
            (s[3]! - 0.5) * 0.3,
          );
        }
        const u = (s[1]! + t * 0.3) % 1;
        return out.set(
          -d + 2 * d * u,
          Math.sin(u * Math.PI) * 1.1 * (s[2]! > 0.5 ? 1 : -1),
          (s[3]! - 0.5) * 0.4,
        );
      }
      case 3: {
        const a = s[1]! * Math.PI * 2 + t * (0.15 + s[2]! * 0.2),
          w = (s[0]! - 0.5) * (0.25 + s[3]! * 0.5);
        const r = f.ring.r + w * (s[0]! < 0.2 ? 3 : 1);
        return out.set(
          f.ring.x + Math.cos(a) * r,
          f.ring.y + Math.sin(a) * r,
          (s[2]! - 0.5) * 0.4,
        );
      }
      case 4:
        return out.set(
          (s[0]! - 0.5) * 22 + Math.sin(t * 0.2 + s[2]! * 9) * 0.4,
          (s[1]! - 0.5) * 13 + Math.cos(t * 0.17 + s[3]! * 9) * 0.4,
          (s[2]! - 0.5) * 6,
        );
      default: {
        if (s[0]! < 0.25)
          return out.set(
            (s[1]! - 0.5) * 22,
            (s[2]! - 0.5) * 13,
            (s[3]! - 0.5) * 6,
          );
        const a = s[1]! * Math.PI * 2 + t * (0.5 + s[3]! * 0.6);
        const r =
          f.orbit.r * (1 + (s[2]! - 0.5) * 0.45 + (s[0]! < 0.5 ? 0.5 : 0));
        return out.set(
          f.orbit.x + Math.cos(a) * r * 1.5,
          f.orbit.y + Math.sin(a) * r * 0.75,
          Math.sin(a) * 0.6,
        );
      }
    }
  }

  /** Move every particle one step toward the current shape and draw. */
  frame(f: FieldFrame, ease: number) {
    const idx = Math.min(SHAPES - 2, Math.max(0, Math.floor(f.stage)));
    const k = clamp(f.stage - idx);
    const wide = !this.narrow;
    //              yig  wave  modes ring drift orbit
    // desktop: the sphere is centred behind the hero title and drawn larger
    const offX = wide ? [0, 0, 2.6, 0, 0, 0] : [0, 0, 0, 0, 0, 0];
    const offY = wide ? [-0.6, 0, 0, 0, 0, 0] : [1.6, 1.6, 1.6, 0, 0, 0];
    const scl = wide ? [1.3, 1, 1, 1, 1, 1] : [0.85, 0.85, 0.85, 1, 1, 1];
    const rot = [1, 1, 1, 0, 0.2, 0];
    const lerp = (arr: number[]) => arr[idx]! + (arr[idx + 1]! - arr[idx]!) * k;
    const pts = this.pts;
    pts.position.set(lerp(offX), lerp(offY), 0);
    pts.scale.setScalar(lerp(scl));
    const r = lerp(rot);
    pts.rotation.set(
      -f.tilt.y * 0.3 * r * POINTER_STRENGTH,
      (Math.sin(f.time * 0.15) * 0.5 + f.tilt.x * 0.4 * POINTER_STRENGTH) * r,
      0,
    );
    pts.updateMatrixWorld();
    this.mat.uniforms.uTime!.value = f.time;
    // on phones the research list sits over the coupled rings: dim them there
    // on desktop the hero title sits over the sphere: soften it slightly
    const dim = this.narrow
      ? lerp([1, 1, 0.4, 1, 1, 1])
      : lerp([0.8, 1, 1, 1, 1, 1]);
    this.mat.uniforms.uOpacity!.value = f.fade * dim * FIELD_OPACITY;
    this.mat.uniforms.uSpin!.value = idx === 0 ? 1 - smooth(k) : 0;
    this.nebMat.uniforms.uTime!.value = f.time * 0.3;
    this.nebMat.uniforms.uOpacity!.value =
      this.nebBase * f.fade * FIELD_OPACITY;
    this.neb.rotation.z = f.time * 0.01;
    this.neb.position.set(
      -f.tilt.x * 0.6 * POINTER_STRENGTH,
      f.tilt.y * 0.4 * POINTER_STRENGTH,
      0,
    );

    // the disturbance trails the pointer like a finger sliding over water
    const target = f.pointer;
    if (!target) this.glide = null;
    else if (!this.glide) this.glide = { ...target };
    else {
      this.glide.x += (target.x - this.glide.x) * 0.06;
      this.glide.y += (target.y - this.glide.y) * 0.06;
    }
    const p = this.glide;
    if (p)
      this.local
        .set(p.x, p.y, 0)
        .applyMatrix4(this.inv.copy(pts.matrixWorld).invert());
    const s = [0, 0, 0, 0];
    const { pos, seed, a, n } = this;
    const t = f.time;
    for (let i = 0; i < n; i++) {
      s[0] = seed[i * 4]!;
      s[1] = seed[i * 4 + 1]!;
      s[2] = seed[i * 4 + 2]!;
      s[3] = seed[i * 4 + 3]!;
      a.copy(this.shape(idx, i, t, s, f));
      a.lerp(this.shape(idx + 1, i, t, s, f), clamp(k * 1.25 - s[3] * 0.25));
      a.x += Math.sin(t * 0.9 + s[1] * 31) * 0.03;
      a.y += Math.cos(t * 0.8 + s[2] * 29) * 0.03;
      if (p) {
        const dx = a.x - this.local.x,
          dy = a.y - this.local.y,
          d2 = dx * dx + dy * dy;
        if (d2 < 4) {
          // soft bulge plus a slow ripple: a gentle wake, not a shove
          const d = Math.sqrt(d2 + 0.05);
          // smooth falloff (zero at the edge, no hard rim), a fifth of the old push
          const fall = ((4 - d2) / 4) ** 2;
          const push = (fall * 1.5 * POINTER_STRENGTH) / d;
          a.x += dx * push;
          a.y += dy * push;
          a.z +=
            (fall * 0.3 + Math.sin(d * 5 - t * 2.4) * fall * 0.35) *
            POINTER_STRENGTH;
        }
      }
      const j = i * 3;
      pos[j] = pos[j]! + (a.x - pos[j]!) * ease;
      pos[j + 1] = pos[j + 1]! + (a.y - pos[j + 1]!) * ease;
      pos[j + 2] = pos[j + 2]! + (a.z - pos[j + 2]!) * ease;
    }
    this.geo.attributes.position!.needsUpdate = true;
    this.renderer.render(this.scene, this.camera);
  }

  /** Switch between glowing (dark theme) and ink (light theme) particles. */
  setLight(light: boolean) {
    for (const m of [this.mat, this.nebMat]) {
      m.uniforms.uLight!.value = light ? 1 : 0;
      m.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending;
      m.needsUpdate = true;
    }
    this.nebBase = light ? 0.05 : 0.09;
  }

  dispose() {
    this.geo.dispose();
    this.nebGeo.dispose();
    this.mat.dispose();
    this.nebMat.dispose();
    this.renderer.dispose();
  }
}
