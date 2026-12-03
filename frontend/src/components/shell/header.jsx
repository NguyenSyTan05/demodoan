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
import LecturerProfileModal from "../../page/giangvien/LecturerProfileModal";
import StudentProfileModal from "../../page/sinhvien/StudentProfileModal";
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
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const [showStudentProfile, setShowStudentProfile] = useState(false);
  const profileRef = useRef(null);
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
    window.addEventListener("classbridge:user-updated", syncUser);
    window.addEventListener("storage", syncUser);
    return () => {
      window.removeEventListener("classbridge:user-updated", syncUser);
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
    setAppLanguage(nextLanguage.toLowerCase());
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
        {notificationSlot ?? (hasNotifications && <NotificationBell />)}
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
              {isLecturer && (
                <>
                  <button type="button" role="menuitem" onClick={() => { setIsProfileOpen(false); setShowProfile(true); }}>
                    {isEnglish ? "Personal profile" : "Hồ sơ cá nhân"}
                  </button>
                  <NextLink
                    href="/giangvien/settings"
                    role="menuitem"
                    onClick={() => setIsProfileOpen(false)}
                  >
                    {isEnglish ? "Settings" : "Cài đặt"}
                  </NextLink>
                </>
              )}
              {isStudent && (
                <>
                  <button type="button" role="menuitem" onClick={() => { setIsProfileOpen(false); setShowStudentProfile(true); }}>
                    {isEnglish ? "Personal profile" : "Hồ sơ cá nhân"}
                  </button>
                  <NextLink
                    href="/sinhvien/settings"
                    role="menuitem"
                    onClick={() => setIsProfileOpen(false)}
                  >
                    {isEnglish ? "Settings" : "Cài đặt"}
                  </NextLink>
                </>
              )}
              <button type="button" role="menuitem" onClick={handleLogout}>
                {isEnglish ? "Log out" : "Đăng xuất"}
              </button>
            </div>
          )}
        </div>
      </div>
      {showProfile && <LecturerProfileModal isEnglish={isEnglish} onClose={() => setShowProfile(false)} />}
      {showStudentProfile && <StudentProfileModal isEnglish={isEnglish} onClose={() => setShowStudentProfile(false)} />}
    </header>
  );
}
