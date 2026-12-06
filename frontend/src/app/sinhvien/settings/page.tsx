"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAccountSettings } from "@/components/settings/AccountSettings";
import Layout from "@/components/shell/layout";
import { useStoredSession } from "@/lib/session";

/** Vào /sinhvien/settings thì mở hộp thoại Cài đặt; đóng xong quay về trang chủ sinh viên. */
export default function Page() {
  const { openSettings } = useAccountSettings();
  const router = useRouter();
  const session = useStoredSession();

  useEffect(() => {
    openSettings(() => router.replace("/sinhvien"));
  }, [openSettings, router]);

  return <Layout user={session?.user}>{null}</Layout>;
}
