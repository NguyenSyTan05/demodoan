"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { classJoinCode } from "./class-join";
import { getStoredSession } from "./session";

type StoredUser = { role?: string; full_name?: string; email?: string };

/** Chỉ render children khi đã đăng nhập đúng vai trò; ngược lại chuyển về /login. */
export function RoleGuard({
  roles,
  children,
}: {
  roles: string[];
  children: (user: StoredUser) => ReactNode;
}) {
  const router = useRouter();
  const [user, setUser] = useState<StoredUser | null>(null);
  const roleKey = roles.join(",");

  useEffect(() => {
    const joinCode = window.location.pathname === "/sinhvien"
      ? classJoinCode(window.location.search)
      : null;
    try {
      const stored = JSON.parse(localStorage.getItem("user") || "null");
      const token = localStorage.getItem("token");
      if (stored && token && roleKey.split(",").includes(stored.role) && (!joinCode || getStoredSession())) {
        setUser(stored);
        return;
      }
    } catch {
      /* dữ liệu hỏng -> coi như chưa đăng nhập */
    }
    router.replace(joinCode ? `/login?join=${encodeURIComponent(joinCode)}` : "/login");
  }, [roleKey, router]);

  return user ? <>{children(user)}</> : null;
}
