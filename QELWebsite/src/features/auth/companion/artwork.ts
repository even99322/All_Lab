import { lazy } from "react";

export const artwork = {
  qubi: lazy(() => import("./art/Qubi")),
  pola: lazy(() => import("./art/Pola")),
  spin: lazy(() => import("./art/Spin")),
  enti: lazy(() => import("./art/Enti")),
};
