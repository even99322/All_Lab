import { pickPart } from "./events";
import type { RefObject } from "react";
import type { Group } from "three";
import { dimensions as D } from "../config/dimensions";
import { poleForSide } from "../config/poles";
import { Screw, type GeometryProps } from "./SupportFrame";

import { WaveguideCradle } from "./WaveguideCradle";

type MagnetProps = GeometryProps & {
  upperRef: RefObject<Group | null>;
  lowerRef: RefObject<Group | null>;
};
export function Electromagnet({
  resources,
  onSelect,
  upperRef,
  lowerRef,
}: MagnetProps) {
  return (
    <group onClick={pickPart("magnet", onSelect)}>
      {[-1, 1].map((side) => (
        <group
          key={side}
          ref={side === 1 ? upperRef : lowerRef}
          position={[0, poleForSide(side).housingY, 0]}
        >
          <mesh
            geometry={resources.geometry.box}
            material={resources.materials.housing}
            scale={[D.housing.width, D.housing.height, D.housing.depth]}
            castShadow
            receiveShadow
          />
          <group
            name={
              side === 1
                ? "upper-pole-DC-connection"
                : "lower-pole-DC-connection"
            }
            position={[0.72, 0.15, -D.housing.depth / 2 - 0.025]}
          >
            {[-1, 1].map((pin) => (
              <mesh
                key={pin}
                geometry={resources.geometry.cylinder}
                material={resources.materials.housingSeam}
                position={[pin * 0.115, 0, 0]}
                rotation={[Math.PI / 2, 0, 0]}
                scale={[0.057, 0.06, 0.057]}
              />
            ))}
          </group>
          {[-1, 1].map((x) => (
            <mesh
              key={x}
              geometry={resources.geometry.box}
              material={resources.materials.housing}
              position={[x * (D.housing.width / 2 + 0.12), 0, 0]}
              scale={[0.24, D.housing.height - 0.16, D.housing.depth - 0.05]}
              castShadow
            />
          ))}
          {[-1, 1].map((x) => (
            <mesh
              key={"seam-" + x}
              geometry={resources.geometry.cube}
              material={resources.materials.housingSeam}
              position={[
                x * (D.housing.width / 2 - 0.14),
                0,
                D.housing.depth / 2 + 0.001,
              ]}
              scale={[0.008, D.housing.height - 0.04, 0.004]}
            />
          ))}
          <mesh
            geometry={resources.geometry.cube}
            material={resources.materials.housingSeam}
            position={[
              0,
              D.housing.height / 2 - 0.13,
              D.housing.depth / 2 + 0.001,
            ]}
            scale={[D.housing.width - 0.3, 0.007, 0.004]}
          />
          {[-1, 1].map((x) =>
            [-1, 1].map((y) => (
              <Screw
                key={x + ":" + y}
                resources={resources}
                position={[
                  x * (D.housing.width / 2 - 0.2),
                  y * (D.housing.height / 2 - 0.18),
                  D.housing.depth / 2 + 0.018,
                ]}
                scale={0.049}
              />
            )),
          )}
          {[-1, 1].map((x) =>
            [-1, 1].map((y) => (
              <mesh
                key={"washer-" + x + y}
                geometry={resources.geometry.torus}
                material={resources.materials.housing}
                position={[
                  x * (D.housing.width / 2 - 0.2),
                  y * (D.housing.height / 2 - 0.18),
                  D.housing.depth / 2 + 0.04,
                ]}
                scale={0.064}
              />
            )),
          )}
          <mesh
            geometry={resources.geometry.cylinder}
            material={resources.materials.housing}
            position={[0, -side * (D.housing.height / 2 - 0.05), 0]}
            scale={[0.59, 0.11, 0.59]}
            castShadow
          />
        </group>
      ))}
    </group>
  );
}
export function PoleTips({
  resources,
  onSelect,
  upperRef,
  lowerRef,
}: MagnetProps) {
  return (
    <group>
      {[-1, 1].map((side) => (
        <group
          key={side}
          ref={side === 1 ? upperRef : lowerRef}
          position={[0, poleForSide(side).centerY, 0]}
          onClick={pickPart(side === 1 ? "upperPole" : "lowerPole", onSelect)}
        >
          {side === -1 && (
            <WaveguideCradle resources={resources} onSelect={onSelect} />
          )}
          <mesh
            name={side === 1 ? "upper-smooth-pole" : "lower-smooth-pole"}
            geometry={resources.geometry.smoothPole}
            material={resources.materials.poles}
            scale={[1, poleForSide(side).scaleY, 1]}
            castShadow
            receiveShadow
          />
        </group>
      ))}
    </group>
  );
}
