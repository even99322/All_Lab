import { useEffect, useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import type { CpaResult } from "../../physics/models/cpa/model";
import { magnitude } from "../../physics/core/complex";
import { ScientificSceneCanvas } from "../scientific-lab/ScientificSceneCanvas";
type Props = {
  result: CpaResult;
  light: boolean;
  playing: boolean;
  active: boolean;
  cameraRevision: number;
  onFailure: () => void;
  fallback: React.ReactNode;
};
function Contents({
  result,
  light,
  playing,
  active,
}: Omit<Props, "onFailure" | "fallback">) {
  const { gl, invalidate } = useThree();
  const clock = useRef(0);
  useEffect(() => {
    gl.domElement.setAttribute("data-revision", String(result.configRevision));
    if (active) invalidate();
  }, [gl, result.configRevision, light, active, invalidate]);
  const resources = useMemo(
    () =>
      Array.from({ length: 5 }, (_, i) => {
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute(
          "position",
          new THREE.BufferAttribute(new Float32Array(129 * 3), 3),
        );
        const material = new THREE.LineBasicMaterial({
          color: i < 2 ? 0x70d9ce : i < 4 ? 0xefbe77 : 0xb8cff6,
          transparent: true,
          opacity: 1,
        });
        return new THREE.Line(geometry, material);
      }),
    [],
  );
  useEffect(
    () => () => {
      resources.forEach((x) => {
        x.geometry.dispose();
        x.material.dispose();
      });
      gl.domElement.setAttribute("data-owned-resources-disposed", "5");
    },
    [resources, gl],
  );
  // Visual time is intentionally slowed and independent of the monochromatic solution.
  useFrame((_, dt) => {
    if (playing) clock.current += Math.min(dt, 0.08) * 1.2;
    gl.domElement.setAttribute("data-visual-phase", clock.current.toFixed(6));
    const frequencyRatio = result.config.omega / result.config.omega0;
    const phase = clock.current * frequencyRatio;
    const waves = [
      ...result.incidentAmplitudes,
      ...result.outgoingAmplitudes,
      result.resonatorAmplitude,
    ];
    resources.forEach((line, i) => {
      const amp = waves[i]!,
        arr = line.geometry.attributes.position!.array as Float32Array;
      line.visible = magnitude(amp) !== 0;
      line.material.color.set(
        light
          ? i < 2
            ? "#227d78"
            : i < 4
              ? "#ad571c"
              : "#526a99"
          : i < 2
            ? "#70d9ce"
            : i < 4
              ? "#efbe77"
              : "#b8cff6",
      );
      const side = i === 0 || i === 2 ? -1 : 1;
      const direction = i < 2 ? -side : side;
      for (let k = 0; k <= 128; k++) {
        const f = k / 128,
          x = i === 4 ? -0.52 + f * 1.04 : side * (0.85 + f * 5);
        const spatial =
          i === 4 ? 0 : direction * (x - side * 0.85) * 2.5 * frequencyRatio;
        const theta = spatial - phase;
        const value = amp.re * Math.cos(theta) - amp.im * Math.sin(theta);
        arr[3 * k] = x;
        arr[3 * k + 1] = i === 4 ? 1 + value * 1100 : 0.3 + value * 0.65;
        arr[3 * k + 2] = i < 2 ? -0.62 : i < 4 ? 0.62 : 0;
      }
      line.geometry.attributes.position!.needsUpdate = true;
      line.geometry.computeBoundingSphere();
    });
    gl.domElement.setAttribute(
      "data-output-wave-count",
      String(resources.slice(2, 4).filter((x) => x.visible).length),
    );
  });
  return (
    <>
      <color attach="background" args={[light ? "#eee8dc" : "#091923"]} />
      <fog attach="fog" args={[light ? "#eee8dc" : "#091923", 22, 45]} />
      <mesh position={[0, -0.4, 0]}>
        <boxGeometry args={[12, 0.2, 2.5]} />
        <meshStandardMaterial
          color={light ? "#d5c7b0" : "#173849"}
          roughness={0.35}
          metalness={0.4}
        />
      </mesh>
      {[-0.88, 0.88].map((z) => (
        <mesh key={z} position={[0, -0.25, z]}>
          <boxGeometry args={[12, 0.07, 0.28]} />
          <meshStandardMaterial
            color={light ? "#a8874e" : "#b2b595"}
            metalness={0.7}
            roughness={0.28}
          />
        </mesh>
      ))}
      <mesh position={[0, -0.24, 0]}>
        <boxGeometry args={[12, 0.08, 0.12]} />
        <meshStandardMaterial
          color={light ? "#9c7944" : "#bfc8a5"}
          metalness={0.65}
          roughness={0.25}
        />
      </mesh>
      <mesh position={[0, 0.83, 0]}>
        <sphereGeometry args={[0.64, 40, 28]} />
        <meshPhysicalMaterial
          color={light ? "#6aaca5" : "#75d7ca"}
          transparent
          opacity={0.52}
          metalness={0.12}
          roughness={0.13}
          clearcoat={1}
          depthWrite={false}
        />
      </mesh>
      <mesh position={[0, 0.08, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.83, 0.023, 10, 72]} />
        <meshStandardMaterial
          color={light ? "#ad571c" : "#efbe77"}
          transparent
          opacity={result.absorbedPower / result.incidentPower}
          emissive={light ? "#ad571c" : "#efbe77"}
          emissiveIntensity={0.4}
        />
      </mesh>
      {[-6.1, 6.1].map((x) => (
        <mesh key={x} position={[x, -0.28, 0]} rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.18, 0.18, 0.4, 20]} />
          <meshStandardMaterial
            color={light ? "#8a867c" : "#7f99a4"}
            metalness={0.8}
            roughness={0.3}
          />
        </mesh>
      ))}
      {resources.map((line, i) => (
        <primitive key={i} object={line} dispose={null} />
      ))}
      {[-1, 1].map((side) => (
        <group key={side}>
          {[-0.62, 0.62].map((z, j) => (
            <mesh
              key={z}
              position={[side * 4.6, 0.14, z]}
              rotation={[0, 0, ((j === 0 ? side : -side) * Math.PI) / 2]}
              visible={
                magnitude(
                  (j === 0
                    ? result.incidentAmplitudes
                    : result.outgoingAmplitudes)[side === -1 ? 0 : 1],
                ) !== 0
              }
            >
              <coneGeometry args={[0.09, 0.27, 12]} />
              <meshBasicMaterial
                color={
                  j === 0
                    ? light
                      ? "#227d78"
                      : "#70d9ce"
                    : light
                      ? "#ad571c"
                      : "#efbe77"
                }
              />
            </mesh>
          ))}
        </group>
      ))}
      <gridHelper
        args={[
          24,
          24,
          light ? "#c7bbaa" : "#24404b",
          light ? "#dfd5c5" : "#142c38",
        ]}
        position={[0, -0.55, 0]}
      />
    </>
  );
}
export default function CpaScene(props: Props) {
  return (
    <ScientificSceneCanvas
      model={props.result.modelId}
      label="CPA conceptual3D waveguide"
      light={props.light}
      active={props.active}
      playing={props.playing}
      revision={props.result.configRevision}
      cameraRevision={props.cameraRevision}
      onFailure={props.onFailure}
      fallback={props.fallback}
    >
      <Contents {...props} />
    </ScientificSceneCanvas>
  );
}
