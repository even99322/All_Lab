import type { TranslationKey } from "../../../i18n/resources";
import type { PartId } from "./dimensions";
import type { StageId } from "./stages";
export const stageCopy: Record<
  StageId,
  { title: TranslationKey; body: TranslationKey }
> = {
  overview: { title: "setup.overviewTitle", body: "setup.overviewBody" },
  magnet: { title: "setup.magnetTitle", body: "setup.magnetBody" },
  assembly: { title: "setup.assemblyTitle", body: "setup.assemblyBody" },
  exploded: { title: "setup.explodedTitle", body: "setup.explodedBody" },
  yig: { title: "setup.yigTitle", body: "setup.yigBody" },
  coupling: { title: "setup.couplingTitle", body: "setup.couplingBody" },
  instruments: {
    title: "setup.instrumentsTitle",
    body: "setup.instrumentsBody",
  },
};
export const partCopy: Record<
  PartId,
  { title: TranslationKey; body: TranslationKey }
> = {
  frame: { title: "setup.frameTitle", body: "setup.frameBody" },
  magnet: { title: "setup.magnetPartTitle", body: "setup.magnetPartBody" },
  upperPole: { title: "setup.upperPoleTitle", body: "setup.upperPoleBody" },
  lowerPole: { title: "setup.lowerPoleTitle", body: "setup.lowerPoleBody" },
  waveguide: { title: "setup.waveguideTitle", body: "setup.waveguideBody" },
  holder: { title: "setup.holderTitle", body: "setup.holderBody" },
  yig: { title: "setup.yigPartTitle", body: "setup.yigPartBody" },
};
export const thesisUrl =
  "https://mspace.lib.umanitoba.ca/bitstream/handle/1993/35346/Rao_Jinwei.pdf";
