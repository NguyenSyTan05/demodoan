"use client";

import { useState } from "react";
import Layout from "../../components/shell/layout";
import authService from "../../services/auth.service";
import LecturerSidebar from "./sidebar";
import LecturerBottomNav from "./BottomNav";
import styles from "./layoutGV.module.css";

export default function LecturerLayout({ user = null, children }) {
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [storedUser] = useState(() => {
    if (user) return user;
    try {
      return authService.getCurrentUser();
    } catch {
      return null;
    }
  });

  return (
    <Layout user={user || storedUser}>
      <div className={styles.shell}>
        <LecturerSidebar
          isMobileMenuOpen={isMobileMenuOpen}
          onClose={() => setIsMobileMenuOpen(false)}
        />
        <main className={styles.content}>{children}</main>
      </div>
      <LecturerBottomNav
        isMenuOpen={isMobileMenuOpen}
        onMenuToggle={() => setIsMobileMenuOpen((open) => !open)}
        onNavigate={() => setIsMobileMenuOpen(false)}
      />
    </Layout>
  );
}
