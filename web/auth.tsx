"use client";
import { FormEvent, useState } from "react";
import {
  BriefcaseBusiness,
  Eye,
  EyeOff,
  UserRound,
  ShieldCheck,
  ArrowRight,
  Check,
  LoaderCircle,
  KeyRound,
} from "lucide-react";
import { motion } from "motion/react";
import { api, Row } from "./api";
import { ErrorBox, Modal } from "./ui";

export const roles = [
  {
    key: "candidate",
    label: "Candidate",
    icon: UserRound,
    info: "Manage your profiles, applications and interviews.",
  },
  {
    key: "recruiter",
    label: "Recruiter",
    icon: BriefcaseBusiness,
    info: "Sign in for your company or institute.",
  },
  {
    key: "hr_manager",
    label: "Moderator",
    icon: ShieldCheck,
    info: "Review jobs and candidates as an evaluator.",
  },
];
const modes = {
  login: "Welcome back",
  register: "Create account",
  forgot: "Reset password",
  verify: "Verify email",
};
export type AuthMode = keyof typeof modes;
export function Auth({
  initial,
  roleIndex,
  onClose,
  login,
}: {
  initial: AuthMode;
  roleIndex: number;
  onClose: () => void;
  login: (r: Row) => void;
}) {
  const [mode, setMode] = useState<AuthMode>(initial),
    [role, pick] = useState(roleIndex);
  const [visible, show] = useState(false),
    [busy, waiting] = useState(false),
    [error, fail] = useState(""),
    [status, note] = useState("");
  const [email, setEmail] = useState(""),
    [token, setCode] = useState(""),
    [requested, sent] = useState(false);
  const registering = mode === "register",
    forgot = mode === "forgot",
    verifying = mode === "verify",
    access = registering || mode === "login";
  const switchMode = (next: AuthMode) => {
    fail("");
    note("");
    setMode(next);
    sent(false);
    setCode("");
    show(false);
  };
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const values = Object.fromEntries(new FormData(e.currentTarget));
    fail("");
    note("");
    waiting(true);
    try {
      if (access) {
        const r = await api(registering ? "/api/auth/register" : "/api/auth/login", "POST", {
          ...values,
          email: email.trim(),
          ...(registering ? { role: roles[role].key } : { expected_role: roles[role].key }),
        });
        if (r.access_token) {
          login(r);
          return;
        }
        switchMode("verify");
        note(r.message);
        setCode(r.development_token || "");
        sent(true);
      } else if (!requested) {
        const r = await api(
          forgot ? "/api/auth/password-reset/request" : "/api/auth/verification/request",
          "POST",
          { email: email.trim() },
        );
        note(r.message);
        setCode(r.development_token || "");
        sent(true);
      } else {
        if (forgot && values.password !== values.confirm) throw Error("The passwords do not match.");
        const r = await api(
          forgot ? "/api/auth/password-reset/confirm" : "/api/auth/verify-email",
          "POST",
          forgot ? { token: token.trim(), new_password: values.password } : { token: token.trim() },
        );
        switchMode("login");
        note(r.message);
      }
    } catch (e: any) {
      fail(e.message);
    } finally {
      waiting(false);
    }
  }
  return (
    <Modal title={modes[mode]} onClose={onClose}>
      <form key={mode + requested} onSubmit={submit} className="stack login-form">
        {access && (
          <>
            <div role="group" className="login-picks" aria-label="Workspace">
              {roles.map(({ key, label, icon: Icon }, i) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => {
                    pick(i);
                    fail("");
                  }}
                  aria-pressed={role === i}
                >
                  <Icon size={20} />
                  {label}
                  {role === i && <Check className="role-check" size={15} />}
                </button>
              ))}
            </div>
            <p className="muted small">{roles[role].info}</p>
          </>
        )}
        {status && (
          <div className="notice" role="status">
            {status}
          </div>
        )}
        {registering && (
          <label className="field">
            Full name
            <input name="full_name" autoComplete="name" required minLength={2} maxLength={160} />
          </label>
        )}
        {(!requested || access) && (
          <label className="field">
            Email address
            <input
              autoComplete="email"
              type="email"
              required
              placeholder="name@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
        )}
        {!access && requested && (
          <label className="field">
            {forgot ? "Reset" : "Verification"} code
            <input
              required
              autoComplete="one-time-code"
              value={token}
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
        )}
        {(access || (requested && forgot)) && (
          <label className="field">
            {forgot ? "New password" : "Password"}
            <span className="pw">
              <input
                name="password"
                required
                type={visible ? "text" : "password"}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                minLength={mode === "login" ? 1 : 10}
                placeholder={mode === "login" ? "Enter password" : "At least 10 characters"}
              />
              <button
                type="button"
                className="icon-btn"
                onClick={() => show(!visible)}
                aria-label={visible ? "Hide password" : "Show password"}
              >
                {visible ? <EyeOff size={17} /> : <Eye size={17} />}
              </button>
            </span>
          </label>
        )}
        {forgot && requested && (
          <label className="field">
            Confirm password
            <input name="confirm" type="password" autoComplete="new-password" required />
          </label>
        )}
        {registering && role !== 0 && (
          <label className="field">
            Institute or company
            <input name="organization" placeholder="Optional" autoComplete="organization" />
          </label>
        )}
        {registering && role === 2 && (
          <label className="field">
            Evaluator invite code
            <input name="invite_code" type="password" autoComplete="off" required />
          </label>
        )}
        <ErrorBox message={error} />
        <motion.button disabled={busy} className="btn primary" whileTap={{ scale: 0.985 }}>
          {busy ? (
            <>
              <LoaderCircle className="spin" />
              Please wait…
            </>
          ) : (
            <>
              {mode === "login"
                ? "Sign in"
                : registering
                  ? "Create account"
                  : !requested
                    ? "Send code"
                    : verifying
                      ? "Verify email"
                      : "Change password"}
              <ArrowRight size={17} />
            </>
          )}
        </motion.button>
        {mode === "login" && (
          <div className="between">
            <button type="button" className="text-btn" onClick={() => switchMode("forgot")}>
              Forgot password?
            </button>
            <button type="button" className="text-btn" onClick={() => switchMode("verify")}>
              Verify email
            </button>
          </div>
        )}
        {!access && (
          <button
            className="text-btn"
            type="button"
            onClick={() => {
              sent(!requested);
              note("");
              fail("");
            }}
          >
            {requested ? "Request another code" : "I already have a code"}
          </button>
        )}
        <div className="divider" />
        <button
          type="button"
          className="text-btn row"
          style={{ justifyContent: "center" }}
          onClick={() => switchMode(mode === "login" ? "register" : "login")}
        >
          <KeyRound size={15} />
          {mode === "login" ? "New here? Create an account" : "Return to sign in"}
        </button>
      </form>
    </Modal>
  );
}
