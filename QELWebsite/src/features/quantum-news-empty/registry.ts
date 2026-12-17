import { ObservationBox } from "./effects/ObservationBox";
import { VacuumState } from "./effects/VacuumState";
import { ZeroCoupling } from "./effects/ZeroCoupling";
import { Wavefunction } from "./effects/Wavefunction";
import { ResonanceScan } from "./effects/ResonanceScan";
import { PerfectAbsorption } from "./effects/PerfectAbsorption";
import { DarkState } from "./effects/DarkState";
import { Bandgap } from "./effects/Bandgap";
import { Uncertainty } from "./effects/Uncertainty";
import { EnergyTransition } from "./effects/EnergyTransition";
export const effectRegistry = [
  ObservationBox,
  VacuumState,
  ZeroCoupling,
  Wavefunction,
  ResonanceScan,
  PerfectAbsorption,
  DarkState,
  Bandgap,
  Uncertainty,
  EnergyTransition,
] as const;
