import StudentQA from "@/page/sinhvien/StudentQA";

export default async function StudentChatPage({ searchParams }: {
  searchParams: Promise<{ classId?: string; sessionId?: string; tab?: string }>;
}) {
  const { classId, sessionId, tab } = await searchParams;
  const showAnswered = tab === "answered";
  return <StudentQA key={JSON.stringify([classId, sessionId, showAnswered])}
    initialClassId={classId} initialSessionId={sessionId} showAnswered={showAnswered} />;
}
