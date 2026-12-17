import { CatmullRomCurve3, LineCurve3, Vector3, type Curve } from "three";
import { dimensions as D, conductorTop } from "./dimensions";

export function microwaveCableCurve(side: -1 | 1) {
  const rear = side === 1 ? -1 : 1;
  return new CatmullRomCurve3([
    new Vector3(
      side * (D.waveguide.length / 2 + 0.33),
      D.waveguide.y,
      D.waveguide.z,
    ),
    new Vector3(side * 3.12, -0.12, rear * 0.16),
    new Vector3(side * 3.46, side === 1 ? -0.22 : -0.28, rear * 0.7),
    new Vector3(
      side * 3.55,
      side === 1 ? -0.3 : -0.42,
      rear * (side === 1 ? 1.6 : 1.4),
    ),
    new Vector3(
      side * 3.68,
      side === 1 ? -0.34 : -0.5,
      rear * (side === 1 ? 2.5 : 2.1),
    ),
  ]);
}
/** Shared physical cable curves, connector transitions and the center conductor. */
export function microwaveSignalRoute() {
  const left = microwaveCableCurve(-1);
  left.points.reverse();
  left.updateArcLengths();
  const right = microwaveCableCurve(1);
  const boardLeft = new Vector3(
    -D.waveguide.length / 2,
    conductorTop + 0.023,
    D.waveguide.z,
  );
  const boardRight = new Vector3(
    D.waveguide.length / 2,
    boardLeft.y,
    D.waveguide.z,
  );
  return [
    { curve: left, coreRadius: 0.057, glowRadius: 0.076 },
    {
      curve: new LineCurve3(left.getPoint(1), boardLeft),
      coreRadius: 0.057,
      glowRadius: 0.076,
    },
    {
      curve: new LineCurve3(boardLeft, boardRight),
      coreRadius: 0.017,
      glowRadius: 0.035,
    },
    {
      curve: new LineCurve3(boardRight, right.getPoint(0)),
      coreRadius: 0.057,
      glowRadius: 0.076,
    },
    { curve: right, coreRadius: 0.057, glowRadius: 0.076 },
  ] satisfies {
    curve: Curve<Vector3>;
    coreRadius: number;
    glowRadius: number;
  }[];
}
