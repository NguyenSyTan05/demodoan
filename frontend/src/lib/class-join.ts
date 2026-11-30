export function classJoinCode(search: string): string | null {
  const code = new URLSearchParams(search).get("join")?.trim();
  return code && code.length <= 30 ? code : null;
}

export function studentJoinPath(code: string): string {
  return `/sinhvien?join=${encodeURIComponent(code)}`;
}
