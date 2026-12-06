"use client";

import AccountProfile from "@/components/account/AccountProfile";
import Layout from "@/components/shell/layout";
import { useStoredSession } from "@/lib/session";

export default function StudentProfile() {
  const session = useStoredSession();

  return <Layout user={session?.user}><AccountProfile role="student" /></Layout>;
}
