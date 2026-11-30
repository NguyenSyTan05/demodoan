"use client";

import { usePathname } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import Footer from "./footer";
import "./site-shell.css";

type Language = "vi" | "en";

function subscribeToLanguage(onStoreChange: () => void) {
  window.addEventListener("storage", onStoreChange);
  window.addEventListener("classbridge-language-change", onStoreChange);
  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener("classbridge-language-change", onStoreChange);
  };
}

function getLanguageSnapshot(): Language {
  return localStorage.getItem("app_lang") === "en" ? "en" : "vi";
}

function getServerLanguageSnapshot(): Language {
  return "vi";
}

export default function SiteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const isClassroom = pathname === "/room" || pathname.startsWith("/room/");
  const language = useSyncExternalStore(
    subscribeToLanguage,
    getLanguageSnapshot,
    getServerLanguageSnapshot,
  );

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  return (
    <div className={isClassroom ? "classbridge-site-shell classbridge-site-shell--room" : "classbridge-site-shell"}>
      {children}
      {!isClassroom && <Footer language={language} />}
    </div>
  );
}
