"use client";

import Link from "next/link";
import MobileNavigation from "@/components/shell/MobileNavigation";
import { usePathname } from "next/navigation";
import { useAppLanguage } from "../../lib/language";
import { PRIMARY_ITEMS } from "./sidebar";

const quickLinks = {
  "/giangvien/dashboard": { vi: "Tổng quan", en: "Overview" },
  "/giangvien/classes": { vi: "Lớp học", en: "Classes" },
  "/giangvien/classroom": { vi: "Phòng học", en: "Classroom" },
  "/giangvien/qna": { vi: "Chat & Q&A", en: "Chat & Q&A" },
};

export default function LecturerBottomNav() {
  const language = useAppLanguage();
  const pathname = usePathname() || "";
  const isActive = href => pathname === href || pathname.startsWith(href + "/") ||
    (href === "/giangvien/qna" && pathname === "/dashboard/teacher");
  const moreActive = PRIMARY_ITEMS.some(({ href }) => !quickLinks[href] && isActive(href));

  function renderLink({ label, href, icon: Icon }, compact = false) {
    return <Link key={href} href={href} title={label[language]} aria-current={isActive(href) ? "page" : undefined}>
      <Icon size={20} aria-hidden="true" />
      <span>{compact ? quickLinks[href][language] : label[language]}</span>
    </Link>;
  }

  return <MobileNavigation
    label={language === "vi" ? "Điều hướng giảng viên" : "Lecturer navigation"}
    moreLabel={language === "vi" ? "Thêm điều hướng" : "More navigation"}
    moreText={language === "vi" ? "Thêm" : "More"}
    moreActive={moreActive}
    more={PRIMARY_ITEMS.map(item => renderLink(item))}>
    {PRIMARY_ITEMS.filter(({ href }) => quickLinks[href]).map(item => renderLink(item, true))}
  </MobileNavigation>;
}
