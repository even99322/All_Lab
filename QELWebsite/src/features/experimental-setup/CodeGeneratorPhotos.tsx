import { MediaSlot } from "../../components/media/MediaSlot";
import { useI18n } from "../../i18n/useI18n";
import { codeGeneratorPhotos } from "./config/catalog";

export function CodeGeneratorPhotos() {
  const { locale } = useI18n();
  return (
    <div className="setup-code-generators__photos" data-person-slots="3">
      {codeGeneratorPhotos.map((person, i) => (
        <MediaSlot
          key={person.id}
          spec={{
            id: "code-generator-portrait",
            ratio: "portrait",
            image: person.image,
          }}
          label={
            (locale === "zh-TW"
              ? "Code Generator 人物照片 "
              : "Code Generator portrait ") +
            (i + 1)
          }
        />
      ))}
    </div>
  );
}
