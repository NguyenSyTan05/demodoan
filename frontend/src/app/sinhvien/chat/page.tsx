import StudentQA from "@/page/sinhvien/StudentQA";

export default async function StudentChatPage({ searchParams }: {
  searchParams: Promise<{ classId?: string; sessionId?: string }>;
}) {
  const { classId, sessionId } = await searchParams;
  return <StudentQA key={sessionId ?? classId} initialClassId={classId} initialSessionId={sessionId} />;
}
