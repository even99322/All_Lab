import { useRef } from "react";
import type { RefObject } from "react";
import { useFrame } from "@react-three/fiber";
import { Group } from "three";
import {
  additionalRack as R,
  equipmentPullOffset,
  equipmentUnits,
  equipmentUnit,
  pullStages,
  type EquipmentId,
} from "../config/equipment";
import {
  instrumentOverviewOpacity,
  instruments as I,
} from "../config/instruments";
import type { SceneRuntime } from "../config/stages";
import type { SceneResources } from "../resources";
import { ComputerStation } from "./ComputerStation";
import { BenchInstrument } from "./BenchInstrument";
import { Electromagnet, PoleTips } from "./Electromagnet";
import { SupportFrame } from "./SupportFrame";

export function AdditionalInstruments({
  resources,
  runtime,
}: {
  resources: SceneResources;
  runtime: RefObject<SceneRuntime>;
}) {
  const ref = useRef<Group>(null);
  useFrame(({ gl }) => {
    const visible = instrumentOverviewOpacity(runtime.current.progress) > 0.002;
    if (ref.current) ref.current.visible = visible;
    gl.domElement.dataset.additionalInstrumentCount = String(
      ref.current?.children.filter((child) =>
        child.name.startsWith("additional-unit-"),
      ).length ?? 0,
    );
    gl.domElement.dataset.additionalInstrumentsVisible = String(visible);
    const units =
      ref.current?.children.filter((child) =>
        child.name.startsWith("additional-unit-"),
      ) ?? [];
    gl.domElement.dataset.additionalRightCount = String(
      units.filter((unit) => unit.position.x > 0).length,
    );
    gl.domElement.dataset.additionalLeftCount = String(
      units.filter((unit) => unit.position.x < 0).length,
    );
  });
  return (
    <group ref={ref} name="additional-instruments">
      <group
        position={[R.x, 0, R.z]}
        rotation={[0, R.yaw, 0]}
        name="additional-rack"
      >
        {[-1, 1].flatMap((x) =>
          [-1, 1].map((z) => (
            <mesh
              key={x + ":" + z}
              geometry={resources.geometry.box}
              material={resources.materials.frame}
              position={[x * 2.42, (I.floorY + R.top) / 2, z * 1.73]}
              scale={[0.07, R.top - I.floorY, 0.07]}
              castShadow
            />
          )),
        )}
        {[-1, 1].flatMap((x) =>
          [-1, 1].map((z) => (
            <mesh
              key={"foot-" + x + ":" + z}
              geometry={resources.geometry.box}
              material={resources.materials.frame}
              position={[x * 2.42, I.floorY + 0.04, z * 1.73]}
              scale={[0.28, 0.08, 0.36]}
              castShadow
            />
          )),
        )}
        {R.shelves.map((y) => (
          <mesh
            key={y}
            geometry={resources.geometry.box}
            material={resources.materials.externalDark}
            position={[0, y - 0.025, 0]}
            scale={[4.92, 0.05, 3.6]}
            castShadow
            receiveShadow
          />
        ))}
      </group>
      <group
        name="left-extra-shelves"
        position={[I.rackX, 0, 0]}
        rotation={[0, I.rackRotationY, 0]}
      >
        {R.leftExtraShelves.map((y) => (
          <mesh
            key={y}
            geometry={resources.geometry.box}
            material={resources.materials.externalDark}
            position={[0, y - 0.025, 0]}
            scale={[4.88, 0.05, 3.64]}
            castShadow
            receiveShadow
          />
        ))}
      </group>
      {equipmentUnits
        .filter(
          (unit) =>
            unit.kind !== "vna" &&
            unit.kind !== "dc" &&
            unit.kind !== "electromagnet",
        )
        .map((unit) => (
          <group
            key={unit.id}
            name={"additional-unit-" + unit.id}
            position={unit.position}
            rotation={[0, unit.yaw, 0]}
          >
            {unit.kind === "computer" ? (
              <ComputerStation resources={resources} runtime={runtime} />
            ) : (
              <BenchInstrument
                kind={
                  unit.kind as
                    | "quantum-controller"
                    | "spectrum-analyzer"
                    | "rf-source"
                    | "rf-generator"
                }
                id={unit.id}
                resources={resources}
                runtime={runtime}
              />
            )}
          </group>
        ))}
    </group>
  );
}
export function FocusedInstrument({
  id,
  resources,
  runtime,
}: {
  id: EquipmentId;
  resources: SceneResources;
  runtime: RefObject<SceneRuntime>;
}) {
  const unit = equipmentUnit(id),
    group = useRef<Group>(null);
  const uh = useRef<Group>(null),
    lh = useRef<Group>(null),
    up = useRef<Group>(null),
    lp = useRef<Group>(null);
  const offset = equipmentPullOffset(id);
  useFrame(({ gl }) => {
    if (group.current) {
      const { slide } = pullStages(runtime.current.focusPull);
      group.current.position.set(
        unit.position[0] + offset[0] * slide,
        unit.position[1] + offset[1] * slide,
        unit.position[2] + offset[2] * slide,
      );
      group.current.rotation.y =
        unit.yaw + runtime.current.inspectionTime * 0.1;
    }
    gl.domElement.dataset.focusedEquipment = id;
    gl.domElement.dataset.inspectionTime =
      runtime.current.inspectionTime.toFixed(4);
    gl.domElement.dataset.inspectionRotation = (
      group.current?.rotation.y ?? 0
    ).toFixed(5);
    gl.domElement.dataset.isolatedModelCount = "1";
  });
  const props = { resources, onSelect: () => undefined };
  return (
    <group
      ref={group}
      name="focused-equipment"
      position={unit.position}
      rotation={[0, unit.yaw, 0]}
    >
      {unit.kind === "electromagnet" ? (
        <group position={[0, -unit.position[1], 0]}>
          <SupportFrame {...props} />
          <Electromagnet {...props} upperRef={uh} lowerRef={lh} />
          <PoleTips {...props} upperRef={up} lowerRef={lp} />
        </group>
      ) : unit.kind === "computer" ? null : (
        <BenchInstrument kind={unit.kind} id={id} resources={resources} />
      )}
    </group>
  );
}
