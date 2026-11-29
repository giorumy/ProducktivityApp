const MILLISECONDS_PER_DAY = 24 * 60 * 60 * 1000;

export interface DeadlineCountdown {
  label: string;
  overdue: boolean;
}

export function getDeadlineCountdown(dueDate: string, referenceDate = new Date()): DeadlineCountdown {
  const [year, month, day] = dueDate.split("-").map(Number);
  const dueDay = Date.UTC(year, month - 1, day);
  const today = Date.UTC(referenceDate.getFullYear(), referenceDate.getMonth(), referenceDate.getDate());
  const daysRemaining = Math.round((dueDay - today) / MILLISECONDS_PER_DAY);

  if (daysRemaining < 0) {
    const daysOverdue = Math.abs(daysRemaining);
    return {
      label: `Overdue by ${daysOverdue} ${daysOverdue === 1 ? "day" : "days"}`,
      overdue: true,
    };
  }
  if (daysRemaining === 0) return { label: "Due today", overdue: false };
  if (daysRemaining === 1) return { label: "Due tomorrow", overdue: false };
  return { label: `${daysRemaining} days remaining`, overdue: false };
}