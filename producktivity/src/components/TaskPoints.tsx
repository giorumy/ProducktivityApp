import "./TaskPoints.css";

export const DEFAULT_TASK_POINTS = 10;

interface TaskPointsProps {
  points?: number;
}

/** The "+20" pill next to a task, showing how many points the AI gave it. */
export default function TaskPoints({ points = DEFAULT_TASK_POINTS }: TaskPointsProps) {
  return (
    <span className="task-points" title="Points the AI gave this task">
      +{points}
      <span className="task-points__sr"> points</span>
    </span>
  );
}
