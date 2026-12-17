import { useEffect, useMemo, useRef, type RefObject } from "react";
import { useFrame } from "@react-three/fiber";
import {
  Group,
  MeshBasicMaterial,
  MeshStandardMaterial,
  TubeGeometry,
  Vector3,
} from "three";
import {
  instruments as I,
  dcLeadRoute,
  instrumentOverviewOpacity,
  vnaCableExtension,
} from "../config/instruments";
import type { SceneRuntime } from "../config/stages";
import type { GeometryProps } from "./SupportFrame";
import { instrumentTextures } from "./instrumentTextures";

/** Two DC sources and one four-port analyzer, introduced only in the opening view. */
export function InstrumentRack({
  resources,
  runtime,
}: Pick<GeometryProps, "resources"> & { runtime: RefObject<SceneRuntime> }) {
  const group = useRef<Group>(null);
  const owned = useMemo(() => {
    const textures = instrumentTextures();
    const materials = {
      metal: resources.materials.aluminum.clone(),
      blue: new MeshStandardMaterial({
        color: "#647e9c",
        metalness: 0.32,
        roughness: 0.46,
        transparent: true,
      }),
      dark: new MeshStandardMaterial({
        color: "#162028",
        roughness: 0.72,
        transparent: true,
      }),
      red: new MeshStandardMaterial({
        color: "#933a42",
        roughness: 0.58,
        transparent: true,
      }),
      gold: resources.materials.gold.clone(),
      cable: resources.materials.rubber.clone(),
      dc0: new MeshBasicMaterial({
        map: textures.dc[0],
        transparent: true,
        toneMapped: false,
      }),
      dc1: new MeshBasicMaterial({
        map: textures.dc[1],
        transparent: true,
        toneMapped: false,
      }),
      vna: new MeshBasicMaterial({
        map: textures.vna,
        transparent: true,
        toneMapped: false,
      }),
    };
    Object.values(materials).forEach((material) => {
      material.transparent = true;
    });
    const extensions = ([-1, 1] as const).map(
      (side) => new TubeGeometry(vnaCableExtension(side), 112, 0.05, 10, false),
    );
    const leads = ([0, 1] as const).flatMap((dc) =>
      ([-1, 1] as const).map(
        (lead) => new TubeGeometry(dcLeadRoute(dc, lead), 104, 0.027, 8, false),
      ),
    );
    return {
      textures,
      materials,
      frontNormal: new Vector3(),
      extensions,
      leads,
      dispose() {
        textures.dispose();
        Object.values(materials).forEach((material) => material.dispose());
        [...extensions, ...leads].forEach((geometry) => geometry.dispose());
      },
    };
  }, [resources]);
  useEffect(() => () => owned.dispose(), [owned]);
  useFrame(({ gl }) => {
    const opacity = instrumentOverviewOpacity(runtime.current.progress);
    if (group.current) group.current.visible = opacity > 0.002;
    Object.values(owned.materials).forEach((material) => {
      material.opacity = opacity;
      material.depthWrite = opacity > 0.85;
    });
    gl.domElement.dataset.instrumentsVisible = String(opacity > 0.002);
    const hardware = group.current?.getObjectByName("instrument-hardware");
    if (hardware) {
      hardware.getWorldDirection(owned.frontNormal);
      gl.domElement.dataset.instrumentFrontDirection = owned.frontNormal
        .toArray()
        .map((v) => v.toFixed(6))
        .join(",");
    }
    gl.domElement.dataset.dcSupplyCount = String(
      hardware?.children.filter((child) => child.name.startsWith("DC-supply-"))
        .length ?? 0,
    );
    gl.domElement.dataset.vnaCount = String(
      hardware?.children.filter((child) => child.name === "ZNA-four-port")
        .length ?? 0,
    );
    gl.domElement.dataset.vnaConnectedPorts = I.activePorts.join(",");
  });
  const G = resources.geometry,
    M = owned.materials;
  return (
    <group name="overview-instruments" ref={group}>
      <group
        name="instrument-hardware"
        position={[I.rackX, 0, 0]}
        rotation={[0, I.rackRotationY, 0]}
      >
        <group>
          {[-1, 1].flatMap((x) =>
            [-1, 1].map((z) => (
              <mesh
                key={x + ":" + z}
                geometry={G.box}
                material={M.dark}
                position={[x * 2.41, (I.floorY + I.rackTopY) / 2, z * 1.75]}
                scale={[0.085, I.rackTopY - I.floorY, 0.085]}
                castShadow
              />
            )),
          )}
          {[I.floorY + 0.14, I.vnaShelfY, I.dcShelfY].map((y) => (
            <mesh
              key={y}
              geometry={G.box}
              material={M.dark}
              position={[0, y - 0.045, 0]}
              scale={[4.88, 0.09, 3.64]}
              castShadow
              receiveShadow
            />
          ))}
          {[-1, 1].map((side) => (
            <mesh
              key={side}
              geometry={G.box}
              material={M.metal}
              position={[side * 2.39, (I.floorY + I.rackTopY) / 2, -1.75]}
              scale={[0.1, I.rackTopY - I.floorY - 0.14, 0.08]}
            />
          ))}
        </group>
        {I.dc.x.map((x, index) => (
          <group
            key={index}
            name={"DC-supply-" + (index + 1)}
            position={[x, I.dc.y, 0]}
          >
            <mesh
              geometry={G.box}
              material={M.blue}
              scale={[I.dc.width, I.dc.height, I.dc.depth]}
              castShadow
              receiveShadow
            />
            <mesh
              geometry={G.floorPlane}
              material={index === 0 ? M.dc0 : M.dc1}
              position={[0, 0, I.frontZ + 0.006]}
              scale={[I.dc.width - 0.1, I.dc.height - 0.06, 1]}
            />
            {[-1, 1].flatMap((sx) =>
              [-1, 1].map((sz) => (
                <mesh
                  key={sx + ":" + sz}
                  geometry={G.box}
                  material={M.blue}
                  position={[sx * 0.83, -I.dc.height / 2 - 0.02, sz * 1.2]}
                  scale={[0.19, 0.04, 0.32]}
                  castShadow
                />
              )),
            )}
            {[0.6, 0.8].flatMap((px) =>
              [-1, 1].map((lead) => (
                <mesh
                  key={px + ":" + lead}
                  geometry={G.cylinder}
                  material={lead === 1 ? M.red : M.dark}
                  position={[px, lead * 0.1, I.frontZ + 0.042]}
                  rotation={[Math.PI / 2, 0, 0]}
                  scale={[0.046, 0.074, 0.046]}
                />
              )),
            )}
            <mesh
              geometry={G.cylinder}
              material={M.blue}
              position={[-0.86, -0.27, I.frontZ + 0.025]}
              rotation={[Math.PI / 2, 0, 0]}
              scale={[0.073, 0.028, 0.073]}
            />
          </group>
        ))}
        <group name="ZNA-four-port" position={[0, I.vna.y, 0]}>
          <mesh
            geometry={G.box}
            material={M.blue}
            scale={[I.vna.width, I.vna.height, I.vna.depth]}
            castShadow
            receiveShadow
          />
          <mesh
            geometry={G.floorPlane}
            material={M.vna}
            position={[0, 0, I.frontZ + 0.007]}
            scale={[I.vna.width - 0.1, I.vna.height - 0.055, 1]}
          />
          {[-1, 1].map((side) => (
            <group
              key={side}
              position={[side * (I.vna.width / 2 + 0.15), 0, I.frontZ + 0.04]}
            >
              <mesh
                geometry={G.box}
                material={M.blue}
                scale={[0.13, I.vna.height + 0.09, 0.3]}
                castShadow
              />
              {[-1, 1].map((end) => (
                <mesh
                  key={end}
                  geometry={G.box}
                  material={M.blue}
                  position={[-side * 0.13, end * (I.vna.height / 2 - 0.05), 0]}
                  scale={[0.32, 0.15, 0.3]}
                />
              ))}
            </group>
          ))}
          {I.ports.map((port) => (
            <group
              key={port.id}
              name={"VNA-port-" + port.id}
              position={[port.x, I.vna.portY - I.vna.y, I.frontZ]}
            >
              <mesh
                geometry={G.bolt}
                material={M.gold}
                rotation={[Math.PI / 2, 0, 0]}
                position={[0, 0, 0.04]}
                scale={[0.125, 0.07, 0.125]}
              />
              <mesh
                geometry={G.cylinder}
                material={M.metal}
                rotation={[Math.PI / 2, 0, 0]}
                position={[0, 0, 0.14]}
                scale={[0.1, 0.22, 0.1]}
              />
              <mesh
                geometry={G.torus}
                material={M.gold}
                position={[0, 0, 0.253]}
                scale={0.076}
              />
            </group>
          ))}
          {[-1, 1].flatMap((sx) =>
            [-1, 1].map((sz) => (
              <mesh
                key={sx + ":" + sz}
                geometry={G.box}
                material={M.dark}
                position={[sx * 1.75, -I.vna.height / 2 - 0.04, sz * 1.25]}
                scale={[0.22, 0.08, 0.34]}
              />
            )),
          )}
        </group>
      </group>
      <group name="instrument-cable-extensions">
        {owned.extensions.map((geometry, index) => (
          <mesh
            key={index}
            name={"VNA-blue-cable-" + I.activePorts[index]}
            geometry={geometry}
            material={M.cable}
            castShadow
          />
        ))}
        {owned.leads.map((geometry, index) => (
          <mesh
            key={index}
            name={index < 2 ? "DC-upper-pole-lead" : "DC-lower-pole-lead"}
            geometry={geometry}
            material={M.dark}
            castShadow
          />
        ))}
      </group>
    </group>
  );
}
