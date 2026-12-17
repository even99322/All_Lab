import { Link } from "react-router-dom";
import { quantumLessons, quantumProgressPrefix } from "./quantumCourse";
import type { useQuantumCourse } from "./useQuantumCourse";
import "./quantum-course.css";

export function QuantumCourseGuide({
  course,
  zh,
}: {
  course: ReturnType<typeof useQuantumCourse>;
  zh: boolean;
}) {
  const lang = zh ? 0 : 1;
  const prerequisites: Record<string, string> = {
    input: "Input ON",
    output: "Output ON",
    upload: "To Device",
    run: "Run → Waiting",
  };
  const count = quantumLessons.filter((_, i) =>
    course.completed.includes(`${quantumProgressPrefix}-${i}`),
  ).length;
  const label =
    course.target === "session" && course.current?.event !== "session"
      ? zh
        ? "先重新啟動示範，再繼續目前步驟。"
        : "Restart the demo session, then continue this task."
      : course.target === "stop" && course.current?.event !== "stop"
        ? zh
          ? "先按 Stop，再更改目前設定。"
          : "Press Stop before changing the setting."
        : course.target === "channel" && course.current?.key !== "channel"
          ? (zh ? "先切回 " : "First return to ") +
            String(course.channelTarget).toUpperCase() +
            "."
          : course.target &&
              course.target !== course.current?.target &&
              ["input", "output", "upload", "run"].includes(course.target)
            ? (zh ? "先完成前置操作：" : "First restore the prerequisite: ") +
              (prerequisites[course.target] ?? course.target)
            : course.target?.startsWith("tab:")
              ? (zh ? "先開啟 " : "First open ") +
                course.target.slice(4) +
                (zh ? " 分頁。" : ".")
              : course.current?.label[lang];
  return (
    <section
      className="quantum-course"
      aria-label={zh ? "Time Domain 操作教學" : "Time Domain operation course"}
      data-lesson={course.lesson}
      data-task={course.task}
    >
      <header>
        <div>
          <span className="studio-kicker">TIME DOMAIN / SHFQC</span>
          <h3>
            {course.lesson + 1}. {course.item.title[lang]}
          </h3>
        </div>
        <strong>
          {count} / {quantumLessons.length} {zh ? "已完成" : "completed"}
        </strong>
      </header>
      <div className="quantum-course__task" role="status" aria-live="polite">
        <small>
          {course.current
            ? `${course.task + 1} / ${course.item.tasks.length} · ${zh ? "跟著光波脈衝操作" : "FOLLOW THE PULSE"}`
            : zh
              ? "本課操作已完成 ✓"
              : "Lesson complete ✓"}
        </small>
        <p>
          {label ??
            (zh
              ? "可以進入下一課，或選擇其他項目再次練習。"
              : "Continue to the next lesson or choose a lesson to practice again.")}
        </p>
      </div>
      <p className="quantum-course__explanation">{course.item.text[lang]}</p>
      <div className="quantum-course__navigation">
        <a href={course.item.source} target="_blank" rel="noopener noreferrer">
          {zh ? "本課原廠手冊" : "Manufacturer guide"} ↗
        </a>
        <button
          disabled={
            !!course.current || course.lesson === quantumLessons.length - 1
          }
          onClick={() => course.select(course.lesson + 1)}
        >
          {zh ? "下一課" : "Next lesson"} →
        </button>
      </div>
      <details>
        <summary>
          {zh ? "所有教學項目與參考" : "All lessons and references"}
        </summary>
        <p>
          {zh
            ? "切換或重做課程會載入該課的本機起始設定，不會自動算成完成。數字為教學範例。"
            : "Selecting a lesson loads its local starting setup without awarding progress. Values are exercise examples."}
        </p>
        <div className="quantum-course__lessons">
          {quantumLessons.map((item, i) => (
            <button
              key={i}
              aria-current={i === course.lesson ? "step" : undefined}
              onClick={(event) => {
                course.select(i);
                const details = event.currentTarget.closest("details");
                if (details) details.open = false;
              }}
              aria-label={`${i + 1}. ${item.title[lang]}`}
            >
              <span>
                {course.completed.includes(`${quantumProgressPrefix}-${i}`)
                  ? "✓"
                  : String(i + 1).padStart(2, "0")}
              </span>
              {item.title[lang]}
            </button>
          ))}
        </div>
        <footer>
          <a
            href="https://docs.zhinst.com/shfqc_user_manual/"
            target="_blank"
            rel="noopener noreferrer"
          >
            SHFQC {zh ? "完整官方手冊" : "full official manual"} ↗
          </a>
          <Link to="/workspace/videos">
            {zh ? "影片庫：Time Domain" : "Video library: Time Domain"} →
          </Link>
        </footer>
        <small>
          {zh
            ? "以現有SHFQC的共用官方手冊為依據；不假設PLUS、LRT或其他選配。本機進度不等於實機操作認證。"
            : "Based on the shared SHFQC manual; no PLUS, LRT or other options are assumed. Local progress is not hardware certification."}
        </small>
      </details>
    </section>
  );
}
