"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { MoreHorizontal } from "lucide-react";
import styles from "./mobile-navigation.module.css";

export default function MobileNavigation({ label, moreLabel, moreText, moreActive, children, more }: {
  label: string; moreLabel: string; moreText: string; moreActive?: boolean;
  children: ReactNode; more: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const nav = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const dismiss = (event: PointerEvent) => {
      if (!nav.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);

  return <nav ref={nav} className={styles.bar} aria-label={label}
    onKeyDown={event => {
      if (event.key !== "Escape" || !open) return;
      setOpen(false);
      toggle.current?.focus();
      event.stopPropagation();
    }}
    onClick={event => {
      if (event.target instanceof Element && event.target.closest("a")) setOpen(false);
    }}>
    {children}
    <button ref={toggle} type="button" aria-label={moreLabel} aria-expanded={open}
      aria-controls={panelId} data-active={moreActive || undefined}
      onClick={() => setOpen(value => !value)}>
      <MoreHorizontal size={20} aria-hidden="true" />
      <span>{moreText}</span>
    </button>
    <div id={panelId} className={styles.more} hidden={!open}
      onClick={event => {
        if (event.target instanceof Element && event.target.closest("button")) setOpen(false);
      }}>
      {more}
    </div>
  </nav>;
}
