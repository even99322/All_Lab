import { useEffect, type ReactNode } from "react";
import { Dialog } from "../../components/feedback/Dialog";
import { useI18n } from "../../i18n/useI18n";

export function LabViewport({
  title,
  onClose,
  children,
  kind,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  kind: "response" | "dc";
}) {
  const { t } = useI18n();
  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, []);
  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      closeLabel={t("lab.closeExpanded")}
    >
      <div className={`il-page il-enlarged-content il-enlarged-${kind}`}>
        {children}
      </div>
    </Dialog>
  );
}
