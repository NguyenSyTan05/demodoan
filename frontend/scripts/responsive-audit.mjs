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
const pages = [
  ["room-student", "/dev-preview?view=student"],
  ["room-lecturer", "/dev-preview?view=lecturer"],
];

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
function mockApi(url) {
  const path = new URL(url).pathname;
  if (/\/auth\/lecturer\/sessions\/[^/]+$/.test(path))
    return json({ session: { id: "s", title: "Buổi 5: Đồng bộ hóa", className: "Hệ điều hành", status: "live", deliveryMode: "ONLINE", studentCount: 24 } });
  if (path.endsWith("/auth/student/classes/qa")) return json({ groups: [] });
  if (path.endsWith("/quick-questions")) return json({ question: null });
  if (path.includes("/api/v1/questions") && !path.includes("authors")) return json({ questions: [] });
  if (path.includes("/api/v1/answers")) return json({ answers: [] });
  if (path.includes("/slides/state")) return json({ total_pages: 0, current_page: 1, file_name: null });
  return json({}, 404);
}

// Chạy trong trình duyệt: cuộn ngang, phần tử tràn khung ngoài vùng cuộn, vùng bị cắt, nút quá nhỏ.
const measure = () => {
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
    return r.width && r.height && (r.width < 32 || r.height < 32) && getComputedStyle(el).visibility !== "hidden" && !devTool(el);
  });
  const small = smallEls.length;
  const cutEls = [...document.querySelectorAll("body *")].filter((el) => {
    const cs = getComputedStyle(el);
    return cs.overflowY === "hidden" && el.clientHeight > 0 && el.scrollHeight > el.clientHeight + 4 && !el.closest("svg") && !devTool(el) && !srOnly(el);
  });
  const cut = cutEls.length > 0;
  const wide = [...document.querySelectorAll("body *")].filter((el) => el.getBoundingClientRect().right > vw + 1 && !devTool(el)).sort((x, y) => y.getBoundingClientRect().right - x.getBoundingClientRect().right).slice(0, 4).map((el) => `${el.tagName.toLowerCase()}.${String(el.className).split(" ").slice(0, 3).join(".")} →${Math.round(el.getBoundingClientRect().right)}`);
  return {
    hScroll: doc.scrollWidth > vw + 1, scrollWidth: doc.scrollWidth, vw, wide,
    contentCutOff: cut, cutList: cutEls.slice(0, 3).map((el) => `${el.tagName.toLowerCase()}.${String(el.className).split(" ").slice(0, 3).join(".")} ${el.clientHeight}/${el.scrollHeight}`),
    offenders: offenders.slice(0, 4), offenderCount: offenders.length, smallTargets: small, smallList: smallEls.slice(0, 6).map(label),
  };
};

const browser = await chromium.launch({ executablePath, headless: true });
if (shots) mkdirSync(".responsive-shots", { recursive: true });
const rows = [];
for (const [pname, path] of pages) {
  if (filter && !pname.includes(filter)) continue;
  for (const [vname, w, h] of viewports) {
    const context = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 1024, isMobile: w < 768 });
    await context.route(/\/(auth|api)\//, (route) => route.fulfill(mockApi(route.request().url())));
    const page = await context.newPage();
    await page.addInitScript(() => localStorage.setItem("app_lang", "VI"));
    try {
      await page.goto(base + path, { waitUntil: "networkidle", timeout: 45000 });
      await page.waitForTimeout(600);
      rows.push({ page: pname, viewport: vname, ...(await page.evaluate(measure)) });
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
  if (r.hScroll) problems.push(`cuộn ngang (${r.scrollWidth}>${r.vw}): ${r.wide.join("; ")}`);
  if (r.offenderCount) problems.push(`${r.offenderCount} phần tử tràn: ${r.offenders.join("; ")}`);
  if (r.contentCutOff) problems.push(`vùng bị cắt: ${r.cutList.join("; ")}`);
  if (r.smallTargets) problems.push(`${r.smallTargets} nút/ô <32px: ${r.smallList.join(", ")}`);
  if (problems.length) bad++;
  console.log(`${problems.length ? "✗" : "✓"} ${r.page} @ ${r.viewport}${problems.length ? ": " + problems.join(" | ") : ""}`);
}
console.log(`\n${rows.length - bad}/${rows.length} cấu hình đạt`);
process.exitCode = bad ? 1 : 0;
