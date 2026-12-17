import type { ThreeEvent } from "@react-three/fiber";
import type { PartId } from "../config/dimensions";
export function pickPart(part: PartId, onSelect: (part: PartId) => void) {
  return (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation();
    onSelect(part);
  };
}
