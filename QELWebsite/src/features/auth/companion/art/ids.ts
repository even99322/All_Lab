import { useId } from "react";

export function useArtworkIds() {
  const id = useId();
  return (name: string) => `${id}-${name}`;
}
