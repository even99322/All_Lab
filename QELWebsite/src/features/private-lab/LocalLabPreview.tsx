import { useI18n } from "../../i18n/useI18n";
import PrivateLabHub from "./PrivateLabHub";
import "./local-preview.css";
/** Frontend-only development review. No account/session or learning record is created. */
export default function LocalLabPreview({
  hosted = false,
}: {
  hosted?: boolean;
}) {
  const { locale } = useI18n();
  return (
    <div>
      <p
        className="page-main local-lab-preview-notice"
        data-local-preview={hosted ? undefined : "qel-local-lab-preview"}
        data-site-review={hosted ? "qel-site-review-preview" : undefined}
      >
        {hosted
          ? locale === "zh-TW"
            ? "開發預覽"
            : "Development preview"
          : locale === "zh-TW"
            ? "本機開發預覽"
            : "Local development preview"}
      </p>
      <PrivateLabHub />
    </div>
  );
}
