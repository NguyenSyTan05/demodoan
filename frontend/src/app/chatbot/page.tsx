"use client";

import { useRouter } from "next/navigation";
import { RoleGuard } from "@/lib/guards";
import { useAppLanguage } from "@/lib/language";
import ChatbotPanel from "@/components/chatbot/ChatbotPanel";
import LecturerLayout from "@/page/giangvien/layoutGV";
import "@/components/chatbot/chatbot.css";

function ChatbotContent({ showBack }: { showBack: boolean }) {
  const router = useRouter();
  const isEnglish = useAppLanguage() === "en";

  return (
    <div className="cbot-page">
      <div className="cbot-page-bar">
        <h1>{isEnglish ? "ClassBridge assistant" : "Trợ lý ClassBridge"}</h1>
        {showBack && (
          <button type="button" onClick={() => router.push("/sinhvien")}>
            {isEnglish ? "Back to home" : "Về trang chủ"}
          </button>
        )}
      </div>
      <ChatbotPanel variant="page" />
    </div>
  );
}

export default function ChatbotPage() {
  return (
    <RoleGuard roles={["giang_vien", "sinh_vien", "student"]}>
      {(user) =>
        user.role === "giang_vien" ? (
          <LecturerLayout>
            <ChatbotContent showBack={false} />
          </LecturerLayout>
        ) : (
          <ChatbotContent showBack />
        )
      }
    </RoleGuard>
  );
}
