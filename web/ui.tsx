"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { motion, animate, useReducedMotion } from "motion/react";
import { AlertCircle, Layers3, Inbox, X } from "lucide-react";
export function Brand() {
  return (
    <span className="brand">
      <span className="brand-icon">
        <Layers3 strokeWidth={2.3} size={23} />
      </span>
      Recruitment Copilot
    </span>
  );
}
export function PageTitle({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <header className="between page-title">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </div>
      {action}
    </header>
  );
}
export function Badge({
  children,
  tone = "gray",
}: {
  children: ReactNode;
  tone?: "gray" | "green" | "blue" | "gold" | "red";
}) {
  return <span className={"badge " + tone}>{children}</span>;
}
export function Empty({ title, text, action }: { title: string; text?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rc-empty">
      <Inbox size={26} />
      <h3>{title}</h3>
      {text && <p className="muted">{text}</p>}
      {action}
    </div>
  );
}
export function Loading() {
  return (
    <div aria-label="Loading" role="status" className="stack rc-loader">
      <div />
      <div />
      <div />
    </div>
  );
}
export function ErrorBox({ message }: { message?: string | null }) {
  return message ? (
    <div className="error row" role="alert">
      <AlertCircle size={18} />
      {message}
    </div>
  ) : null;
}
export function Count({ value }: { value: number }) {
  const reduced = useReducedMotion(),
    [n, setN] = useState(0);
  useEffect(() => {
    if (reduced) {
      setN(value);
      return;
    }
    const a = animate(0, value, {
      duration: 0.62,
      ease: "easeOut",
      onUpdate: (v) => setN(Math.round(v)),
    });
    return () => a.stop();
  }, [value, reduced]);
  return (
    <span className="rc-count" aria-label={String(value)}>
      {n}
    </span>
  );
}
export function Meter({ value }: { value: number }) {
  const v = Math.min(Math.max(value || 0, 0), 100);
  return (
    <div
      className="rc-meter"
      role="meter"
      aria-label="Progress"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={v}
    >
      <motion.div
        initial={{ scaleX: 0 }}
        animate={{ scaleX: v / 100 }}
        transition={{ duration: 0.55 }}
      />
    </div>
  );
}
export function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="rc-modal"
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <div className="rc-modal-content">
        <div className="between modal-heading">
          <h2>{title}</h2>
          <button type="button" className="icon-btn" aria-label="Close dialog" onClick={onClose}>
            <X size={21} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
