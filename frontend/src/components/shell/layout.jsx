"use client";

import ChatbotWidget from "../chatbot/ChatbotWidget";
import Header from "./header";
import "./layout.css";
import "./workspace-typography.css";

export default function Layout({ user, children }) {
  const role = user?.role || "guest";
  const isLecturer = role === "giang_vien";

  return (
    <div className={`app-layout app-layout--${role}`} data-workspace-typography={isLecturer ? "" : undefined}>
      <Header user={user} />
      <main className="app-layout-content" data-role={role}>
        {children}
      </main>
      {isLecturer && <ChatbotWidget raised />}
    </div>
  );
}