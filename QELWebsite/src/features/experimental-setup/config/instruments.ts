import { CatmullRomCurve3, Matrix4, Vector3 } from "three";
import { dimensions as D } from "./dimensions";
import { poleForSide } from "./poles";
import { microwaveCableCurve } from "./transmission";

/** Quarter-turn counterclockwise from above: front +Z now faces the magnet along +X. */
export const instruments = {
  rackX: -6.65,
  rackTopY: 5.3,
  dcShelfY: 1.79,
  vnaShelfY: -1.07,
  rackRotationY: Math.PI / 2,
  frontZ: 1.65,
  rackWidth: 4.96,
  rackDepth: 3.7,
  floorY: D.table.y - D.table.height / 2 - 0.045,
  dc: { x: [-1.11, 1.11], y: 2.24, width: 2.06, height: 0.82, depth: 3.3 },
  vna: { y: 0.36, width: 4.22, height: 2.7, depth: 3.3, portY: -0.72 },
  ports: [
    { id: 1, x: -1.34 },
    { id: 3, x: -0.45 },
    { id: 2, x: 0.45 },
    { id: 4, x: 1.34 },
  ],
  activePorts: [1, 2],
} as const;
const placement = new Matrix4().makeRotationY(instruments.rackRotationY);
placement.setPosition(instruments.rackX, 0, 0);
export function instrumentWorldPosition(x: number, y: number, z: number) {
  return new Vector3(x, y, z).applyMatrix4(placement);
}
export function instrumentOverviewOpacity(progress: number) {
  if (progress > 1) {
    const t = Math.max(0, Math.min(1, (progress - 1.04) / 0.16));
    return t * t * (3 - 2 * t);
  }
  const t = Math.max(0, Math.min(1, (progress - 0.025) / 0.135));
  return 1 - t * t * (3 - 2 * t);
}
export function vnaPortPosition(port: number) {
  const item = instruments.ports.find((item) => item.id === port)!;
  return instrumentWorldPosition(
    item.x,
    instruments.vna.portY,
    instruments.frontZ + 0.253,
  );
}
/** World-space cables stay attached to both the apparatus and rotated front connectors. */
export function vnaCableExtension(side: -1 | 1) {
  const apparatus = microwaveCableCurve(side);
  const start = apparatus.getPoint(1);
  const tangentLead = start
    .clone()
    .add(apparatus.getTangent(1).multiplyScalar(side === 1 ? 0.42 : 0.25));
  const end = vnaPortPosition(side === -1 ? 1 : 2);
  const approach = end.clone().add(new Vector3(0.18, 0.01, 0));
  const points =
    side === -1
      ? [start, tangentLead, new Vector3(-4.5, -0.64, 1.8), approach, end]
      : [
          start,
          tangentLead,
          new Vector3(2.2, -0.43, -2.96),
          new Vector3(-2.2, -0.6, -2.96),
          new Vector3(-4.36, -0.68, -2.64),
          approach,
          end,
        ];
  return new CatmullRomCurve3(points);
}
export function dcOutputPosition(dc: 0 | 1, lead: -1 | 1) {
  return instrumentWorldPosition(
    instruments.dc.x[dc] + 0.8,
    instruments.dc.y + lead * 0.1,
    instruments.frontZ + 0.079,
  );
}
/** One independent black output pair per magnetic piece; body connections follow its seat. */
export function dcLeadRoute(dc: 0 | 1, lead: -1 | 1) {
  const poleSide = dc === 0 ? 1 : -1;
  const offset = lead * 0.1;
  const start = dcOutputPosition(dc, lead);
  return new CatmullRomCurve3([
    start,
    start.clone().add(new Vector3(0.27, -0.1, 0)),
    new Vector3(-4.36, 2.0 + offset, -1.95 - dc * 0.12),
    new Vector3(-2.25, poleSide * 1.6 + offset, -1.47),
    new Vector3(
      0.72 + lead * 0.115,
      poleForSide(poleSide).housingY + 0.15,
      -D.housing.depth / 2 - 0.055,
    ),
  ]);
}

/** Four optical-table guides carry the long cable spans at actual curve points. */
export const microwaveGuideRingScale = 0.05 / (1 - 0.045);
export function microwaveGuides() {
  const sideGuides = ([-1, 1] as const).map((side) => {
    const curve = microwaveCableCurve(side);
    const point = curve.getPoint(0.55);
    return {
      point,
      tangent: curve.getTangent(0.55),
      base: new Vector3(point.x, D.table.y + D.table.height / 2, point.z),
    };
  });
  const curve = vnaCableExtension(1);
  const frontGuides = [1 / 3, 1 / 2].map((t) => {
    const point = curve.getPoint(t);
    return {
      point,
      tangent: curve.getTangent(t),
      base: new Vector3(point.x, D.table.y + D.table.height / 2, -2.4),
    };
  });
  return [...sideGuides, ...frontGuides];
}
