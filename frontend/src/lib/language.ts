"use client";

import { useSyncExternalStore } from "react";

export type AppLanguage = "vi" | "en";

export type LocalizedMessage = readonly [vi: string, en: string];

export function localizeMessage(message: LocalizedMessage, language: AppLanguage): string {
  return message[language === "en" ? 1 : 0];
}

const LANGUAGE_CHANGE_EVENT = "classbridge-language-change";

const subscribe = (onStoreChange: () => void) => {
  window.addEventListener("storage", onStoreChange);
  window.addEventListener(LANGUAGE_CHANGE_EVENT, onStoreChange);
  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener(LANGUAGE_CHANGE_EVENT, onStoreChange);
  };
};

const getSnapshot = (): AppLanguage =>
  localStorage.getItem("app_lang") === "en" ? "en" : "vi";

const getServerSnapshot = (): AppLanguage => "vi";

export function useAppLanguage(): AppLanguage {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}

export function setAppLanguage(language: AppLanguage): void {
  localStorage.setItem("app_lang", language);
  document.documentElement.lang = language;
  window.dispatchEvent(
    new CustomEvent(LANGUAGE_CHANGE_EVENT, { detail: language.toUpperCase() }),
  );
}
