import { useEffect, useMemo } from "react";
import type { RefObject } from "react";
import { useFrame } from "@react-three/fiber";
import { Mesh, MeshStandardMaterial } from "three";
import type { SceneRuntime } from "../config/stages";
import type { SceneResources } from "../resources";
import { QuantumModeAnimator } from "./QuantumModeAnimator";
import { MicrowaveSignal } from "./MicrowaveSignal";
import { BiasField } from "./BiasField";
import { useTheme } from "../../../theme/useTheme";

/** Qualitative traveling microwave field and collective spin precession, not measurement data. */
export function ScientificEffects({
  runtime,
  resources,
}: {
  runtime: RefObject<SceneRuntime>;
  resources: SceneResources;
}) {
  const { resolvedAppearance } = useTheme();
  const modes = useMemo(() => new QuantumModeAnimator(resources), [resources]);
  const signal = useMemo(() => new MicrowaveSignal(), []);
  const biasField = useMemo(() => new BiasField(resources), [resources]);
  useEffect(() => () => modes.dispose(), [modes]);
  useEffect(() => () => biasField.dispose(), [biasField]);
  useEffect(() => () => signal.dispose(), [signal]);
  useEffect(() => {
    biasField.setAppearance(resolvedAppearance);
    signal.setAppearance(resolvedAppearance);
    modes.setAppearance(resolvedAppearance);
  }, [biasField, signal, modes, resolvedAppearance]);
  useFrame(({ gl, scene, size }) => {
    modes.step(runtime.current);
    biasField.setViewport(size.width, size.height);
    signal.step(runtime.current);
    gl.domElement.dataset.microwaveSignalVisible = String(signal.group.visible);
    gl.domElement.dataset.microwaveSignalTime = String(runtime.current.time);
    biasField.step(runtime.current);
    gl.domElement.dataset.biasFieldVisible = String(biasField.group.visible);
    gl.domElement.dataset.biasFieldLines = String(biasField.lineCount);
    gl.domElement.dataset.biasFieldGap = String(biasField.group.scale.y * 2);
    if (gl.domElement.dataset.microwaveCableCount === undefined) {
      const cables = scene.getObjectByName("microwave-cables")?.children ?? [];
      gl.domElement.dataset.microwaveCableColors = cables
        .map((cable) =>
          cable instanceof Mesh &&
          cable.material instanceof MeshStandardMaterial
            ? cable.material.color.getHexString()
            : "unknown",
        )
        .join(",");
      gl.domElement.dataset.microwaveCableCount = String(
        scene.getObjectByName("microwave-cables")?.children.length ?? 0,
      );
    }
  });
  return (
    <group>
      <primitive object={biasField.group} />
      <primitive object={signal.group} />
      <primitive object={modes.group} />
    </group>
  );
}
