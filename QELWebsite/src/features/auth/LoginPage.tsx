import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { Brand } from "../../layouts/Brand";
import { routePaths } from "../../routes/routeDefinitions";
import { ALUMNI_ACCOUNT, hubAuth, type AuthConnector } from "./authConnector";
import { safeNext, useSession } from "./session";
import { CompanionPerch } from "./companion/CompanionPerch";
import { companionDefinitions, type CompanionId } from "./companion/manager";
import type { CompanionFocus } from "./companion/state";
import {
  FIRST_COOLDOWN_MS,
  MAX_FAILURES,
  cooldownFor,
  attemptsLeft,
  formatCountdown,
  freshLock,
  isLocked,
  loadLock,
  recordFailure,
  remainingMs,
  saveLock,
  type LockState,
} from "./lockout";
import "./auth.css";
import "./login-perch.css";

/** Sign-in screen only; who may enter is decided by the account backend. */
export function LoginPage({ auth = hubAuth }: { auth?: AuthConnector }) {
  const { locale } = useI18n();
  const session = useSession();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
  const navigate = useNavigate();
  const id = useId();
  const [account, setAccount] = useState("");
  const [password, setPassword] = useState("");
  const [reveal, setReveal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [help, setHelp] = useState(false);
  const [focus, setFocus] = useState<CompanionFocus>("none");
  const exitCompanion = useRef<(() => void) | null>(null);
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  const preferred = companionDefinitions.find(
    (c) => c.id === params.get("companion"),
  )?.id as CompanionId | undefined;
  const [lock, setLock] = useState<LockState>(() =>
    // ?preview=lock shows a 30 s cool-down without counting real attempts
    params.get("preview") === "lock"
      ? { failures: 0, strikes: 1, lockedUntil: Date.now() + FIRST_COOLDOWN_MS }
      : loadLock(),
  );
  const [now, setNow] = useState(() => Date.now());
  const locked = isLocked(lock, now);
  useEffect(() => {
    if (!locked) return;
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(tick);
  }, [locked]);
  const lockedMessage = copy(
    `${MAX_FAILURES} wrong attempts in a row. This device can try again in`,
    `連續輸入錯誤 ${MAX_FAILURES} 次，這台裝置需要冷靜一下，`,
  );

  const handle = (result: Awaited<ReturnType<AuthConnector["signIn"]>>) => {
    setBusy(false);
    if (result.ok) {
      saveLock(freshLock());
      exitCompanion.current?.();
      const next = safeNext(params.get("next"));
      if (next?.startsWith("/api/"))
        window.location.assign(next); // a lab file
      else
        navigate(
          next ??
            // The shared alumni account has one task: its alumni cards.
            (result.user?.role === "alumni"
              ? routePaths.workspaceAlumni
              : routePaths.workspaceDashboard),
        );
      return;
    }
    if (result.reason === "not-allowed") {
      navigate(routePaths.noAccess);
      return;
    }
    if (result.reason === "invalid") {
      const at = Date.now();
      const next = recordFailure(lock, at);
      saveLock(next);
      setLock(next);
      setNow(at);
      setError(
        isLocked(next, at)
          ? ""
          : copy(
              `Account or password is incorrect. ${attemptsLeft(next)} attempt(s) left before a cool-down.`,
              `帳號或密碼不正確。再錯 ${attemptsLeft(next)} 次就會暫停登入。`,
            ),
      );
      return;
    }
    setError(
      result.reason === "locked"
        ? copy(
            "Too many attempts. Wait a few minutes and try again.",
            "嘗試次數太多，請過幾分鐘再試。",
          )
        : copy(
            "Sign-in is not connected yet (local preview).",
            "登入服務尚未接上（本機預覽），目前還不能登入。",
          ),
    );
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!account.trim() || !password || busy || locked) return;
    setBusy(true);
    setError("");
    handle(await auth.signIn(account.trim(), password));
  };
  const google = async () => {
    if (locked) return;
    setBusy(true);
    setError("");
    handle(await auth.signInWithGoogle());
  };

  return (
    <main className="page-main auth-page login-page">
      <CompanionPerch
        signals={{
          focus,
          visiblePassword: reveal,
          feedback: busy ? "waiting" : error ? "failure" : "idle",
          locked,
        }}
        preferred={preferred}
        exitRef={exitCompanion}
        lock={
          locked
            ? {
                progress:
                  1 -
                  remainingMs(lock, now) /
                    cooldownFor(Math.max(0, lock.strikes - 1)),
                countdown: formatCountdown(remainingMs(lock, now)),
              }
            : undefined
        }
      >
        <section className="auth-card" aria-labelledby={`${id}-title`}>
          <Brand className="auth-brand" />
          <div className="auth-heading">
            <h1 id={`${id}-title`}>
              {copy("Sign in to the lab workspace", "登入實驗室工作區")}
            </h1>
            <p className="auth-lead">
              {copy(
                "Only members added by lab staff can sign in.",
                "只有網站工作人員加入名單的成員可以登入。",
              )}
            </p>
          </div>
          <p className="auth-preview">
            <Icon name="shield" />
            {session.status === "unavailable"
              ? copy(
                  "Preview: the sign-in service is not connected yet.",
                  "預覽：登入服務尚未接上。",
                )
              : copy(
                  "Use your lab account (the paper library account).",
                  "請用實驗室帳號（論文庫的帳號）登入。",
                )}
          </p>

          {locked && (
            <div className="auth-lock" role="status">
              <strong>{copy("Sign-in paused", "暫停登入")}</strong>
              <span>
                {lockedMessage}{" "}
                <time aria-live="off">
                  {formatCountdown(remainingMs(lock, now))}
                </time>{" "}
                {copy("", "後再試。")}
              </span>
            </div>
          )}

          {auth.methods.google && (
            <>
              <button
                type="button"
                className="auth-google"
                disabled={busy || locked}
                onClick={google}
              >
                <span aria-hidden="true">G</span>
                {copy("Continue with Google", "使用 Google 帳號登入")}
              </button>
              {auth.methods.password && (
                <p className="auth-divider">
                  <span>{copy("or", "或")}</span>
                </p>
              )}
            </>
          )}

          {auth.methods.password && (
            <form className="auth-form" onSubmit={submit} noValidate>
              <fieldset className="auth-fields" disabled={locked}>
                <label data-companion-account="" data-lock-field="">
                  {copy("Account or email", "帳號或 Email")}
                  <input
                    type="text"
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    value={account}
                    onFocus={() => setFocus("account")}
                    onBlur={() => setFocus("none")}
                    onChange={(e) => {
                      setAccount(e.target.value);
                      setError("");
                    }}
                  />
                </label>
                <label data-lock-field="">
                  {copy("Password", "密碼")}
                  <span className="auth-password">
                    <input
                      type={reveal ? "text" : "password"}
                      autoComplete="current-password"
                      value={password}
                      onFocus={() => setFocus("password")}
                      onBlur={() => setFocus("none")}
                      onChange={(e) => {
                        setPassword(e.target.value);
                        setError("");
                      }}
                    />
                    <button
                      type="button"
                      aria-pressed={reveal}
                      aria-label={copy("Show password", "顯示密碼")}
                      onClick={() => setReveal((r) => !r)}
                    >
                      <Icon name="eye" />
                    </button>
                  </span>
                </label>
              </fieldset>
              {error && (
                <p className="auth-error" role="alert">
                  {error}
                </p>
              )}
              <button
                type="submit"
                className="auth-submit"
                data-lock-button=""
                disabled={!account.trim() || !password || busy || locked}
              >
                {busy
                  ? copy("Signing in…", "登入中…")
                  : locked
                    ? copy("Paused", "暫停中")
                    : copy("Sign in", "登入")}
              </button>
            </form>
          )}
          {!auth.methods.password && error && (
            <p className="auth-error" role="alert">
              {error}
            </p>
          )}

          <button
            type="button"
            className="auth-link"
            aria-expanded={help}
            aria-controls={`${id}-help`}
            onClick={() => setHelp((h) => !h)}
          >
            {copy("Forgot password?", "忘記密碼？")}
          </button>
          <div id={`${id}-help`} className="auth-help" hidden={!help}>
            <p>
              {copy(
                "Members: reset it with the email you registered once the service is connected.",
                "在學成員：登入服務接上後，可用登記的 Email 重設密碼。",
              )}
            </p>
            <p>
              {copy(
                `Shared alumni account (${ALUMNI_ACCOUNT}): there is no self-service reset. Ask lab staff.`,
                `校友共用帳號（${ALUMNI_ACCOUNT}）：不提供忘記密碼，請聯絡網站工作人員重設。`,
              )}
            </p>
          </div>

          <footer className="auth-footer">
            <p>
              {copy(
                "No account? Give your email to lab staff to be added.",
                "還沒有帳號？請把 Email 交給網站工作人員加入名單。",
              )}
            </p>
            <Link to={routePaths.home}>{copy("Back to home", "回首頁")}</Link>
          </footer>
        </section>
      </CompanionPerch>
    </main>
  );
}
