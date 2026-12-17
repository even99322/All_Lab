import { useLayoutEffect, useRef } from "react";
import { InstancedMesh, Matrix4 } from "three";
import { pickPart } from "./events";
import {
  dimensions as D,
  framePlateRotation,
  type PartId,
} from "../config/dimensions";
import type { SceneResources } from "../resources";

export type GeometryProps = {
  resources: SceneResources;
  onSelect: (part: PartId) => void;
};
export function Screw({
  resources,
  position,
  scale = 0.055,
}: {
  resources: SceneResources;
  position: [number, number, number];
  scale?: number;
}) {
  return (
    <mesh
      geometry={resources.geometry.bolt}
      material={resources.materials.dark}
      position={position}
      rotation={[Math.PI / 2, 0, 0]}
      scale={[scale, 0.035, scale]}
      castShadow
    />
  );
}
export function OpticalTable({ resources, onSelect }: GeometryProps) {
  const holes = useRef<InstancedMesh>(null);
  const rows = 13,
    columns = 21,
    count = rows * columns;
  useLayoutEffect(() => {
    if (!holes.current) return;
    const matrix = new Matrix4();
    for (let row = 0; row < rows; row++)
      for (let col = 0; col < columns; col++) {
        matrix.makeTranslation(
          (col - (columns - 1) / 2) * 0.36,
          D.table.y + D.table.height / 2 + 0.004,
          (row - (rows - 1) / 2) * 0.38,
        );
        holes.current.setMatrixAt(row * columns + col, matrix);
      }
    holes.current.instanceMatrix.needsUpdate = true;
  }, []);
  return (
    <group>
      <mesh
        geometry={resources.geometry.box}
        material={resources.materials.table}
        position={[0, D.table.y, 0]}
        scale={[D.table.width, D.table.height, D.table.depth]}
        onClick={pickPart("frame", onSelect)}
        receiveShadow
      />
      <instancedMesh
        ref={holes}
        args={[resources.geometry.hole, resources.materials.black, count]}
        frustumCulled={false}
      />
      {[-1, 1].map((side) => (
        <mesh
          key={side}
          geometry={resources.geometry.box}
          material={resources.materials.frame}
          position={[(side * D.table.width) / 2, D.table.y - 0.04, 0]}
          scale={[0.05, 0.2, D.table.depth - 0.05]}
        />
      ))}
    </group>
  );
}
export function SupportFrame({ resources, onSelect }: GeometryProps) {
  return (
    <group name="support-frame" onClick={pickPart("frame", onSelect)}>
      {[-1, 1].map((side) => (
        <group key={side}>
          <mesh
            geometry={resources.geometry.sidePlate}
            material={resources.materials.frame}
            rotation={framePlateRotation}
            position={[
              (side * D.frame.spacing) / 2,
              D.frame.centerY,
              D.frame.z,
            ]}
            castShadow
            receiveShadow
          />
          <mesh
            geometry={resources.geometry.box}
            material={resources.materials.frame}
            position={[(side * D.frame.spacing) / 2, D.frame.footY, D.frame.z]}
            scale={[1.05, 0.25, 1.18]}
            castShadow
          />
          {[1.82, -2.95].map((y) => (
            <group
              key={y}
              position={[
                (side * D.frame.spacing) / 2 +
                  side * (D.frame.depth / 2 + 0.02),
                y,
                D.frame.z,
              ]}
              rotation={[0, (side * Math.PI) / 2, 0]}
            >
              <Screw resources={resources} position={[0, 0, 0]} scale={0.085} />
            </group>
          ))}
        </group>
      ))}
      <mesh
        geometry={resources.geometry.box}
        material={resources.materials.frame}
        position={[0, D.frame.topY, D.frame.z]}
        scale={[D.frame.spacing + 0.65, 0.3, D.frame.depth]}
        castShadow
      />
      {[-1, 1].map((side) => (
        <mesh
          key={"cap-" + side}
          geometry={resources.geometry.box}
          material={resources.materials.frame}
          position={[
            (side * D.frame.spacing) / 2,
            D.frame.topY - 0.26,
            D.frame.z,
          ]}
          scale={[0.68, 0.45, 0.58]}
          castShadow
        />
      ))}
      <LinearPositioner resources={resources} />
    </group>
  );
}
function LinearPositioner({ resources }: Pick<GeometryProps, "resources">) {
  const A = D.actuator;
  const rodY = (A.topY + A.bottomY) / 2;
  const length = A.topY - A.bottomY;
  return (
    <group name="magnet-linear-slide">
      <mesh
        geometry={resources.geometry.box}
        material={resources.materials.frame}
        position={[0, rodY, -0.37]}
        scale={[A.width, length, 0.13]}
        castShadow
      />
      {[A.bottomY, A.topY].map((y) => (
        <mesh
          key={y}
          geometry={resources.geometry.box}
          material={resources.materials.frame}
          position={[0, y, -0.08]}
          scale={[A.width + 0.15, 0.16, 0.7]}
          castShadow
        />
      ))}
      {[-1, 1].map((side) => (
        <group key={side}>
          <mesh
            geometry={resources.geometry.box}
            material={resources.materials.externalDark}
            position={[side * 0.68, rodY, -0.22]}
            scale={[0.08, length - 0.15, 0.09]}
          />
          <mesh
            geometry={resources.geometry.cylinder}
            material={resources.materials.frame}
            position={[side * A.rodSpacing, rodY, -0.12]}
            scale={[0.058, length - 0.12, 0.058]}
            castShadow
          />
        </group>
      ))}
      <mesh
        geometry={resources.geometry.cylinder}
        material={resources.materials.externalDark}
        position={[0, rodY, -0.07]}
        scale={[0.065, length - 0.12, 0.065]}
      />
      {Array.from({ length: 34 }, (_, i) => (
        <mesh
          key={i}
          geometry={resources.geometry.torus}
          material={resources.materials.frame}
          position={[0, A.bottomY + 0.11 + (i * (length - 0.22)) / 33, -0.07]}
          rotation={[Math.PI / 2, 0, 0]}
          scale={0.08}
        />
      ))}
      <mesh
        name="drilled-slide-carriage"
        geometry={resources.geometry.actuatorCarriage}
        material={resources.materials.frame}
        position={[0, A.carriageY, 0.19]}
        castShadow
      />
      {[-0.56, 0.56].flatMap((x) =>
        [-0.15, 0.15].map((y) => (
          <Screw
            key={x + ":" + y}
            resources={resources}
            position={[x, A.carriageY + y, 0.295]}
            scale={0.046}
          />
        )),
      )}
      <mesh
        geometry={resources.geometry.cylinder}
        material={resources.materials.frame}
        position={[0, 3.59, 0.12]}
        scale={[0.105, 0.58, 0.105]}
        castShadow
      />
      <mesh
        geometry={resources.geometry.cylinder}
        material={resources.materials.frame}
        position={[0, A.topY + 0.14, -0.08]}
        scale={[0.105, 0.22, 0.105]}
        castShadow
      />
      <mesh
        geometry={resources.geometry.cylinder}
        material={resources.materials.externalDark}
        position={[0, A.topY + 0.26, -0.08]}
        scale={[0.19, 0.08, 0.19]}
        castShadow
      />
      <group name="slide-digital-readout" position={[1.01, 4.26, 0.02]}>
        <mesh
          geometry={resources.geometry.box}
          material={resources.materials.externalDark}
          scale={[0.38, 0.78, 0.33]}
          castShadow
        />
        <mesh
          geometry={resources.geometry.cube}
          material={resources.materials.readout}
          position={[0, 0.055, 0.169]}
          scale={[0.25, 0.43, 0.009]}
        />
        {[-1, 0, 1].map((i) => (
          <mesh
            key={i}
            geometry={resources.geometry.cylinder}
            material={
              i === 0
                ? resources.materials.frame
                : resources.materials.externalDark
            }
            position={[i * 0.092, -0.25, 0.178]}
            rotation={[Math.PI / 2, 0, 0]}
            scale={[0.028, 0.01, 0.028]}
          />
        ))}
      </group>
      {Array.from({ length: 23 }, (_, i) => (
        <mesh
          key={i}
          geometry={resources.geometry.cube}
          material={resources.materials.externalDark}
          position={[0.825, A.bottomY + 0.13 + i * 0.071, 0.298]}
          scale={[i % 5 === 0 ? 0.075 : 0.04, 0.008, 0.005]}
        />
      ))}
      <mesh
        geometry={resources.geometry.box}
        material={resources.materials.frame}
        position={[0, D.housing.centerY + D.housing.height / 2 + 0.1, 0]}
        scale={[1.42, 0.2, 0.84]}
        castShadow
      />
    </group>
  );
}
