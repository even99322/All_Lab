import { Link } from "react-router-dom";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import "./auth.css";

/** Shown when sign-in succeeded but the account is not on the allowlist or is disabled. */
export function NoAccessPage() {
  const { locale } = useI18n();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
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
          {copy("This account has no access", "這個帳號沒有使用權限")}
        </h1>
        <p className="auth-lead">
          {copy(
            "You are signed in, but this account is not on the lab list or has been disabled. If you are a lab member, contact lab staff.",
            "你已經登入，但這個帳號不在實驗室名單中，或已被停用。若你是實驗室成員，請聯絡網站工作人員。",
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
