import { useEffect, useMemo } from "react";
import type { RefObject } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { MeshBasicMaterial, SRGBColorSpace, TextureLoader } from "three";
import {
  instruments as I,
  instrumentOverviewOpacity,
} from "../config/instruments";
import type { SceneRuntime } from "../config/stages";
import type { SceneResources } from "../resources";

/** Each monitor displays the complete, unmodified screenshot supplied by the user. */
export function ComputerStation({
  resources: r,
  runtime,
}: {
  resources: SceneResources;
  runtime: RefObject<SceneRuntime>;
}) {
  const { invalidate } = useThree();
  const screens = useMemo(
    () =>
      [0, 1].map((index) => {
        const texture = new TextureLoader().load(
          "/instruments/code-generator-screen-" + (index + 1) + ".png",
          () => invalidate(),
        );
        texture.colorSpace = SRGBColorSpace;
        const material = new MeshBasicMaterial({
          map: texture,
          toneMapped: false,
          transparent: true,
        });
        return { texture, material };
      }),
    [invalidate],
  );
  useEffect(
    () => () =>
      screens.forEach(({ texture, material }) => {
        texture.dispose();
        material.dispose();
      }),
    [screens],
  );
  useFrame(() =>
    screens.forEach(({ material }) => {
      material.opacity = instrumentOverviewOpacity(runtime.current.progress);
    }),
  );
  const box = (
    key: string,
    position: [number, number, number],
    scale: [number, number, number],
    metal = false,
  ) => (
    <mesh
      key={key}
      geometry={r.geometry.box}
      material={metal ? r.materials.frame : r.materials.externalDark}
      position={position}
      scale={scale}
      castShadow
    />
  );
  const deskY = -1.1,
    bottom = (I.floorY - 0.8) / 1.55;
  return (
    <group name="code-generator-computer" scale={1.55}>
      {box("desk", [0, deskY, 0], [5.9, 0.18, 2.7], true)}
      {[-1, 1].flatMap((x) =>
        [-1, 1].map((z) =>
          box(
            `leg-${x}-${z}`,
            [x * 2.65, (deskY + bottom) / 2, z * 1.1],
            [0.2, deskY - bottom, 0.2],
            true,
          ),
        ),
      )}
      {[-1, 1].map((side) => (
        <group key={"desk-brace-" + side}>
          {box(
            "side-apron",
            [side * 2.65, deskY - 0.18, 0],
            [0.2, 0.2, 2.4],
            true,
          )}
          {box(
            "side-lower-brace",
            [side * 2.65, bottom + 0.5, 0],
            [0.18, 0.18, 2.4],
            true,
          )}
        </group>
      ))}
      {box("rear-apron", [0, deskY - 0.18, -1.1], [5.5, 0.2, 0.2], true)}
      {box(
        "rear-lower-brace",
        [0, bottom + 0.5, -1.1],
        [5.5, 0.18, 0.18],
        true,
      )}
      {[-1, 1].map((side, index) => (
        <group
          key={side}
          position={[side * 1.43, 0.2, -0.2]}
          rotation={[0, side * -0.08, 0]}
        >
          {box("monitor", [0, 0, 0], [2.75, 1.6, 0.1])}
          <mesh
            geometry={r.geometry.floorPlane}
            material={screens[index]!.material}
            position={[0, 0, 0.056]}
            scale={[2.62, 1.47, 1]}
          />
          {box("stem", [0, -0.98, -0.06], [0.1, 0.36, 0.1])}
          {box("base", [0, -1.18, 0], [0.64, 0.055, 0.43])}
        </group>
      ))}
      {box("keyboard", [-0.3, -1.0, 0.76], [1.65, 0.055, 0.5])}
      {box("mouse", [1.0, -1.0, 0.78], [0.18, 0.065, 0.25])}
      {box("tower", [1.1, -2.06, -0.2], [0.6, 1.55, 1.1])}
    </group>
  );
}
