import { poles } from "../config/poles";
import type { GeometryProps } from "./SupportFrame";
import { pickPart } from "./events";

/** Local to the lower pole: the circular cap stays fitted during the exploded view. */
export function WaveguideCradle({ resources, onSelect }: GeometryProps) {
  return (
    <group
      name="printed-waveguide-cradle"
      onClick={pickPart("waveguide", onSelect)}
    >
      <mesh
        name="circular-pole-cover"
        geometry={resources.geometry.printedCradle}
        material={resources.materials.cradle}
        position={[0, -poles.lower.centerY, 0]}
        castShadow
        receiveShadow
      />
    </group>
  );
}
