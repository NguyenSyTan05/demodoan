export type LearningProcessing = {
  processing: boolean;
  failed: boolean;
  total?: number;
  completed?: number;
  waitingForQuota?: boolean;
  waitingForApproval?: boolean;
  retrying?: boolean;
};

type Props = {
  status: LearningProcessing;
  t: (vi: string, en: string) => string;
  className?: string;
};

export default function LearningProcessingStatus({ status, t, className }: Props) {
  const { total = 0, completed = 0, processing, failed, waitingForQuota, waitingForApproval, retrying } = status;
  if (!processing && !failed && !total) return null;
  const messages = [
    processing && (
      waitingForQuota ? t("Đang chờ hạn mức AI.", "Waiting for AI quota.")
      : waitingForApproval ? t("Có học liệu đang chờ quyền xử lý AI.", "Some materials are awaiting approval for AI processing.")
      : retrying ? t("AI đang thử xử lý lại học liệu.", "AI is retrying course materials.")
      : t("AI đang xử lý học liệu.", "AI is processing course materials.")
    ),
    failed && t("Một số học liệu chưa xử lý được.", "Some course materials could not be processed."),
    !processing && !failed && t("Đã xử lý xong học liệu.", "Course material processing is complete."),
    total > 0 && t(`${completed}/${total} tác vụ đã xong.`, `${completed}/${total} jobs completed.`),
  ];
  return <p className={className} role="status">{messages.filter(Boolean).join(" ")}</p>;
}
