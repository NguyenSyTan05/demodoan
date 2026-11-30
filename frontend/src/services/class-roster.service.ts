import api from "./api";

export type ClassRosterField = {
  id: string;
  label: string;
  position: number;
};

export type ClassRosterStudent = {
  id: string;
  fullName: string;
  studentCode: string;
  extraData: Record<string, string>;
};

export type NewClassRosterStudent = Omit<ClassRosterStudent, "id">;

const rosterPath = (classId: string) =>
  "/auth/lecturer/classes/" + encodeURIComponent(classId) + "/roster";

export async function getClassRoster(classId: string) {
  const response = await api.get<{
    fields: ClassRosterField[];
    students: ClassRosterStudent[];
  }>(rosterPath(classId));
  return response.data;
}

export async function addClassRosterField(classId: string, label: string) {
  const response = await api.post<{ field: ClassRosterField }>(
    rosterPath(classId) + "/fields",
    { label },
  );
  return response.data.field;
}

export async function deleteClassRosterField(classId: string, fieldId: string) {
  await api.delete(rosterPath(classId) + "/fields/" + encodeURIComponent(fieldId));
}

export async function addClassRosterStudent(
  classId: string,
  student: NewClassRosterStudent,
) {
  return api.post(rosterPath(classId) + "/students", student);
}

export async function importClassRoster(
  classId: string,
  students: NewClassRosterStudent[],
) {
  const response = await api.post<{ importedCount: number }>(
    rosterPath(classId) + "/import",
    { students },
  );
  return response.data.importedCount;
}

export async function deleteClassRosterStudent(classId: string, studentId: string) {
  await api.delete(rosterPath(classId) + "/students/" + encodeURIComponent(studentId));
}
