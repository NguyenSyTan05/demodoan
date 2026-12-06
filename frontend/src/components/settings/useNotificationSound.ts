"use client";

import { useEffect, useRef } from "react";
import { useAccountSettings } from "./AccountSettings";

export function useNotificationSound(ids: string[] | null) {
  const { preferences, playSound } = useAccountSettings();
  const previous = useRef<Set<string> | null>(null);
  const snapshot = ids ? JSON.stringify(ids) : null;

  useEffect(() => {
    if (snapshot === null || !preferences.notifications || !preferences.sound) {
      previous.current = null;
      return;
    }
    const current = new Set<string>(JSON.parse(snapshot));
    if (previous.current && [...current].some(id => !previous.current?.has(id))) playSound();
    previous.current = current;
  }, [snapshot, preferences.notifications, preferences.sound, playSound]);
}
