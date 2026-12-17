import { useMemo } from "react";
import { Quaternion, Vector3 } from "three";
import {
  microwaveGuides,
  microwaveGuideRingScale,
} from "../config/instruments";
import type { GeometryProps } from "./SupportFrame";

/** Table-mounted slender guides support the cables without loading the waveguide. */
export function MicrowaveSupports({
  resources,
}: Pick<GeometryProps, "resources">) {
  const guides = useMemo(
    () =>
      microwaveGuides().map((g) => ({
        ...g,
        rotation: new Quaternion().setFromUnitVectors(
          new Vector3(0, 0, 1),
          g.tangent,
        ),
      })),
    [],
  );
  const G = resources.geometry,
    metal = resources.materials.frame;
  return (
    <group name="microwave-cable-supports">
      {guides.map(({ point, base, rotation }, i) => {
        const top = point.y - 0.0825;
        const bottom = base.y + 0.06;
        const extension = point.z - base.z;
        return (
          <group name={"microwave-guide-" + (i + 1)} key={i}>
            <mesh
              geometry={G.cylinder}
              material={metal}
              position={[base.x, base.y + 0.03, base.z]}
              scale={[0.14, 0.06, 0.14]}
              castShadow
            />
            <mesh
              geometry={G.cylinder}
              material={metal}
              position={[base.x, (top + bottom) / 2, base.z]}
              scale={[0.026, top - bottom, 0.026]}
              castShadow
            />
            <mesh
              geometry={G.box}
              material={metal}
              position={[base.x, top, base.z + extension / 2]}
              scale={[0.095, 0.055, Math.abs(extension) + 0.13]}
              castShadow
            />
            <mesh
              name="blue-cable-guide-ring"
              geometry={G.torus}
              material={metal}
              position={point}
              quaternion={rotation}
              scale={microwaveGuideRingScale}
              castShadow
            />
          </group>
        );
      })}
    </group>
  );
}
