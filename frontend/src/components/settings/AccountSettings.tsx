"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { setAppLanguage, type AppLanguage } from "@/lib/language";
import { useStoredSession } from "@/lib/session";
import api from "@/services/api";
import SettingsDialog from "./SettingsDialog";

type Preferences = {
  language: AppLanguage;
  theme: "light" | "dark";
  notifications: boolean;
  sound: boolean;
};

const defaults: Preferences = { language: "vi", theme: "light", notifications: true, sound: false };
const endpoint = "/auth/account/settings";
const storageKey = (identity: string) => "classbridge:account-settings:" + identity;

function readDevicePreferences(identity: string): Preferences {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey(identity)) || "{}");
    return {
      language: (saved.language ?? localStorage.getItem("app_lang")) === "en" ? "en" : "vi",
      theme: saved.theme === "dark" ? "dark" : "light",
      notifications: saved.notifications !== false,
      sound: saved.sound === true,
    };
  } catch {
    return defaults;
  }
}
type SettingsContext = {
  preferences: Preferences;
  available: boolean;
  openSettings: (onClose?: () => void) => void;
  update: (changes: Partial<Preferences>) => Promise<void>;
  playSound: () => void;
};
const Context = createContext<SettingsContext>({
  preferences: defaults, available: false, openSettings: () => {}, update: async () => {}, playSound: () => {},
});

export const useAccountSettings = () => useContext(Context);

export default function AccountSettings({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const session = useStoredSession();
  const role = session?.user.role;
  const identity = role && ["sinh_vien", "student", "giang_vien"].includes(role)
    ? role + ":" + session?.user.email?.toLowerCase()
    : "";
  const [account, setAccount] = useState<{ identity: string; preferences: Preferences } | null>(null);
  const accountRef = useRef(account);
  const languageRevision = useRef(0);
  const languageSave = useRef<Promise<unknown>>(Promise.resolve());
  const [dialogIdentity, setDialogIdentity] = useState("");
  const [loadError, setLoadError] = useState(false);
  const [retry, setRetry] = useState(0);
  const closeAction = useRef<(() => void) | undefined>(undefined);
  const audio = useRef<AudioContext | null>(null);
  const lastSound = useRef(0);
  const identityRef = useRef(identity);
  useEffect(() => { identityRef.current = identity; }, [identity, pathname]);

  const loaded = !!identity && account?.identity === identity;
  const preferences = loaded ? account.preferences : defaults;

  useEffect(() => {
    if (!identity) return;
    const controller = new AbortController();
    const version = languageRevision.current;
    const initial = { identity, preferences: readDevicePreferences(identity) };
    accountRef.current = initial;
    const initialize = window.setTimeout(() => {
      if (accountRef.current === initial) setAccount(initial);
    }, 0);
    void api.get<{ language: AppLanguage }>(endpoint, { signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        if (data.language !== "vi" && data.language !== "en") throw new Error("Invalid account language");
        setLoadError(false);
        const current = accountRef.current;
        if (current?.identity === identity && version === languageRevision.current) {
          const next = { identity, preferences: { ...current.preferences, language: data.language } };
          accountRef.current = next;
          setAccount(next);
        }
      })
      .catch(() => { if (!controller.signal.aborted) setLoadError(true); });
    return () => {
      window.clearTimeout(initialize);
      controller.abort();
    };
  }, [identity, retry]);

  useEffect(() => {
    if (identity) document.documentElement.dataset.theme = preferences.theme;
    else delete document.documentElement.dataset.theme;
    return () => { delete document.documentElement.dataset.theme; };
  }, [identity, preferences.theme]);

  useEffect(() => {
    if (loaded && localStorage.getItem("app_lang") !== preferences.language) {
      setAppLanguage(preferences.language);
    }
  }, [loaded, preferences.language]);

  const prepareSound = () => {
    try {
      audio.current ??= new AudioContext();
      void audio.current.resume().catch(() => {});
    } catch {
      // Some browsers or devices disable audio output.
    }
  };

  useEffect(() => {
    if (!identity || !preferences.sound || !preferences.notifications) return;
    window.addEventListener("pointerdown", prepareSound, { once: true });
    window.addEventListener("keydown", prepareSound, { once: true });
    return () => {
      window.removeEventListener("pointerdown", prepareSound);
      window.removeEventListener("keydown", prepareSound);
    };
  }, [identity, preferences.sound, preferences.notifications]);

  const playSound = useCallback(() => {
    const context = audio.current;
    if (!preferences.sound || !preferences.notifications || context?.state !== "running") return;
    if (Date.now() - lastSound.current < 800) return;
    lastSound.current = Date.now();
    const tone = context.createOscillator();
    const gain = context.createGain();
    const start = context.currentTime;
    tone.frequency.value = 720;
    gain.gain.setValueAtTime(0.07, start);
    gain.gain.exponentialRampToValueAtTime(0.001, start + 0.18);
    tone.connect(gain).connect(context.destination);
    tone.start(start);
    tone.stop(start + 0.18);
  }, [preferences.notifications, preferences.sound]);

  const update = async (changes: Partial<Preferences>) => {
    if (!loaded) throw new Error("Settings unavailable");
    if (changes.sound === true || (changes.notifications === true && preferences.sound)) prepareSound();
    if (changes.language) {
      const version = ++languageRevision.current;
      const request = languageSave.current.catch(() => {}).then(() => {
        if (identity !== identityRef.current) throw new Error("Account changed");
        return api.patch<{ language: AppLanguage }>(endpoint, { language: changes.language });
      });
      languageSave.current = request;
      const { data } = await request;
      if (version !== languageRevision.current) return;
      changes = { ...changes, language: data.language };
    }
    const current = accountRef.current;
    if (identity !== identityRef.current || current?.identity !== identity) return;
    const next = { identity, preferences: { ...current.preferences, ...changes } };
    localStorage.setItem(storageKey(identity), JSON.stringify(next.preferences));
    accountRef.current = next;
    setAccount(next);
  };

  const openSettings = useCallback((onClose?: () => void) => {
    if (!identity) return;
    closeAction.current = onClose;
    setDialogIdentity(identity);
  }, [identity]);

  function closeSettings() {
    setDialogIdentity("");
    const onClose = closeAction.current;
    closeAction.current = undefined;
    onClose?.();
  }

  return (
    <Context.Provider value={{ preferences, available: loaded, openSettings, update, playSound }}>
      {children}
      {identity && dialogIdentity === identity && <SettingsDialog
        onClose={closeSettings}
        loadError={loadError}
        retry={() => { setLoadError(false); setRetry(value => value + 1); }}
      />}
    </Context.Provider>
  );
}
