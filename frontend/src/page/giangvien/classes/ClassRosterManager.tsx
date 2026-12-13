"use client";

import { confirmDialog } from "@/lib/notify";
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import axios from "axios";
import * as XLSX from "xlsx";
import { Download, Plus, Trash2, Upload, UserPlus } from "lucide-react";
import { useAppLanguage } from "@/lib/language";
import {
  addClassRosterField,
  addClassRosterStudent,
  deleteClassRosterField,
  deleteClassRosterStudent,
  getClassRoster,
  importClassRoster,
  type ClassRosterField,
  type ClassRosterStudent,
  type NewClassRosterStudent,
} from "@/services/class-roster.service";
import styles from "./class-roster.module.css";

const COPY = {
  vi: {
    title: "Sinh viên do giảng viên thêm",
    retry: "Tải lại danh sách",
    description: "Họ và tên, mã số sinh viên là bắt buộc. Cột khác có thể thêm tùy nhu cầu.",
    fullName: "Họ và tên",
    studentCode: "Mã số sinh viên",
    required: "Bắt buộc",
    optional: "Thông tin bổ sung",
    addStudent: "Thêm sinh viên thủ công",
    addField: "Thêm thông tin",
    fieldName: "Tên thông tin mới",
    fieldPlaceholder: "Ví dụ: Email, Số điện thoại, Ghi chú",
    saveField: "Thêm cột",
    template: "Tải file mẫu",
    importFile: "Nhập bằng file",
    fileHint: "Excel/CSV: Họ và tên, Mã số sinh viên và các cột thông tin bổ sung.",
    empty: "Chưa có sinh viên trong danh sách lớp.",
    loading: "Đang tải danh sách sinh viên...",
    add: "Lưu sinh viên",
    cancel: "Hủy",
    delete: "Xóa sinh viên",
    deleteField: "Xóa cột thông tin",
    confirmDelete: (name: string) => "Xóa " + name + " khỏi danh sách lớp?",
    confirmDeleteField: (name: string) => "Xóa cột “" + name + "” và dữ liệu của cột này?",
    requiredError: "Hãy nhập họ tên và mã số sinh viên gồm đúng 11 chữ số.",
    headerError: "File cần có cột Họ và tên và Mã số sinh viên.",
    noRows: "File không có dòng sinh viên nào.",
    duplicateRows: "Mã số sinh viên bị trùng trong file.",
    tooManyRows: "Mỗi lần chỉ nhập tối đa 500 sinh viên.",
    importSuccess: (count: number) => "Đã nhập và lưu " + count + " sinh viên vào danh sách lớp. Không cần bấm Lưu sinh viên.",
    addSuccess: "Đã thêm sinh viên.",
    fieldSuccess: "Đã thêm cột thông tin.",
    loadError: "Không thể tải danh sách sinh viên.",
    genericError: "Không thể hoàn tất thao tác. Vui lòng thử lại.",
  },
  en: {
    title: "Students added by the lecturer",
    retry: "Reload roster",
    description: "Full name and student ID are required. Add other columns as needed.",
    fullName: "Full name",
    studentCode: "Student ID",
    required: "Required",
    optional: "Additional information",
    addStudent: "Add student manually",
    addField: "Add information",
    fieldName: "New information name",
    fieldPlaceholder: "For example: Email, Phone, Notes",
    saveField: "Add column",
    template: "Download template",
    importFile: "Import file",
    fileHint: "Excel/CSV: Full name, Student ID, and any additional columns.",
    empty: "No students in this class roster yet.",
    loading: "Loading student roster...",
    add: "Save student",
    cancel: "Cancel",
    delete: "Delete student",
    deleteField: "Delete information column",
    confirmDelete: (name: string) => "Remove " + name + " from this class roster?",
    confirmDeleteField: (name: string) => "Delete the “" + name + "” column and its values?",
    requiredError: "Enter a full name and an 11-digit student ID.",
    headerError: "The file must include Full name and Student ID columns.",
    noRows: "The file has no student rows.",
    duplicateRows: "Student IDs are duplicated in the file.",
    tooManyRows: "Import up to 500 students at a time.",
    importSuccess: (count: number) => "Imported and saved " + count + " students to the class roster. No further save is needed.",
    addSuccess: "Student added.",
    fieldSuccess: "Information column added.",
    loadError: "Could not load the student roster.",
    genericError: "Could not complete the request. Please try again.",
  },
} as const;

const errorMessage = (error: unknown, fallback: string) => {
  const response = axios.isAxiosError<{ message?: string }>(error)
    ? error.response?.data
    : undefined;
  return response?.message || fallback;
};

const normalizeHeader = (value: string) =>
  value.trim().toLocaleLowerCase().normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");

export default function ClassRosterManager({ classId, onStudentsChanged }: {
  classId: string; onStudentsChanged: () => void;
}) {
  const language = useAppLanguage();
  const t = COPY[language];
  const fileInput = useRef<HTMLInputElement>(null);
  const [fields, setFields] = useState<ClassRosterField[]>([]);
  const [students, setStudents] = useState<ClassRosterStudent[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showStudentForm, setShowStudentForm] = useState(false);
  const [showFieldForm, setShowFieldForm] = useState(false);
  const [fullName, setFullName] = useState("");
  const [studentCode, setStudentCode] = useState("");
  const [extraValues, setExtraValues] = useState<Record<string, string>>({});
  const [fieldLabel, setFieldLabel] = useState("");

  const reload = useCallback(async () => {
    const data = await getClassRoster(classId);
    setFields(data.fields);
    setStudents(data.students);
  }, [classId]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    getClassRoster(classId)
      .then((data) => {
        if (active) {
          setFields(data.fields);
          setStudents(data.students);
        }
      })
      .catch((cause: unknown) => {
        if (active) setLoadError(errorMessage(cause, t.loadError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [classId, t.loadError, attempt]);

  const downloadTemplate = () => {
    const headers = [t.fullName, t.studentCode, ...fields.map((field) => field.label)];
    const worksheet = XLSX.utils.aoa_to_sheet([headers, ["", "", ...fields.map(() => "")]]);
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, worksheet, "Students");
    XLSX.writeFile(workbook, language === "vi" ? "mau_danh_sach_sinh_vien.xlsx" : "student_roster_template.xlsx");
  };

  const saveField = async () => {
    if (!fieldLabel.trim()) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const field = await addClassRosterField(classId, fieldLabel.trim());
      setFields((current) => [...current, field].sort((a, b) => a.position - b.position));
      setFieldLabel("");
      setShowFieldForm(false);
      setNotice(t.fieldSuccess);
    } catch (fieldError: unknown) {
      setError(errorMessage(fieldError, t.genericError));
    } finally {
      setBusy(false);
    }
  };

  const removeField = async (field: ClassRosterField) => {
    if (!(await confirmDialog({ message: t.confirmDeleteField(field.label), danger: true }))) return;
    setBusy(true);
    setError("");
    try {
      await deleteClassRosterField(classId, field.id);
      setFields((current) => current.filter((item) => item.id !== field.id));
      setExtraValues((current) => {
        const next = { ...current };
        delete next[field.id];
        return next;
      });
      await reload();
    } catch (fieldError: unknown) {
      setError(errorMessage(fieldError, t.genericError));
    } finally {
      setBusy(false);
    }
  };

  const saveStudent = async () => {
    if (!fullName.trim() || !/^\d{11}$/.test(studentCode.trim())) {
      setNotice("");
      setError(t.requiredError);
      return;
    }
    const student: NewClassRosterStudent = {
      fullName: fullName.trim(),
      studentCode: studentCode.trim(),
      extraData: Object.fromEntries(fields.map((field) => [field.id, extraValues[field.id] || ""])),
    };
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await addClassRosterStudent(classId, student);
      onStudentsChanged();
      await reload();
      setFullName("");
      setStudentCode("");
      setExtraValues({});
      setShowStudentForm(false);
      setNotice(t.addSuccess);
    } catch (studentError: unknown) {
      setError(errorMessage(studentError, t.genericError));
    } finally {
      setBusy(false);
    }
  };

  const removeStudent = async (student: ClassRosterStudent) => {
    if (!(await confirmDialog({ message: t.confirmDelete(student.fullName), danger: true }))) return;
    setBusy(true);
    setError("");
    try {
      await deleteClassRosterStudent(classId, student.id);
      onStudentsChanged();
      setStudents((current) => current.filter((item) => item.id !== student.id));
    } catch (studentError: unknown) {
      setError(errorMessage(studentError, t.genericError));
    } finally {
      setBusy(false);
    }
  };

  const importFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;

    setBusy(true);
    setError("");
    setNotice("");
    try {
      const workbook = XLSX.read(await file.arrayBuffer(), { type: "array" });
      const sheet = workbook.Sheets[workbook.SheetNames[0]];
      if (!sheet) throw new Error(t.noRows);
      const matrix = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
        header: 1,
        defval: "",
        raw: false,
      });
      if (matrix.length < 2) throw new Error(t.noRows);
      const headers = matrix[0].map((cell) => String(cell ?? "").trim());
      const normalizedHeaders = headers.map(normalizeHeader);
      const nameIndex = normalizedHeaders.findIndex((header) =>
        ["ho va ten", "full name", "fullname", "name"].includes(header),
      );
      const codeIndex = normalizedHeaders.findIndex((header) =>
        ["ma so sinh vien", "mssv", "student id", "student code", "studentcode"].includes(header),
      );
      if (nameIndex < 0 || codeIndex < 0) throw new Error(t.headerError);

      const customColumns = headers.flatMap((label, index) =>
        label && index !== nameIndex && index !== codeIndex ? [{ label, index }] : [],
      );
      const customLabels = customColumns.map((column) => normalizeHeader(column.label));
      if (new Set(customLabels).size !== customLabels.length) {
        throw new Error(t.genericError);
      }

      const imported: Array<{ fullName: string; studentCode: string; values: Record<string, string> }> = [];
      const seenCodes = new Set<string>();
      for (const row of matrix.slice(1)) {
        const values = row as unknown[];
        const fullNameValue = String(values[nameIndex] ?? "").trim();
        const codeValue = String(values[codeIndex] ?? "").trim();
        if (!fullNameValue && !codeValue && values.every((cell) => String(cell ?? "").trim() === "")) continue;
        if (!fullNameValue || !/^\d{11}$/.test(codeValue)) throw new Error(t.requiredError);
        if (seenCodes.has(codeValue)) throw new Error(t.duplicateRows);
        seenCodes.add(codeValue);
        const customValues: Record<string, string> = {};
        for (const column of customColumns) {
          customValues[normalizeHeader(column.label)] = String(values[column.index] ?? "").trim();
        }
        imported.push({ fullName: fullNameValue, studentCode: codeValue, values: customValues });
      }
      if (!imported.length) throw new Error(t.noRows);
      if (imported.length > 500) throw new Error(t.tooManyRows);

      const availableFields = [...fields];
      const fieldByLabel = new Map(availableFields.map((field) => [normalizeHeader(field.label), field]));
      for (const column of customColumns) {
        const normalizedLabel = normalizeHeader(column.label);
        if (fieldByLabel.has(normalizedLabel)) continue;
        const field = await addClassRosterField(classId, column.label);
        availableFields.push(field);
        fieldByLabel.set(normalizedLabel, field);
      }

      const studentsToImport = imported.map((item) => {
        const extraData: Record<string, string> = {};
        for (const [label, value] of Object.entries(item.values)) {
          const field = fieldByLabel.get(label);
          if (field) extraData[field.id] = value;
        }
        return { fullName: item.fullName, studentCode: item.studentCode, extraData };
      });
      await importClassRoster(classId, studentsToImport);
      onStudentsChanged();
      await reload();
      if (!fullName.trim() && !studentCode.trim() && Object.values(extraValues).every((value) => !value.trim())) {
        setShowStudentForm(false);
      }
      setNotice(t.importSuccess(studentsToImport.length));
    } catch (importError: unknown) {
      setError(importError instanceof Error ? importError.message : errorMessage(importError, t.genericError));
    } finally {
      setBusy(false);
    }
  };

  if (loading || loadError) {
    return (
      <section className={styles.roster} aria-labelledby="class-roster-title">
        <h3 id="class-roster-title">{t.title}</h3>
        {loading ? <p className={styles.state} role="status">{t.loading}</p> : (
          <>
            <p className={styles.error} role="alert">{loadError}</p>
            <button type="button" className={styles.secondaryButton} onClick={() => setAttempt(n => n + 1)}>
              {t.retry}
            </button>
          </>
        )}
      </section>
    );
  }

  return (
    <section className={styles.roster} aria-labelledby="class-roster-title">
      <div className={styles.header}>
        <div>
          <h3 id="class-roster-title">{t.title} ({students.length})</h3>
          <p>{t.description}</p>
        </div>
        <div className={styles.toolbar}>
          <button type="button" className={styles.secondaryButton} onClick={downloadTemplate}>
            <Download size={15} /> {t.template}
          </button>
          <button type="button" className={styles.secondaryButton} onClick={() => fileInput.current?.click()} disabled={busy}>
            <Upload size={15} /> {t.importFile}
          </button>
          <input
            ref={fileInput}
            className={styles.hiddenInput}
            type="file"
            accept=".xlsx,.xls,.csv"
            onChange={(event) => void importFile(event)}
          />
          {!showStudentForm && (
            <button type="button" className={styles.primaryButton} onClick={() => { setError(""); setNotice(""); setShowStudentForm(true); }}>
              <UserPlus size={15} /> {t.addStudent}
            </button>
          )}
        </div>
      </div>

      <p className={styles.fileHint}>{t.fileHint}</p>
      {error && <p className={styles.error} role="alert">{error}</p>}
      {notice && <p className={styles.notice} role="status">{notice}</p>}

      <div className={styles.fieldTools}>
        <button type="button" className={styles.linkButton} onClick={() => setShowFieldForm((value) => !value)}>
          <Plus size={14} /> {t.addField}
        </button>
        {showFieldForm && (
          <div className={styles.fieldForm}>
            <input
              value={fieldLabel}
              onChange={(event) => setFieldLabel(event.target.value)}
              placeholder={t.fieldPlaceholder}
              aria-label={t.fieldName}
              maxLength={80}
            />
            <button type="button" className={styles.primaryButton} disabled={busy || !fieldLabel.trim()} onClick={() => void saveField()}>
              {t.saveField}
            </button>
          </div>
        )}
      </div>

      {showStudentForm && (
        <div className={styles.studentForm}>
          <h4 className={styles.studentFormTitle}>{t.addStudent}</h4>
          <label>
            <span>{t.fullName} <b>*</b></span>
            <input value={fullName} maxLength={100} onChange={(event) => setFullName(event.target.value)} />
          </label>
          <label>
            <span>{t.studentCode} <b>*</b></span>
            <input
              value={studentCode}
              inputMode="numeric"
              maxLength={11}
              onChange={(event) => setStudentCode(event.target.value.replace(/\D/g, "").slice(0, 11))}
            />
          </label>
          {fields.map((field) => (
            <label key={field.id}>
              <span>{field.label}</span>
              <input
                value={extraValues[field.id] ?? ""}
                maxLength={500}
                onChange={(event) => setExtraValues((current) => ({ ...current, [field.id]: event.target.value }))}
              />
            </label>
          ))}
          <div className={styles.formActions}>
            <button type="button" className={styles.secondaryButton} onClick={() => { setError(""); setShowStudentForm(false); }}>{t.cancel}</button>
            <button type="button" className={styles.primaryButton} disabled={busy} onClick={() => void saveStudent()}>{t.add}</button>
          </div>
        </div>
      )}

      {students.length === 0 ? (
        <p className={styles.state}>{t.empty}</p>
      ) : (
        <div className={styles.tableWrap}>
          <table>
            <thead>
              <tr>
                <th>{t.fullName}</th>
                <th>{t.studentCode}</th>
                {fields.map((field) => (
                  <th key={field.id}>
                    <span className={styles.fieldHeading}>
                      {field.label}
                      <button type="button" aria-label={t.deleteField + ": " + field.label} disabled={busy} onClick={() => void removeField(field)}>
                        <Trash2 size={12} />
                      </button>
                    </span>
                  </th>
                ))}
                <th aria-label={t.delete} />
              </tr>
            </thead>
            <tbody>
              {students.map((student) => (
                <tr key={student.id}>
                  <td>{student.fullName}</td>
                  <td>{student.studentCode}</td>
                  {fields.map((field) => <td key={field.id}>{student.extraData?.[field.id] || "—"}</td>)}
                  <td>
                    <button type="button" className={styles.deleteButton} aria-label={t.delete + ": " + student.fullName} disabled={busy} onClick={() => void removeStudent(student)}>
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
