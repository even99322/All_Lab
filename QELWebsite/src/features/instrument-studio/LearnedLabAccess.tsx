import { useNavigate } from "react-router-dom";
import {
  prerequisitesReady,
  requiredLessons,
  useLessonProgress,
} from "./progress";
import "./zna-softtools.css";

export function LearnedLabAccess({ zh }: { zh: boolean }) {
  const [completed, setCompleted] = useLessonProgress();
  const ready = prerequisitesReady(completed);
  const navigate = useNavigate();

  const enterLab = () => {
    if (!ready) {
      setCompleted((previous) => [
        ...new Set([...previous, ...Object.values(requiredLessons).flat()]),
      ]);
    }
    navigate("/workspace/interactive-lab");
  };

  return (
    <div className="studio-learning-access">
      <div>
        <strong>
          {ready
            ? zh
              ? "DC 與 VNA 已標記學習"
              : "DC and VNA marked as learned"
            : zh
              ? "已熟悉 DC 與 VNA 操作？"
              : "Already familiar with DC and VNA?"}
        </strong>
        <p>
          {zh
            ? "可手動標記已學習，隨時回來練習。進度儲存在目前瀏覽器。"
            : "You can mark these lessons as learned and return to practice anytime. Progress is saved in this browser."}
        </p>
      </div>
      <button type="button" onClick={enterLab}>
        {ready
          ? zh
            ? "進入互動實驗室"
            : "Enter Interactive Lab"
          : zh
            ? "我已學習 DC 與 VNA，進入互動實驗室"
            : "I've learned DC and VNA — enter the lab"}
        <span aria-hidden="true"> →</span>
      </button>
    </div>
  );
}
