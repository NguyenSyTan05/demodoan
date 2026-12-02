// Kiểm tra giao diện phòng học của giảng viên không còn chữ tiếng Việt cố định ngoài hàm dịch t("vi", "en").
// Chạy: npm run check:i18n  (thoát mã 1 nếu còn sót). Dòng có chủ đích giữ tiếng Việt thì thêm `i18n-ignore` vào dòng đó.
import { readFileSync } from "node:fs";

const files = [
  "src/app/room/LecturerClassroomView.tsx",
  "src/app/room/LecturerQuickPoll.tsx",
  "src/app/room/ParticipantsDialog.tsx",
  "src/app/room/PresentFilesDialog.tsx",
  "src/components/room/StageControls.tsx",
  "src/components/room/FloatingPanel.tsx",
  "src/components/room/PenLayer.tsx",
  "src/components/room/RoomHost.tsx",
];
const vietnamese = /[À-ỹ]/;
let missing = 0;
for (const file of files) {
  let inBlock = false;
  readFileSync(file, "utf-8").split(/\r?\n/).forEach((line, index) => {
    const trimmed = line.trim();
    if (inBlock) { if (trimmed.includes("*/")) inBlock = false; return; }
    if (trimmed.startsWith("/*")) { if (!trimmed.includes("*/")) inBlock = true; return; }
    if (trimmed.startsWith("//") || trimmed.startsWith("*")) return;
    const code = line.replace(/\/\*.*?\*\//g, "").replace(/\s\/\/ .*$/, "");   // bỏ chú thích trong dòng
    if (!vietnamese.test(code) || /\bt\(/.test(code) || line.includes("i18n-ignore")) return;
    missing++;
    console.log(`${file}:${index + 1}: ${trimmed.slice(0, 140)}`);
  });
}
console.log(missing ? `\nCòn ${missing} dòng tiếng Việt cố định chưa qua hàm dịch.` : "Không còn chữ tiếng Việt cố định ngoài hàm dịch.");
process.exitCode = missing ? 1 : 0;
