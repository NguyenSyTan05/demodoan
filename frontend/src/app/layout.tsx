import type { Metadata, Viewport } from "next";
import "./globals.css";
import ActivityTracker from "../components/shell/ActivityTracker";
import ReplyNotice from "@/components/chatbot/ReplyNotice";
import AiAccessNotice from "../components/shell/AiAccessNotice";
import SiteShell from "../components/shell/site-shell";
import AccountSettings from "@/components/settings/AccountSettings";
import EmbedGate from "../components/shell/EmbedGate";
import NotifyHost from "../components/shell/NotifyHost";
import { RoomHostProvider } from "../components/room/RoomHost";

export const metadata: Metadata = {
  title: "ClassBridge - AI Classroom",
  description: "Nền tảng phòng học ảo AI hỗ trợ dịch thuật song ngữ theo thời gian thực",
  manifest: "/manifest.json",
  appleWebApp: {
    capable: true,
    title: "ClassBridge - AI Classroom",
  }
};
export const viewport: Viewport = {
  themeColor: "#2563eb",
  width: "device-width",
  initialScale: 1,
};


export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <head>
        {/* Vào bằng http:// (gõ tên miền không có https, nhất là Safari iPhone) thì Origin là http://… và API chỉ cho phép https://… ,
            trình duyệt báo "Load failed" ở mọi yêu cầu. Chuyển sang https ngay khi tải trang (chỉ cho tên miền thật, không đụng localhost/LAN). */}
        <script
          dangerouslySetInnerHTML={{
            __html:
              "if(location.protocol==='http:'&&/(^|\\.)classbridgedtu\\.id\\.vn$/.test(location.hostname)){location.replace('https://'+location.host+location.pathname+location.search+location.hash)}",
          }}
        />
      </head>
      <body className="bg-[#0b1120] text-slate-200 antialiased">
        <AccountSettings>
          {/* Phòng học trong khung (embed=1) dùng chung phiên đăng nhập với trang chính: không chạy lại các bộ theo dõi này lần hai. */}
          <EmbedGate>
            <ActivityTracker />
            <ReplyNotice />
          </EmbedGate>
          <AiAccessNotice />
          <NotifyHost />
          <RoomHostProvider>
            <SiteShell>{children}</SiteShell>
          </RoomHostProvider>
        </AccountSettings>
      </body>
    </html>
  );
}
