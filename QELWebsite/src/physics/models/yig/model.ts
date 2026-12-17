import {
  llgAnalytic,
  llgNumeric,
  kittel,
  cavityEvolution,
  cavityEigenfrequencies,
  cavityResponse,
  type LlgConfig,
  type KittelConfig,
  type CavityConfig,
} from "./solver.ts";
import { deepFreeze } from "../../core/types.ts";
import { revision } from "../../core/network.ts";
import { PhysicsInputError } from "../../core/errors.ts";
import type { Vector2 } from "../../core/matrix.ts";
export type YigRequest =
  | (LlgConfig & Readonly<{ kind: "llg"; time: number; steps?: number }>)
  | (KittelConfig & Readonly<{ kind: "kittel"; configRevision: number }>)
  | (CavityConfig &
      Readonly<{
        kind: "cavity";
        time: number;
        initial: Vector2;
        probeOmega?: number;
        input?: Vector2;
      }>);
export function solveYig(q: YigRequest) {
  revision(q.configRevision);
  switch (q.kind) {
    case "llg":
      return deepFreeze({
        modelId: "qel.yig.static-field.llg",
        configRevision: q.configRevision,
        analytic: llgAnalytic(q, q.time),
        numerical:
          q.steps === undefined ? null : llgNumeric(q, q.time, q.steps),
        limitations: [
          "Constant field macrospin; no spatial spin waves; RK4 does not project away norm drift",
        ],
      });
    case "kittel":
      return deepFreeze({
        modelId: "qel.yig.ellipsoid.kittel",
        configRevision: q.configRevision,
        ...kittel(q),
      });
    case "cavity":
      if ((q.probeOmega === undefined) !== (q.input === undefined))
        throw new PhysicsInputError(
          "Driven response requires both probeOmega and input",
        );
      return deepFreeze({
        modelId: "qel.yig.cavity-magnon.passive",
        configRevision: q.configRevision,
        ...cavityEigenfrequencies(q),
        evolution: cavityEvolution(q, q.initial, q.time),
        response:
          q.probeOmega === undefined
            ? null
            : cavityResponse(q, q.probeOmega, q.input!),
        limitations: [
          "Linear passive two-mode model, not a full magnetization field",
          "Modal norm is not exact energy for detuned modes",
          "Singular driven dark-state response rejects rather than adding epsilon loss",
        ],
      });
    default:
      throw new PhysicsInputError("Unknown YIG submodel");
  }
}
