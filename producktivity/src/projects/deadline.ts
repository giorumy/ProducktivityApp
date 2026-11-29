const MILLISECONDS_PER_DAY = 24 * 60 * 60 * 1000;

export function deadlineCountdown(dueDate: string, completed: boolean, now = new Date()): string | null {
  if (completed) return null;

  const [year, month, day] = dueDate.split("-").map(Number);
  const deadline = Date.UTC(year, month - 1, day);
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  if (!Number.isFinite(deadline)) return "Deadline unavailable";

  const daysRemaining = Math.round((deadline - today) / MILLISECONDS_PER_DAY);
  if (daysRemaining > 1) return `${daysRemaining} days left`;
  if (daysRemaining === 1) return "1 day left";
  if (daysRemaining === 0) return "Due today";

  const overdueDays = Math.abs(daysRemaining);
  return overdueDays === 1 ? "1 day overdue" : `${overdueDays} days overdue`;
}
