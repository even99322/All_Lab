import { useRef } from "react";
import type { PersonRecord } from "../../content/schema/people";
import { useAlumniWallMotion } from "../../motion/useAlumniWallMotion";
import { AlumniBadge } from "./AlumniBadge";

export function AlumniWall({ members }: { members: readonly PersonRecord[] }) {
  const root = useRef<HTMLDivElement>(null);
  useAlumniWallMotion(root, members.map((member) => member.id).join("|"));
  return (
    <div ref={root} className="alumni-wall">
      {members.map((member) => (
        <AlumniBadge key={member.id} record={member} />
      ))}
    </div>
  );
}
