import StudentHome from "@/page/sinhvien/Home";

export default async function Page({ searchParams }: {
  searchParams: Promise<{ classId?: string; sessionId?: string }>;
}) {
  const { classId, sessionId } = await searchParams;
  return <StudentHome materialFilter={{ classId, sessionId }} />;
}
