import StudentHome from "@/page/sinhvien/Home";

export default async function Page({ searchParams }: { searchParams: Promise<{ classId?: string }> }) {
  const { classId } = await searchParams;
  return <StudentHome showMyClasses initialClassId={classId} />;
}
