import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { LabPrerequisiteGate } from "../instrument-studio/LabPrerequisiteGate";
import { checkLabAccess, type LabAccess } from "./access";
import "./private-lab.css";
import { isLoopbackHost } from "./previewHost";
// Public builds erase this import entirely; a route guard cannot protect static JS.
const Hub = __QEL_PRIVATE_LAB_BUILD__
  ? lazy(() => import("./PrivateLabHub"))
  : null;
const LocalPreview =
  __QEL_LOCAL_LAB_PREVIEW__ || __QEL_SITE_REVIEW_BUILD__
    ? lazy(() => import("./LocalLabPreview"))
    : null;
export function PrivateLabEntry() {
  const { locale } = useI18n();
  if (
    LocalPreview &&
    (__QEL_SITE_REVIEW_BUILD__ || isLoopbackHost(window.location.hostname))
  )
    return (
      <Suspense
        fallback={
          <p role="status">
            {locale === "zh-TW" ? "載入本機實驗室…" : "Loading the local lab…"}
          </p>
        }
      >
        <LocalPreview hosted={__QEL_SITE_REVIEW_BUILD__} />
      </Suspense>
    );
  return <AuthorizedLabEntry />;
}
function AuthorizedLabEntry() {
  const { locale, t } = useI18n(),
    zh = locale === "zh-TW";
  const [attempt, setAttempt] = useState(0),
    [access, setAccess] = useState<LabAccess | "checking">("checking");
  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    let mounted = true;
    checkLabAccess(controller.signal).then((value) => {
      if (mounted) setAccess(value);
    });
    return () => {
      mounted = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [attempt]);
  if (access === "authorized" && Hub)
    return (
      <LabPrerequisiteGate>
        <Suspense
          fallback={
            <p role="status">
              {zh ? "載入成員互動實驗室…" : "Loading the member lab…"}
            </p>
          }
        >
          <Hub />
        </Suspense>
      </LabPrerequisiteGate>
    );
  return (
    <main className="page-main private-lab-access">
      <p className="eyebrow">QEL / MEMBER LEARNING</p>
      <h1>{t("workspace.page.interactiveLab.title")}</h1>
      <section aria-live="polite">
        <h2>
          {access === "checking"
            ? zh
              ? "正在確認存取權限"
              : "Checking access"
            : access === "forbidden"
              ? zh
                ? "目前帳號沒有進入權限"
                : "This account does not have access"
              : zh
                ? "需要授權成員身分"
                : "Authorized membership required"}
        </h2>
        <p>
          {access === "checking"
            ? zh
              ? "由伺服器確認身分與權限。"
              : "Verifying identity and permissions with the server."
            : access === "authorized"
              ? zh
                ? "此公開版本不包含內部互動內容。成員版還需要受保護的部署環境。"
                : "This public build does not contain the internal experience. The member build also requires authenticated hosting."
              : zh
                ? "正式登入服務尚未接通，互動實驗室保持鎖定。學習進度、瀏覽器設定或網址參數都不能代替帳號授權。"
                : "Sign-in is not connected yet, so the lab stays locked. Lesson progress, browser settings and URL parameters do not grant account access."}
        </p>
        <div>
          <Link to={routePaths.research}>
            {zh ? "瀏覽公開研究介紹" : "Read the public research introduction"}
          </Link>
          <button
            type="button"
            disabled={access === "checking"}
            onClick={() => {
              setAccess("checking");
              setAttempt((n) => n + 1);
            }}
          >
            {zh ? "重新確認" : "Check again"}
          </button>
        </div>
      </section>
    </main>
  );
}
