import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../../i18n/useI18n";
import { LearnedLabAccess } from "./LearnedLabAccess";
import {
  useLessonProgress,
  prerequisitesReady,
  prerequisiteCounts,
  requiredLessons,
} from "./progress";
import "./zna-softtools.css";
export function LabPrerequisiteGate({ children }: { children: ReactNode }) {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const [progress] = useLessonProgress();
  if (prerequisitesReady(progress)) return children;
  const counts = prerequisiteCounts(progress);
  return (
    <section className="lab-prerequisites">
      <span className="studio-kicker">QEL ACADEMY / BEFORE THE LAB</span>
      <h1>{t("workspace.page.interactiveLab.title")}</h1>
      <p>
        {zh
          ? "先熟悉儀器，再開始探索。"
          : "Get to know the instruments before exploring."}
      </p>
      <p>
        {zh
          ? "可以先完成「儀器與操作規範」中的 DC 與 VNA 教學；已學習過則可直接手動標記，進入實驗室。"
          : "Complete the DC and VNA lessons in Instruments & Operation, or mark them as learned if you are already familiar with them."}
      </p>
      <LearnedLabAccess zh={zh} />
      <div className="lab-prerequisites__cards">
        {(["dc", "vna"] as const).map((id) => (
          <Link key={id} to={`/workspace/equipment?instrument=${id}`}>
            <span>{id === "dc" ? "01 / DC · GS200" : "02 / VNA · ZNA"}</span>
            <h2>
              {id === "dc"
                ? zh
                  ? "電流源操作規範"
                  : "Current source operation"
                : zh
                  ? "VNA 操作教學"
                  : "VNA operation"}
            </h2>
            <strong>
              {counts[id]} / {requiredLessons[id].length}{" "}
              {counts[id] === requiredLessons[id].length ? "✓" : "→"}
            </strong>
            <progress
              value={counts[id]}
              max={requiredLessons[id].length}
              aria-label={id.toUpperCase()}
            />
          </Link>
        ))}
      </div>
      <small>
        {zh
          ? "進度儲存在目前瀏覽器；這是學習進度提醒，並非帳號授權或實機操作認證。"
          : "Progress is stored in this browser. This learning prerequisite is not account authorization or hardware certification."}
      </small>
    </section>
  );
}
