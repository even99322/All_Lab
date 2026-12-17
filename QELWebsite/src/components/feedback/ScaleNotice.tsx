import { useI18n } from "../../i18n/useI18n";

/**
 * Shown wherever lab instruments are drawn or modelled: the models are sized
 * for legibility, so their relative proportions differ greatly from the real
 * equipment. One wording site-wide (common.scaleNotice).
 */
export function ScaleNotice({ className }: { className?: string }) {
  const { t } = useI18n();
  return (
    <p className={"scale-notice" + (className ? " " + className : "")}>
      {t("common.scaleNotice")}
    </p>
  );
}
