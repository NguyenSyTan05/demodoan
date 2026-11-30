import LecturerLayout from "../../../page/giangvien/layoutGV";
import ProfileSettingsPage from "../../../page/giangvien/ProfileSettingsPage";

export default function Page() {
  return (
    <LecturerLayout>
      <ProfileSettingsPage mode="settings" />
    </LecturerLayout>
  );
}
