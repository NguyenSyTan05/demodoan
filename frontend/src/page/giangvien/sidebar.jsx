"use client";

import { useState } from "react";
import { NavLink, useNavigate } from "@/lib/router-compat";
import {
  BookOpen,
  CalendarDays,
  ChevronLeft,
  FileText,
  Grid2x2,
  LayoutDashboard,
  LogOut,
  Menu,
  MessagesSquare,
  Presentation,
  Settings,
} from "lucide-react";
import authService from "../../services/auth.service";
import { useAppLanguage } from "../../lib/language";
import styles from "./sidebar.module.css";

export const PRIMARY_ITEMS = [
  {
    label: { vi: "Tổng quan", en: "Dashboard" },
    href: "/giangvien/dashboard",
    icon: LayoutDashboard,
  },
  {
    label: { vi: "Lớp của tôi", en: "My Classes" },
    href: "/giangvien/classes",
    icon: BookOpen,
  },
  {
    label: { vi: "Lịch dạy của tôi", en: "My teaching schedule" },
    href: "/giangvien/lichhoc",
    icon: CalendarDays,
  },
  {
    label: { vi: "Phòng học", en: "Classroom" },
    href: "/giangvien/classroom",
    icon: Presentation,
  },
  {
    label: { vi: "Chat and Q&A", en: "Chat and Q&A" },
    href: "/giangvien/qna",
    icon: MessagesSquare,
  },
  {
    label: { vi: "Tài liệu & Tóm tắt AI", en: "Materials & AI summaries" },
    href: "/giangvien/lesson-summaries",
    icon: FileText,
  },
  {
    label: { vi: "Tổng kết & Bản đồ nhiệt", en: "Session Summary & Heatmap" },
    href: "/giangvien/summary",
    icon: Grid2x2,
  },
];

export default function LecturerSidebar({
  isMobileMenuOpen = false,
  onClose = () => {},
}) {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const navigate = useNavigate();
  const language = useAppLanguage();
  const text = language === "vi"
    ? { nav: "Điều hướng giảng viên", settings: "Cài đặt", logout: "Đăng xuất", home: "Về trang tổng quan", collapse: "Thu gọn menu", expand: "Mở rộng menu" }
    : { nav: "Lecturer navigation", settings: "Settings", logout: "Log out", home: "Go to dashboard", collapse: "Collapse menu", expand: "Expand menu" };

  function handleLogout() {
    authService.logout();
    navigate("/login", { replace: true });
  }

  const renderItem = ({ label, href, icon: Icon, end }) => (
    <NavLink
      key={href}
      to={href}
      end={end}
      onClick={onClose}
      className={({ isActive }) =>
        `${styles.navItem} ${isActive ? styles.navItemActive : ""}`
      }
      title={isCollapsed ? label[language] : undefined}
    >
      <Icon size={18} aria-hidden="true" />
      <span className={styles.navLabel}>{label[language]}</span>
    </NavLink>
  );

  return (
    <>
      {isMobileMenuOpen && (
        <button
          type="button"
          className={styles.sidebarBackdrop}
          aria-label={language === "vi" ? "Đóng menu" : "Close menu"}
          onClick={onClose}
        />
      )}
      <aside
        className={`${styles.sidebar} ${
          isCollapsed ? styles.sidebarCollapsed : ""
        } ${isMobileMenuOpen ? styles.sidebarMobileOpen : ""}`}
        aria-label={text.nav}
        aria-hidden={!isMobileMenuOpen && undefined}
      >
        <div className={styles.sidebarHeaderToggle}>
          <button
            type="button"
            className={styles.sidebarBrandButton}
            onClick={() => {
              setIsCollapsed((collapsed) => !collapsed);
              onClose();
            }}
            aria-label={isCollapsed ? text.expand : text.collapse}
            title={isCollapsed ? text.expand : text.collapse}
          >
            {!isCollapsed && <span className={styles.sidebarBrand}>ClassBridge</span>}
          </button>
          <button
            type="button"
            className={styles.sidebarCollapseToggle}
            aria-label={isCollapsed ? text.expand : text.collapse}
            aria-expanded={!isCollapsed}
            onClick={() => setIsCollapsed((collapsed) => !collapsed)}
          >
            {isCollapsed ? (
              <Menu size={20} aria-hidden="true" />
            ) : (
              <ChevronLeft size={20} aria-hidden="true" />
            )}
          </button>
        </div>

        <nav className={styles.navMenu} aria-label={text.nav}>
          {PRIMARY_ITEMS.map(renderItem)}
        </nav>

        <div className={styles.sidebarFooter}>
          <NavLink
            to="/giangvien/settings"
            onClick={onClose}
            className={({ isActive }) =>
              `${styles.navItem} ${isActive ? styles.navItemActive : ""}`
            }
            title={isCollapsed ? text.settings : undefined}
          >
            <Settings size={18} aria-hidden="true" />
            <span className={styles.navLabel}>{text.settings}</span>
          </NavLink>
          <button
            type="button"
            className={`${styles.navItem} ${styles.navLogout}`}
            onClick={handleLogout}
            title={isCollapsed ? text.logout : undefined}
          >
            <LogOut size={18} aria-hidden="true" />
            <span className={styles.navLabel}>{text.logout}</span>
          </button>
        </div>
      </aside>
    </>
  );
}
