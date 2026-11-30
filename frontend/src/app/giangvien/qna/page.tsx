import { Suspense } from "react";
import LecturerLayout from "../../../page/giangvien/layoutGV";
import LecturerQuestionWorkspace from "../../../page/giangvien/LecturerQuestionWorkspace";

export default function Page() {
  return (
    <LecturerLayout>
      <Suspense fallback={null}>
        <LecturerQuestionWorkspace />
      </Suspense>
    </LecturerLayout>
  );
}
