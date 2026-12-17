import {
  Mesh,
  OrthographicCamera,
  PlaneGeometry,
  Scene,
  ShaderMaterial,
  Vector2,
  WebGLRenderer,
} from "three";
import type { HoloRenderer } from "./holoInteraction";

// Holographic foil mathematics adapted from EverettFish/holo-card-studio (MIT).
// Copyright (c) 2026 Holo Card Studio contributors. See docs/third-party/.
const fragmentShader = `
precision highp float;
varying vec2 vUv;
uniform vec2 uView;
uniform vec2 uSize;
uniform float uTime;
float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){
  vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
    mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);
}
vec3 spectrum(float t){
  t=fract(t);
  vec3 pink=vec3(1.,.32,.62), gold=vec3(1.,.85,.32), blue=vec3(.22,.62,1.);
  if(t<.35)return mix(pink,gold,t/.35);
  if(t<.7)return mix(gold,blue,(t-.35)/.35);
  return mix(blue,vec3(.8,1.,.94),(t-.7)/.3);
}
float stars(vec2 p){
  vec2 cell=floor(p), f=fract(p), id=vec2(0);
  float a=10., b=10.;
  for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++){
    vec2 q=vec2(float(x),float(y));
    vec2 jitter=vec2(hash(cell+q),hash(cell+q+18.7));
    float d=length(q+jitter-f);
    if(d<a){b=a;a=d;id=cell+q;}else b=min(b,d);
  }
  float edge=1.-smoothstep(.006,.028,b-a);
  float twinkle=pow(.5+.5*sin(uTime*1.8+hash(id)*30.+uView.x*27.+uView.y*21.),6.);
  return edge*step(.93,hash(id+8.8))*twinkle;
}
void main(){
  vec2 uv=vUv, p=uv+uView*.24;
  p.x*=uSize.x/uSize.y;
  float wave=.5+.5*sin((p.x*.848-p.y*.530)*6.283*.85+7.*noise(p*1.5));
  vec3 foil=spectrum(wave*.8+noise(p*5.)*.12+uView.x*.25);
  float sweep=pow(max(0.,sin((uv.x*.83+uv.y*.35+uView.x*.7+uView.y*.4)*6.283)),12.);
  float grain=hash(floor(uv*uSize*1.2));
  float edge=smoothstep(.12,.5,abs(uv.x-.5));
  // Reduce the optical coating in the central portrait area; this is not a subject mask.
  float protection=mix(.48,1.,edge);
  float spark=stars(p*105.);
  float alpha=(.10+.28*sweep+.045*grain)*protection;
  gl_FragColor=vec4(mix(foil,vec3(.85,1.,1.),spark),alpha+spark*.42);
}
`;

/** One reusable, transparent coating. Portrait pixels and accessible text stay in HTML. */
export function createHoloRenderer(onLost: () => void): HoloRenderer {
  const renderer = new WebGLRenderer({
    alpha: true,
    antialias: false,
    powerPreference: "low-power",
  });
  renderer.setClearColor(0x000000, 0);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  const canvas = renderer.domElement;
  canvas.className = "member-holo__canvas";
  canvas.setAttribute("aria-hidden", "true");
  const geometry = new PlaneGeometry(2, 2);
  const uniforms = {
    uView: { value: new Vector2() },
    uSize: { value: new Vector2(1, 1) },
    uTime: { value: 0 },
  };
  const material = new ShaderMaterial({
    transparent: true,
    depthTest: false,
    depthWrite: false,
    uniforms,
    vertexShader:
      "varying vec2 vUv; void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}",
    fragmentShader,
  });
  const scene = new Scene();
  scene.add(new Mesh(geometry, material));
  const camera = new OrthographicCamera(-1, 1, 1, -1, 0, 1);
  let width = 0,
    height = 0;
  const lost = (event: Event) => {
    event.preventDefault();
    onLost();
  };
  canvas.addEventListener("webglcontextlost", lost);
  return {
    canvas,
    render(x, y, time, w, h) {
      if (width !== w || height !== h) {
        width = w;
        height = h;
        renderer.setSize(w, h, false);
        uniforms.uSize.value.set(w, h);
      }
      uniforms.uView.value.set(x, y);
      uniforms.uTime.value = time;
      renderer.render(scene, camera);
    },
    dispose() {
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.remove();
      geometry.dispose();
      material.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}
