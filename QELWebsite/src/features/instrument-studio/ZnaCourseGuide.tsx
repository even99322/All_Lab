import { vnaLessons, znaGettingStarted, znaUserManual } from "./vnaCourse";
import { vnaProgressPrefix } from "./progress";
export function ZnaCourseGuide({
  lesson,
  task,
  completed,
  zh,
  onSelect,
}: {
  lesson: number;
  task: number;
  completed: readonly string[];
  zh: boolean;
  onSelect: (index: number) => void;
}) {
  const item = vnaLessons[lesson]!;
  const current = item.tasks[task];
  const count = vnaLessons.filter((_, i) =>
    completed.includes(`${vnaProgressPrefix}-${i}`),
  ).length;
  return (
    <section
      className="zna-course"
      aria-label={zh ? "VNA 操作教學" : "VNA operation course"}
      data-lesson={lesson}
      data-task={task}
    >
      <header>
        <h3>{item.title[zh ? 0 : 1]}</h3>
        <strong>
          {count} / {vnaLessons.length} {zh ? "已完成" : "completed"}
        </strong>
      </header>
      <div className="zna-course__task" role="status" aria-live="polite">
        <span>
          {current
            ? `${task + 1} / ${item.tasks.length} · ${current.event === "file-read" ? (zh ? "閱讀說明" : "READ THE GUIDE") : zh ? "跟著光波脈衝操作" : "FOLLOW THE PULSE"}`
            : zh
              ? "這項已完成 ✓"
              : "Lesson complete ✓"}
        </span>
        <p>
          {current?.label[zh ? 0 : 1] ??
            (zh
              ? "可以選擇其他項目再次練習。"
              : "Choose any lesson to practice again.")}
        </p>
      </div>
      <details className="zna-course__details">
        <summary>
          {zh ? "教學項目、說明與手冊" : "Lessons, explanations & manuals"}
        </summary>
        <div
          className="zna-course__steps"
          role="group"
          aria-label={zh ? "教學項目" : "Lessons"}
        >
          {vnaLessons.map((l, i) => (
            <button
              key={i}
              onClick={() => onSelect(i)}
              aria-current={i === lesson ? "step" : undefined}
              aria-label={`${i + 1}. ${l.title[zh ? 0 : 1]}`}
            >
              <span>
                {completed.includes(`${vnaProgressPrefix}-${i}`)
                  ? "✓"
                  : String(i + 1).padStart(2, "0")}
              </span>
              {l.title[zh ? 0 : 1].split(" · ")[0]}
            </button>
          ))}
        </div>
        <p>{item.text[zh ? 0 : 1]}</p>
        <small>
          {zh
            ? "只有成功的操作會計入進度，也可在頁首手動標記已學習。"
            : "Successful actions record practice. You can also mark prior learning at the top of the page."}
        </small>
        <footer>
          <a href={znaGettingStarted} target="_blank" rel="noopener noreferrer">
            {zh
              ? "你提供的 ZNA 入門說明書"
              : "Supplied ZNA Getting Started manual"}{" "}
            ↗
          </a>
          <a
            href={`${znaUserManual}#page=${item.page}`}
            target="_blank"
            rel="noopener noreferrer"
          >
            {zh ? "完整操作手冊" : "Full User Manual"} · p.{item.page} ↗
          </a>
        </footer>
      </details>
    </section>
  );
}
