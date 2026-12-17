import { useLayoutEffect, useRef } from "react";
import { InstancedMesh, Matrix4, type Group } from "three";
import type { RefObject } from "react";
import { dimensions as D } from "../config/dimensions";
import {
  mounting as M,
  pedestalTop,
  pedestalBottom,
  pedestalHeight,
} from "../config/mounting";
import { pickPart } from "./events";
import type { GeometryProps } from "./SupportFrame";

function SocketHead({
  resources,
  position,
  radius = 0.065,
}: Pick<GeometryProps, "resources"> & {
  position: [number, number, number];
  radius?: number;
}) {
  return (
    <group position={position}>
      <mesh
        geometry={resources.geometry.cylinder}
        material={resources.materials.stageMetal}
        scale={[radius, 0.048, radius]}
        castShadow
      />
      <mesh
        geometry={resources.geometry.bolt}
        material={resources.materials.stageDark}
        position={[0, 0.025, 0]}
        scale={[radius * 0.5, 0.003, radius * 0.5]}
      />
    </group>
  );
}

/** White sample rod remains connected to the same single sphere in every view. */
export function SampleRod({ resources, onSelect }: GeometryProps) {
  return (
    <mesh
      name="YIG-white-holder-rod"
      geometry={resources.geometry.cylinder}
      material={resources.materials.ceramic}
      position={[0, M.rodY, (M.rodStartZ + M.rodEndZ) / 2]}
      rotation={[Math.PI / 2, 0, 0]}
      scale={[D.holder.rodRadius, M.rodEndZ - M.rodStartZ, D.holder.rodRadius]}
      onClick={pickPart("holder", onSelect)}
      castShadow
      receiveShadow
    />
  );
}

/** Photo reference: grounded XYZ stage and a flat windowed sample arm. */
export function SamplePositioner({
  resources,
  onSelect,
  groupRef,
}: GeometryProps & { groupRef: RefObject<Group | null> }) {
  const standoffs = useRef<InstancedMesh>(null);
  const count = (D.positioning.plates - 1) * 4;
  useLayoutEffect(() => {
    if (!standoffs.current) return;
    const matrix = new Matrix4();
    let index = 0;
    for (let level = 0; level < D.positioning.plates - 1; level++) {
      const top =
        M.deckTop -
        level * D.positioning.platePitch -
        D.positioning.plateThickness;
      const bottom = M.deckTop - (level + 1) * D.positioning.platePitch;
      for (const x of [-0.5, 0.5])
        for (const z of [-0.47, 0.47]) {
          matrix.makeScale(0.062, top - bottom, 0.062);
          matrix.setPosition(
            D.positioning.x + x,
            (top + bottom) / 2,
            D.positioning.z + z,
          );
          standoffs.current.setMatrixAt(index++, matrix);
        }
    }
    standoffs.current.instanceMatrix.needsUpdate = true;
  }, []);

  return (
    <group ref={groupRef} onClick={pickPart("holder", onSelect)}>
      <instancedMesh
        ref={standoffs}
        args={[
          resources.geometry.cylinder,
          resources.materials.stageMetal,
          count,
        ]}
        castShadow
        receiveShadow
      />
      {Array.from({ length: D.positioning.plates }, (_, level) => {
        const y = M.deckTop - level * D.positioning.platePitch;
        return (
          <group
            key={level}
            position={[
              D.positioning.x,
              y - D.positioning.plateThickness / 2,
              D.positioning.z,
            ]}
          >
            <mesh
              geometry={resources.geometry.opticalPlate}
              material={
                level === 1 || level === 3
                  ? resources.materials.stageDark
                  : resources.materials.stageMetal
              }
              castShadow
              receiveShadow
            />
            {[-0.5, 0.5].flatMap((x) =>
              [-0.47, 0.47].map((z) => (
                <SocketHead
                  key={x + ":" + z}
                  resources={resources}
                  position={[x, D.positioning.plateThickness / 2 + 0.024, z]}
                />
              )),
            )}
          </group>
        );
      })}
      <mesh
        name="sample-solid-riser"
        geometry={resources.geometry.box}
        material={resources.materials.stageMetal}
        position={[
          D.positioning.x,
          (pedestalTop + pedestalBottom) / 2,
          D.positioning.z,
        ]}
        scale={[
          D.positioning.pedestalWidth,
          pedestalHeight,
          D.positioning.pedestalDepth,
        ]}
        castShadow
        receiveShadow
      />
      <mesh
        geometry={resources.geometry.box}
        material={resources.materials.stageMetal}
        position={[
          D.positioning.x,
          M.tableTop + D.positioning.footThickness / 2,
          D.positioning.z,
        ]}
        scale={[1.9, D.positioning.footThickness, 1.65]}
        castShadow
        receiveShadow
      />
      {[-0.69, 0.69].flatMap((x) =>
        [-0.55, 0.55].map((z) => (
          <SocketHead
            key={x + ":" + z}
            resources={resources}
            position={[
              D.positioning.x + x,
              pedestalTop + 0.02,
              D.positioning.z + z,
            ]}
          />
        )),
      )}
      {D.positioning.tierHeights.map((tierHeight, level) => {
        const y =
          pedestalTop +
          D.positioning.tierHeights
            .slice(0, level)
            .reduce((sum, h) => sum + h, 0) +
          tierHeight / 2;
        return (
          <group key={level} position={[D.positioning.x, y, D.positioning.z]}>
            <mesh
              geometry={resources.geometry.box}
              material={
                level === 1
                  ? resources.materials.stageBody
                  : resources.materials.stageDark
              }
              scale={[1.2, tierHeight - 0.055, 1.14]}
              castShadow
              receiveShadow
            />
            <mesh
              geometry={resources.geometry.box}
              material={resources.materials.stageMetal}
              position={[0, -tierHeight / 2 + 0.025, 0]}
              scale={[1.39, 0.05, 1.3]}
              castShadow
            />
            {[-1, 1].map((side) => (
              <mesh
                key={side}
                geometry={resources.geometry.cube}
                material={resources.materials.stageMetal}
                position={[side * 0.55, 0.065, 0]}
                scale={[0.055, 0.035, 1.0]}
              />
            ))}
            {level === 1 && (
              <>
                <mesh
                  geometry={resources.geometry.box}
                  material={resources.materials.stageBody}
                  position={[0, 0, 0.574]}
                  scale={[1.05, tierHeight - 0.17, 0.025]}
                  castShadow
                />
                {[-0.49, 0.49].flatMap((x) =>
                  [-0.43, 0.43].map((dy) => (
                    <group
                      key={x + ":" + dy}
                      position={[x, dy, 0.593]}
                      rotation={[Math.PI / 2, 0, 0]}
                    >
                      <SocketHead
                        resources={resources}
                        position={[0, 0, 0]}
                        radius={0.04}
                      />
                    </group>
                  )),
                )}
                <mesh
                  geometry={resources.geometry.cube}
                  material={resources.materials.stageDark}
                  position={[0, tierHeight / 2 - 0.12, 0.591]}
                  scale={[0.97, 0.008, 0.004]}
                />
              </>
            )}
            <group
              position={[level === 1 ? 0.84 : 0, 0, level === 1 ? 0 : 0.8]}
              rotation={[0, level === 1 ? Math.PI / 2 : 0, 0]}
            >
              <mesh
                geometry={resources.geometry.cylinder}
                material={resources.materials.stageMetal}
                rotation={[Math.PI / 2, 0, 0]}
                scale={[0.072, 0.52, 0.072]}
                castShadow
              />
              <mesh
                geometry={resources.geometry.cylinder}
                material={resources.materials.stageDark}
                rotation={[Math.PI / 2, 0, 0]}
                position={[0, 0, 0.18]}
                scale={[0.125, 0.24, 0.125]}
                castShadow
              />
              {Array.from({ length: 8 }, (_, i) => (
                <mesh
                  key={i}
                  geometry={resources.geometry.torus}
                  material={resources.materials.stageMetal}
                  position={[0, 0, 0.09 + i * 0.024]}
                  scale={0.125}
                />
              ))}
            </group>
          </group>
        );
      })}
      <mesh
        name="sample-windowed-metal-arm"
        geometry={resources.geometry.sampleArm}
        material={resources.materials.stageBody}
        position={[0, M.armY, 0]}
        castShadow
        receiveShadow
      />
      <mesh
        name="sample-rear-grooved-adapter"
        geometry={resources.geometry.sampleAdapter}
        material={resources.materials.stageDark}
        position={[0, M.rodY, D.holder.clampZ]}
        castShadow
        receiveShadow
      />
      {[0.46, 0.8].map((z) => (
        <mesh
          key={z}
          name="sample-clear-retainer"
          geometry={resources.geometry.cube}
          material={resources.materials.retainer}
          position={[0, M.rodY - 0.04, z]}
          scale={[0.42, 0.01, 0.06]}
        />
      ))}
      <mesh
        name="sample-locking-washer"
        geometry={resources.geometry.cylinder}
        material={resources.materials.stageMetal}
        position={[0.23, M.armTop + 0.012, D.positioning.z]}
        scale={[0.16, 0.024, 0.16]}
        castShadow
      />
      <SocketHead
        resources={resources}
        position={[0.23, M.armTop + 0.05, D.positioning.z]}
        radius={0.083}
      />
    </group>
  );
}
