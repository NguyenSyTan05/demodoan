"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import NextLink from "next/link";
import { useNavigate } from "@/lib/router-compat";
import { LuChevronDown } from "react-icons/lu";
import authService from "../../services/auth.service";
import { setAppLanguage, useAppLanguage } from "../../lib/language";
import HeaderSearch from "./HeaderSearch";
import NotificationBell from "./NotificationBell";
import { AccountProfileDialog } from "../account/AccountProfile";
import { useAccountSettings } from "../settings/AccountSettings";
import "./header.css";

const getStoredUser = () => {
  try {
    return authService.getCurrentUser();
  } catch (error) {
    console.error("Stored user data is invalid:", error);
    return null;
  }
};

/** @param {{user?: ReturnType<typeof getStoredUser>, notificationSlot?: import("react").ReactNode, onSearchChange?: (query: string) => void, onLogout?: () => void}} props */
export default function Header({ user: authenticatedUser, notificationSlot, onSearchChange, onLogout }) {
  const [user, setUser] = useState(() => authenticatedUser || getStoredUser());
  const language = useAppLanguage();
  const { preferences, available, update, openSettings } = useAccountSettings();
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [showAccountProfile, setShowAccountProfile] = useState(false);
  const profileRef = useRef(null);
  const profileButton = useRef(null);
  const navigate = useNavigate();
  const isEnglish = language === "en";
  const isLecturer = user?.role === "giang_vien";
  const isStudent = user?.role === "sinh_vien" || user?.role === "student";
  const hasNotifications = isLecturer || isStudent;

  const displayName =
    user?.full_name || user?.name || user?.email || (isEnglish ? "Account" : "Tài khoản");
  const avatarLetter = displayName.trim().charAt(0).toLocaleUpperCase() || "A";

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    const syncUser = (event) => {
      if (event.type === "storage") {
        setUser(getStoredUser());
      } else if (event.detail) {
        setUser(event.detail);
      }
    };
    const refreshStoredUser = () => setUser(getStoredUser());
    window.addEventListener("classbridge:user-updated", syncUser);
    window.addEventListener("classbridge-account-profile-change", refreshStoredUser);
    window.addEventListener("storage", syncUser);
    return () => {
      window.removeEventListener("classbridge:user-updated", syncUser);
      window.removeEventListener("classbridge-account-profile-change", refreshStoredUser);
      window.removeEventListener("storage", syncUser);
    };
  }, []);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (!profileRef.current?.contains(event.target)) {
        setIsProfileOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const changeLanguage = (nextLanguage) => {
    const language = nextLanguage.toLowerCase();
    setAppLanguage(language);
    // Đã đăng nhập: lưu ngôn ngữ lên máy chủ để giữ khi đổi thiết bị/trình duyệt.
    if (available) void update({ language }).catch(() => {});
  };

  const handleLogout = () => {
    if (onLogout) return onLogout();
    authService.logout();
    navigate("/login", { replace: true });
  };

  return (
    <header className="app-header">
      <NextLink
        className="app-header-brand"
        href={isLecturer ? "/giangvien/dashboard" : isStudent ? "/sinhvien" : "/"}
        aria-label="ClassBridge"
      >
        <span className="app-header-brand-mark">
          <Image
            src="/classbridge-logo-transparent.png"
            alt=""
            width={40}
            height={38}
            preload
          />
        </span>
        <span className="app-header-brand-name">ClassBridge</span>
      </NextLink>

      <HeaderSearch role={user?.role} onQueryChange={onSearchChange} />

      <div className="app-header-actions">
        {preferences.notifications && (notificationSlot ?? (hasNotifications && <NotificationBell />))}
        <div
          className="app-header-language"
          role="group"
          aria-label={isEnglish ? "Language" : "Ngôn ngữ"}
        >
          <button
            type="button"
            className={language === "vi" ? "active" : ""}
            aria-pressed={language === "vi"}
            onClick={() => changeLanguage("VI")}
          >
            VI
          </button>
          <button
            type="button"
            className={language === "en" ? "active" : ""}
            aria-pressed={language === "en"}
            onClick={() => changeLanguage("EN")}
          >
            EN
          </button>
        </div>

        <div className="app-header-profile" ref={profileRef}>
          <button
            type="button"
            ref={profileButton}
            className="app-header-profile-button"
            aria-expanded={isProfileOpen}
            aria-haspopup="menu"
            onClick={() => setIsProfileOpen((open) => !open)}
          >
            <span className="app-header-avatar" aria-hidden="true">
              {(user?.avatar_url || user?.avatarUrl || user?.avatar) ? (
                <img src={user.avatar_url || user.avatarUrl || user.avatar} alt="" />
              ) : avatarLetter}
            </span>
            <span className="app-header-name" title={displayName}>
              {displayName}
            </span>
            <LuChevronDown size={15} aria-hidden="true" />
          </button>
          {isProfileOpen && (
            <div className="app-header-menu" role="menu">
              {hasNotifications && (
                <>
                  <button type="button" role="menuitem" aria-haspopup="dialog" onClick={() => { setIsProfileOpen(false); setShowAccountProfile(true); }}>
                    {isEnglish ? "Personal profile" : "Hồ sơ cá nhân"}
                  </button>
                  <button type="button" role="menuitem" aria-haspopup="dialog" onClick={() => { setIsProfileOpen(false); openSettings(); }}>
                    {isEnglish ? "Settings" : "Cài đặt"}
                  </button>
                </>
              )}
              <button type="button" role="menuitem" onClick={handleLogout}>
                {isEnglish ? "Log out" : "Đăng xuất"}
              </button>
            </div>
          )}
        </div>
      </div>
      {showAccountProfile && hasNotifications && (
        <AccountProfileDialog role={isLecturer ? "lecturer" : "student"} onClose={() => {
          setShowAccountProfile(false);
          window.requestAnimationFrame(() => profileButton.current?.focus());
        }} />
      )}
    </header>
  );
}
