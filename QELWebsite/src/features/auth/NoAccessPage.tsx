import { Link, useSearchParams } from "react-router-dom";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import "./auth.css";

/** Shown when sign-in succeeded but the account is not on the allowlist or is disabled. */
export function NoAccessPage() {
  const { locale } = useI18n();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
  const [params] = useSearchParams();
  const role = params.get("why") === "role";
  return (
    <main className="page-main auth-page">
      <section
        className="auth-card auth-card-plain"
        aria-labelledby="no-access-title"
      >
        <span className="auth-icon" aria-hidden="true">
          <Icon name="shield" />
        </span>
        <h1 id="no-access-title">
          {role
            ? copy("This page is for lab staff", "這一頁只有網站工作人員能用")
            : copy("This account has no access", "這個帳號沒有使用權限")}
        </h1>
        <p className="auth-lead">
          {role
            ? copy(
                "You are signed in, but this account cannot open this page. The shared alumni account can edit alumni cards only.",
                "你已經登入，但這個帳號不能開這一頁。校友共用帳號只能改校友卡片。",
              )
            : copy(
                "You are signed in, but this account has graduated to alumni or has been suspended. If you think this is a mistake, contact lab staff.",
                "你已經登入，但這個帳號已轉為校友或已被停權。若有問題請聯絡網站工作人員。",
              )}
        </p>
        <div className="auth-actions">
          <Link className="auth-submit" to={routePaths.login}>
            {copy("Use another account", "換一個帳號登入")}
          </Link>
          <Link className="auth-secondary" to={routePaths.home}>
            {copy("Back to home", "回首頁")}
          </Link>
        </div>
      </section>
    </main>
  );
}
