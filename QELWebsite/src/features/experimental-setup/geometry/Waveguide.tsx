import { pickPart } from "./events";
import { useMemo, useEffect } from "react";
import { TubeGeometry } from "three";
import {
  dimensions as D,
  groundOffset,
  groundWidth,
  yigCenterY,
} from "../config/dimensions";
import { microwaveCableCurve } from "../config/transmission";
import { type GeometryProps } from "./SupportFrame";

export function Waveguide({ resources, onSelect }: GeometryProps) {
  const board = D.waveguide;
  const conductorY =
    board.y + board.substrateThickness / 2 + board.conductorThickness / 2;
  return (
    <group onClick={pickPart("waveguide", onSelect)}>
      <mesh
        name="waveguide-board"
        geometry={resources.geometry.box}
        material={resources.materials.substrate}
        position={[0, board.y, board.z]}
        scale={[board.length, board.substrateThickness, board.depth]}
        castShadow
        receiveShadow
      />
      <mesh
        geometry={resources.geometry.cube}
        material={resources.materials.gold}
        position={[0, conductorY, board.z]}
        scale={[board.length, board.conductorThickness, board.centerWidth]}
        receiveShadow
      />
      {[-1, 1].map((side) => (
        <mesh
          key={side}
          geometry={resources.geometry.cube}
          material={resources.materials.gold}
          position={[0, conductorY, board.z + side * groundOffset]}
          scale={[board.length, board.conductorThickness, groundWidth]}
          receiveShadow
        />
      ))}
      {[-1, 1].map((side) => (
        <group
          key={side}
          position={[side * (board.length / 2 + 0.15), board.y, board.z]}
        >
          <mesh
            geometry={resources.geometry.cylinder}
            material={resources.materials.aluminum}
            rotation={[0, 0, Math.PI / 2]}
            scale={[0.11, 0.3, 0.11]}
            castShadow
          />
          {[-0.1, 0.1].map((x) => (
            <mesh
              key={x}
              geometry={resources.geometry.bolt}
              material={resources.materials.aluminum}
              rotation={[0, 0, Math.PI / 2]}
              position={[x, 0, 0]}
              scale={[0.14, 0.07, 0.14]}
            />
          ))}
          <mesh
            geometry={resources.geometry.cylinder}
            material={resources.materials.gold}
            rotation={[0, 0, Math.PI / 2]}
            position={[side * 0.17, 0, 0]}
            scale={[0.078, 0.075, 0.078]}
          />
        </group>
      ))}
    </group>
  );
}
export function YIGSphere({ resources, onSelect }: GeometryProps) {
  return (
    <group>
      {D.yig.positionsX.map((x, index) => (
        <group key={x} position={[x, yigCenterY, D.yig.z]}>
          <mesh
            name={"YIG-" + (index + 1)}
            geometry={resources.geometry.sphere}
            material={resources.materials.yig}
            scale={D.yig.radius}
            onClick={pickPart("yig", onSelect)}
            castShadow
            receiveShadow
          />
        </group>
      ))}
    </group>
  );
}
export function Cables({ resources }: Pick<GeometryProps, "resources">) {
  const curves = useMemo(
    () =>
      ([-1, 1] as const).map(
        (side) =>
          new TubeGeometry(microwaveCableCurve(side), 48, 0.05, 8, false),
      ),
    [],
  );
  useEffect(() => () => curves.forEach((curve) => curve.dispose()), [curves]);
  return (
    <group name="microwave-cables">
      {curves.map((geometry, index) => (
        <mesh
          key={index}
          name={index === 0 ? "microwave-cable-left" : "microwave-cable-right"}
          geometry={geometry}
          material={resources.materials.rubber}
          castShadow
        />
      ))}
    </group>
  );
}
