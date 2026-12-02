// Đo bố cục ở nhiều cỡ màn hình:  node scripts/responsive-audit.mjs [--base http://localhost:4000] [--shots] [--only tên]
// Dùng Chrome/Edge đã cài sẵn (không tải trình duyệt). Cần `npm run dev` đang chạy. API được giả lập, không chạm backend/DB.
import { chromium } from "playwright-core";
import { existsSync, mkdirSync } from "node:fs";

const arg = (name, fallback = "") => (process.argv.includes(name) ? process.argv[process.argv.indexOf(name) + 1] : fallback);
const base = arg("--base", "http://localhost:4000");
const filter = arg("--only");
const shots = process.argv.includes("--shots");
const chromePaths = [
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
];
const executablePath = chromePaths.find(existsSync);
if (!executablePath) throw new Error("Không thấy Chrome/Edge. Cài Chrome hoặc sửa chromePaths trong script.");

const viewports = [
  ["se-320x568", 320, 568], ["android-360x640", 360, 640], ["iphone-375x667", 375, 667], ["iphone14-390x844", 390, 844],
  ["iphone14plus-430x932", 430, 932], ["phone-landscape-667x375", 667, 375], ["phone-landscape-844x390", 844, 390],
  ["tablet-768x1024", 768, 1024], ["tablet-landscape-1024x768", 1024, 768], ["laptop-1366x768", 1366, 768],
  ["desktop-1920x1080", 1920, 1080],
];
// Mỗi trang: [tên, đường dẫn, { auth, steps(page), ensure: [selector...] }]. `ensure` = phần tử phải thấy được, nằm trong khung nhìn
// và bấm được (không bị phần tử khác che) sau khi chạy `steps`.
const clickText = (page, selector, pattern) => page.locator(selector).filter({ hasText: pattern }).first().click({ timeout: 4000 });
const pages = [
  ["room-student", "/dev-preview?view=student", { ensure: ["button[aria-label='Toàn màn hình']", "button[aria-label='Phóng to']"] }],
  ["room-lecturer", "/dev-preview?view=lecturer", { ensure: ["button[aria-label='Toàn màn hình']", "button[aria-label='Phóng to']"] }],
  ["lecturer-present", "/dev-preview?view=lecturer", {
    steps: async (page) => { await clickText(page, "footer button", /Trình chiếu/); await page.waitForTimeout(500); },
    ensure: ["dialog[open] button[aria-label='Đóng']", "dialog[open] button:has-text('Chiếu')", "dialog[open] button:has-text('Tải PDF mới và chiếu ngay')", "dialog[open] button:has-text('Chia sẻ màn hình')"],
  }],
  ["lecturer-participants", "/dev-preview?view=lecturer", {
    steps: async (page) => { await clickText(page, "footer button", /Tham gia/); await page.waitForTimeout(400); },
    ensure: ["dialog[open] button[aria-label='Đóng']", "dialog[open] button:has-text('Mời ra')", "dialog[open] button:has-text('Cho vào lại')"],
  }],
  ["lecturer-quick-poll", "/dev-preview?view=lecturer", {
    steps: async (page) => { await page.waitForSelector("[role=group] button[aria-label*='Di chuyển khung']", { timeout: 8000 }); },
    ensure: ["[role=group] button[aria-label*='Di chuyển khung']", "[role=group] button[aria-expanded]", "button[aria-label='Kết thúc câu hỏi nhanh']"],
  }],
  ["student-join-code", "/sinhvien", {
    auth: "student",
    steps: async (page) => { await clickText(page, "summary", /Nhập mã|Enter code/); await clickText(page, "details button", /Nhập mã lớp|Enter class code/); await page.waitForTimeout(300); },
    ensure: ["dialog[open] input[aria-label='Mã lớp']", "dialog[open] button[type=submit]", "dialog[open] button[aria-label='Đóng']"],
  }],
  ["student-join-scan", "/sinhvien", {
    auth: "student",
    steps: async (page) => { await clickText(page, "summary", /Nhập mã|Enter code/); await clickText(page, "details button", /Quét mã QR|Scan QR/); await page.waitForTimeout(300); },
    ensure: ["dialog[open] button[aria-label='Đóng']"],
  }],
  ["student-enter-room", "/room?session=00000000-0000-0000-0000-000000000001", {
    auth: "student", ensure: ["button[aria-label='Gửi câu hỏi']", "summary, h2"],
  }],
  ["student-classes", "/sinhvien/my-class", { auth: "student", ensure: ["a:has-text('Vào phòng học'), button:has-text('Vào phòng học')"] }],
];

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
function mockApi(url) {
  const path = new URL(url).pathname;
  if (/\/auth\/lecturer\/sessions\/[^/]+\/materials\/files$/.test(path))
    return json({ presentSupported: true, presentingFileId: "f1", files: [
      { id: "f1", fileName: "Bài 5 - Đồng bộ hóa tiến trình.pdf", extension: "pdf", fileSize: 3400000, uploadedAt: null, presentable: true, presenting: true, previewUrl: "/auth/lecturer/sessions/f1/materials/preview" },
      { id: "f2", fileName: "Bài 6.pdf", extension: "pdf", fileSize: 900000, uploadedAt: null, presentable: true, presenting: false, previewUrl: "/auth/lecturer/sessions/f2/materials/preview" },
      { id: "f3", fileName: "Ghi chú buổi học rất dài tên file Word.docx", extension: "docx", fileSize: 52000, uploadedAt: null, presentable: false, presenting: false, previewUrl: null },
    ] });
  if (/\/auth\/lecturer\/sessions\/[^/]+\/participants$/.test(path))
    return json({ kickSupported: true, participants: [
      { id: "1", fullName: "Nguyễn Văn An", studentCode: "SV001", avatarUrl: null, inRoom: true, kicked: false, joinedAt: null, lastActiveAt: null, kickedAt: null, kickReason: null },
      { id: "2", fullName: "Trần Thị Bình Minh Khuê Nguyên", studentCode: "SV002", avatarUrl: null, inRoom: false, kicked: true, joinedAt: null, lastActiveAt: null, kickedAt: "2026-12-01T10:00:00Z", kickReason: "Làm ảnh hưởng buổi học" },
    ] });
  if (/\/auth\/lecturer\/sessions\/[^/]+$/.test(path))
    return json({ session: { id: "s", title: "Buổi 5: Đồng bộ hóa", className: "Hệ điều hành", status: "live", deliveryMode: "ONLINE", studentCount: 24 } });
  if (/\/auth\/student\/sessions\/[^/]+$/.test(path))
    return json({ session: { id: "00000000-0000-0000-0000-000000000001", title: "Buổi 5: Đồng bộ hóa", status: "LIVE", startedAt: new Date().toISOString(),
      class: { id: "c1", code: "CS201", name: "Hệ điều hành" }, lecturerName: "TS. Nguyễn Văn A" } });
  if (/\/auth\/student\/sessions\/[^/]+\/(join|leave)$/.test(path)) return json({ ok: true });
  if (path.endsWith("/auth/student/classes/qa")) return json({ groups: [] });
  if (path.endsWith("/auth/student/classes")) {
    const soon = new Date(Date.now() + 3600_000).toISOString();
    const session = (id, title) => ({ id, title, startTime: soon, endTime: soon, roomName: "B1.02", location: "Cơ sở 1", deliveryMode: "ONLINE" });
    return json({ classes: [{ id: "c1", code: "CS201", name: "Hệ điều hành", lecturerId: "l1", lecturerName: "TS. Nguyễn Văn A", description: null,
      semester: "HK1", academicYear: "2025-2026", courseName: "Hệ điều hành", courseCode: "CS201",
      liveSession: { ...session("00000000-0000-0000-0000-000000000001", "Buổi 5: Đồng bộ hóa"), startedAt: soon }, nextSession: session("s2", "Buổi 6") }] });
  }
  if (/\/auth\/lecturer\/sessions\/[^/]+\/quick-questions$/.test(path))
    return json({ questions: [{ id: "q1", question: "Chọn đáp án đúng theo nội dung slide đang trình chiếu?", questionType: "MULTIPLE_CHOICE", isOpen: true, options: [
      { id: "o1", text: "Mutex", hasImage: false, isCorrect: true, votes: 12 }, { id: "o2", text: "Semaphore nhị phân", hasImage: false, isCorrect: false, votes: 3 },
      { id: "o3", text: "Monitor", hasImage: false, isCorrect: false, votes: 0 }, { id: "o4", text: "Spinlock", hasImage: false, isCorrect: false, votes: 1 }] }] });
  if (path.endsWith("/quick-questions")) return json({ question: null });
  if (path.includes("/api/v1/questions") && !path.includes("authors")) return json({ questions: [] });
  if (path.includes("/api/v1/answers")) return json({ answers: [] });
  if (path.includes("/slides/state")) return json({ total_pages: 0, current_page: 1, file_name: null });
  return json({}, 404);
}

// Chạy trong trình duyệt: cuộn ngang, phần tử tràn khung ngoài vùng cuộn, vùng bị cắt, nút quá nhỏ.
const measure = (touch) => {
  const vw = document.documentElement.clientWidth;
  const doc = document.documentElement;
  const offenders = [];
  for (const el of document.querySelectorAll("body *")) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    let clipped = false;
    for (let p = el.parentElement; p; p = p.parentElement) {
      const o = getComputedStyle(p).overflowX;
      if (o === "auto" || o === "scroll" || o === "hidden" || o === "clip") { clipped = true; break; }
    }
    if (!clipped && (r.right > vw + 1 || r.left < -1)) {
      offenders.push(`${el.tagName.toLowerCase()}.${String(el.className).split(" ").slice(0, 2).join(".")} [${Math.round(r.left)}..${Math.round(r.right)}]`);
    }
  }
  const label = (el) => `${el.tagName.toLowerCase()}[${(el.getAttribute("aria-label") || el.getAttribute("title") || el.textContent || "").trim().slice(0, 18)}] ${Math.round(el.getBoundingClientRect().width)}x${Math.round(el.getBoundingClientRect().height)}`;
  const devTool = (el) => el.closest("nextjs-portal, [data-nextjs-dev-tools-button], [data-next-badge-root], footer:not([data-testid])") && !el.closest("[data-testid]");
  const srOnly = (el) => el.classList.contains("sr-only") || /sr-only/.test(String(el.className));
  const smallEls = [...document.querySelectorAll("button, a[href], input, select, textarea")].filter((el) => {
    const r = el.getBoundingClientRect();
    return touch && r.width && r.height && (r.width < 32 || r.height < 32) && getComputedStyle(el).visibility !== "hidden" && !devTool(el);
  });
  const small = smallEls.length;
  const cutEls = [...document.querySelectorAll("body *")].filter((el) => {
    const cs = getComputedStyle(el);
    return cs.overflowY === "hidden" && el.clientHeight > 2 && el.scrollHeight > el.clientHeight + 4 && !el.closest("svg") && !devTool(el) && !srOnly(el);
  });
  const cut = cutEls.length > 0;
  const wide = [...document.querySelectorAll("body *")].filter((el) => el.getBoundingClientRect().right > vw + 1 && !devTool(el)).sort((x, y) => y.getBoundingClientRect().right - x.getBoundingClientRect().right).slice(0, 4).map((el) => `${el.tagName.toLowerCase()}.${String(el.className).split(" ").slice(0, 3).join(".")} →${Math.round(el.getBoundingClientRect().right)}`);
  return {
    hScroll: doc.scrollWidth > vw + 1, scrollWidth: doc.scrollWidth, vw, wide,
    contentCutOff: cut, cutList: cutEls.slice(0, 3).map((el) => `${el.tagName.toLowerCase()}.${String(el.className).split(" ").slice(0, 3).join(".")} ${el.clientHeight}/${el.scrollHeight}`),
    offenders: offenders.slice(0, 4), offenderCount: offenders.length, smallTargets: small, smallList: smallEls.slice(0, 6).map(label),
  };
};

// Phần tử phải thấy được, nằm hẳn trong khung nhìn và điểm giữa của nó phải bấm trúng chính nó (không bị che).
async function usable(page, selector) {
  const loc = page.locator(selector).first();
  if (!(await loc.count())) return `không thấy: ${selector}`;
  // Cuộn phần tử ra giữa khung nhìn như người dùng thật, để không báo oan khi nó chỉ nằm sát mép dưới sau thanh cố định.
  await loc.evaluate((el) => el.scrollIntoView({ block: "center", inline: "nearest" })).catch(() => {});
  await page.waitForTimeout(150);
  const box = await loc.boundingBox();
  if (!box) return `không hiện: ${selector}`;
  const vp = page.viewportSize();
  if (box.x < -1 || box.y < -1 || box.x + box.width > vp.width + 1 || box.y + box.height > vp.height + 1) {
    return `ngoài khung nhìn: ${selector} [${Math.round(box.x)},${Math.round(box.y)} ${Math.round(box.width)}x${Math.round(box.height)}] trong ${vp.width}x${vp.height}`;
  }
  const hit = await loc.evaluate((el) => {
    const r = el.getBoundingClientRect();
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (top && top.closest("nextjs-portal")) return "";   // chỉ có ở chế độ dev (biểu tượng Next.js), không phải lỗi giao diện
    if (top && (el === top || el.contains(top) || top.contains(el))) return "";
    return top ? `${top.tagName.toLowerCase()}.${String(top.className).split(" ").slice(0, 3).join(".")}` : "(không có)";
  });
  return hit ? `bị che bởi ${hit}: ${selector}` : "";
}

const browser = await chromium.launch({ executablePath, headless: true });
if (shots) mkdirSync(".responsive-shots", { recursive: true });
const rows = [];
for (const [pname, path, spec = {}] of pages) {
  if (filter && !pname.includes(filter)) continue;
  for (const [vname, w, h] of viewports) {
    const context = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 1024, isMobile: w < 768 });
    await context.route(/\/(auth|api)\//, (route) => route.fulfill(mockApi(route.request().url())));
    const page = await context.newPage();
    await page.addInitScript((auth) => {
      localStorage.setItem("app_lang", "VI");
      if (auth === "student") {
        localStorage.setItem("token", "audit-token");
        localStorage.setItem("user", JSON.stringify({ role: "sinh_vien", full_name: "Sinh viên Test", email: "sv@example.com" }));
      }
    }, spec.auth ?? "");
    try {
      await page.goto(base + path, { waitUntil: "networkidle", timeout: 45000 });
      await page.waitForTimeout(600);
      const unusable = [];
      if (spec.steps) {
        try { await spec.steps(page); } catch (error) { unusable.push(`không thao tác được: ${String(error).split("\n")[0].slice(0, 90)}`); }
      }
      for (const selector of spec.ensure ?? []) { const msg = await usable(page, selector); if (msg) unusable.push(msg); }
      rows.push({ page: pname, viewport: vname, unusable, ...(await page.evaluate(measure, w < 1024)) });
      if (shots) await page.screenshot({ path: `.responsive-shots/${pname}__${vname}.png` });
    } catch (error) {
      rows.push({ page: pname, viewport: vname, error: String(error).split("\n")[0] });
    }
    await context.close();
  }
}
await browser.close();

let bad = 0;
for (const r of rows) {
  if (r.error) { bad++; console.log(`✗ ${r.page} @ ${r.viewport}: LỖI ${r.error}`); continue; }
  const problems = [];
  if (r.unusable?.length) problems.push(`KHÔNG DÙNG ĐƯỢC: ${r.unusable.join("; ")}`);
  if (r.hScroll) problems.push(`cuộn ngang (${r.scrollWidth}>${r.vw}): ${r.wide.join("; ")}`);
  if (r.offenderCount) problems.push(`${r.offenderCount} phần tử tràn: ${r.offenders.join("; ")}`);
  if (r.contentCutOff) problems.push(`vùng bị cắt: ${r.cutList.join("; ")}`);
  if (r.smallTargets) problems.push(`${r.smallTargets} nút/ô <32px: ${r.smallList.join(", ")}`);
  if (problems.length) bad++;
  console.log(`${problems.length ? "✗" : "✓"} ${r.page} @ ${r.viewport}${problems.length ? ": " + problems.join(" | ") : ""}`);
}
console.log(`\n${rows.length - bad}/${rows.length} cấu hình đạt`);
process.exitCode = bad ? 1 : 0;
