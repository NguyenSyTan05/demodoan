"use client";

import { NavLink } from "@/lib/router-compat";
import { Menu, X } from "lucide-react";
import { useAppLanguage } from "../../lib/language";
import { PRIMARY_ITEMS } from "./sidebar";
import styles from "./bottomnav.module.css";

/** Thanh điều hướng dưới cùng trên điện thoại: nút menu (3 gạch) + icon từng chức năng; trang hiện tại nổi lên. */
export default function LecturerBottomNav({ isMenuOpen = false, onMenuToggle = () => {}, onNavigate = () => {} }) {
  const language = useAppLanguage();
  const menuLabel = isMenuOpen
    ? language === "en" ? "Close menu" : "Đóng menu"
    : language === "en" ? "Open menu" : "Mở menu";

  return (
    <nav
      className={styles.bar}
      aria-label={language === "en" ? "Lecturer navigation" : "Điều hướng giảng viên"}
    >
      <button
        type="button"
        className={`${styles.item} ${styles.menuButton}`}
        onClick={onMenuToggle}
        aria-label={menuLabel}
        aria-expanded={isMenuOpen}
      >
        <span className={styles.icon}>
          {isMenuOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
        </span>
      </button>
      {PRIMARY_ITEMS.map(({ label, href, icon: Icon }) => (
        <NavLink
          key={href}
          to={href}
          onClick={onNavigate}
          aria-label={label[language]}
          title={label[language]}
          className={({ isActive }) => `${styles.item} ${isActive ? styles.active : ""}`}
        >
          <span className={styles.icon}>
            <Icon size={19} aria-hidden="true" />
          </span>
        </NavLink>
      ))}
    </nav>
  );
}
