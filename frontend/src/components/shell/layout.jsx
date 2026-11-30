"use client";

import ChatbotWidget from "../chatbot/ChatbotWidget";
import Header from "./header";
import "./layout.css";

export default function Layout({ user, children }) {
  const role = user?.role || "guest";
  const isLecturer = role === "giang_vien";

  return (
    <div className={`app-layout app-layout--${role}`}>
      <Header user={user} />
      <main className="app-layout-content" data-role={role}>
        {children}
      </main>
      {isLecturer && <ChatbotWidget raised />}
    </div>
  );
}