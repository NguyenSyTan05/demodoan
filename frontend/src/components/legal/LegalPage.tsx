import type { ReactNode } from "react";

export default function LegalPage({ title, updated, children }: { title: string; updated: string; children: ReactNode }) {
  return (
    <main style={{ maxWidth: 760, margin: "0 auto", padding: "32px 20px 64px", lineHeight: 1.65, color: "#1f2937" }}>
      <p><a href="/register" style={{ color: "#4f46e5" }}>← Quay lại đăng ký / Back to sign up</a></p>
      <h1 style={{ fontSize: 28, margin: "12px 0 4px" }}>{title}</h1>
      <p style={{ color: "#6b7280", marginTop: 0 }}>Cập nhật / Updated: {updated} · Bản nháp, cần nhóm dự án duyệt trước khi dùng chính thức</p>
      {children}
    </main>
  );
}
