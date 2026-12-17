import { useI18n } from "../../i18n/useI18n";
export function PublicNewsNotice() {
  const { t } = useI18n();
  return (
    <p className="announcement-public-notice">
      {t("announcements.publicPreview")}
    </p>
  );
}
