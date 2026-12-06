"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAccountSettings } from "@/components/settings/AccountSettings";
import LecturerLayout from "../../../page/giangvien/layoutGV";

/** Vào /giangvien/settings thì mở hộp thoại Cài đặt; đóng xong quay về trang tổng quan. */
export default function Page() {
  const { openSettings } = useAccountSettings();
  const router = useRouter();

  useEffect(() => {
    openSettings(() => router.replace("/giangvien/dashboard"));
  }, [openSettings, router]);

  return <LecturerLayout>{null}</LecturerLayout>;
}
