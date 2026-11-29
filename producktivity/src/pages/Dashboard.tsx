import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createTask, deleteTask, listTasks, updateTask } from "../tasks/api";
import {
  getProjectPoints,
  listProjects,
  updateProjectTask,
  type Project,
  type ProjectTask,
} from "../projects/api";
import { deadlineCountdown } from "../projects/deadline";
import type { UserRole } from "../auth/api";
import ProjectLeaderDashboard from "./ProjectLeaderDashboard";
import "./Dashboard.css";

export interface Task {
  id: string;
  title: string;
  completed: boolean;
}

interface DashboardProps {
  onSignOut: () => void;
  username?: string;
  role?: UserRole;
  initialTasks?: Task[];
}

interface RemovedTask {
  task: Task;
  index: number;
}

const APP_NAME = "Producktivity";
const POINTS_PER_GOAL = 10; //temporary point value; replace with backend values
const UNDO_WINDOW_MS = 5000;

export default function Dashboard({ onSignOut, username, role = "member", initialTasks = [] }: DashboardProps) {
  if (role === "project_leader") {
    return <ProjectLeaderDashboard onSignOut={onSignOut} username={username} />;
  }
  return <TasksDashboard onSignOut={onSignOut} username={username} initialTasks={initialTasks} />;
}

function TasksDashboard({ onSignOut, username, initialTasks = [] }: Omit<DashboardProps, "role">) {
  const [tasks, setTasks] = useState<Task[]>(initialTasks);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectPoints, setProjectPoints] = useState(0);
  const [projectError, setProjectError] = useState("");
  const [draft, setDraft] = useState("");
  const [removed, setRemoved] = useState<RemovedTask | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const undoTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    let active = true;
    listTasks()
      .then((loadedTasks) => {
        if (active) setTasks(loadedTasks);
      })
      .catch(() => {});
    listProjects()
      .then((loadedProjects) => {
        if (active) setProjects(loadedProjects);
      })
      .catch((err: unknown) => {
        if (active) setProjectError(err instanceof Error ? err.message : "Unable to load shared projects.");
      });
    getProjectPoints()
      .then(({ project_points }) => {
        if (active) setProjectPoints(project_points);
      })
      .catch((err: unknown) => {
        if (active) setProjectError(err instanceof Error ? err.message : "Unable to load project points.");
      });
    return () => {
      active = false;
      window.clearTimeout(undoTimer.current);
    };
  }, []);

  const completedCount = tasks.filter((g) => g.completed).length;
  const percent = tasks.length === 0 ? 0 : Math.round((completedCount / tasks.length) * 100);
  const points = completedCount * POINTS_PER_GOAL;

  //connect backend calls with task handlers

  function addTask(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const title = draft.trim();
    if (!title) return;
    setDraft("");
    createTask(title)
      .then((task) => setTasks((prev) => [...prev, task]))
      .catch(() => setDraft(title));
  }

  function toggleTask(id: string) {
    const task = tasks.find((item) => item.id === id);
    if (!task) return;
    const completed = !task.completed;
    setTasks((prev) => prev.map((item) => (item.id === id ? { ...item, completed } : item)));
    updateTask(id, { completed }).catch(() => {
      setTasks((prev) => prev.map((item) => (item.id === id ? { ...item, completed: task.completed } : item)));
    });
  }

  function startEdit(task: Task) {
    setEditingId(task.id);
    setEditText(task.title);
  }

  function saveEdit(id: string) {
    const title = editText.trim();
    if (!title) return;
    const previous = tasks.find((task) => task.id === id)?.title;
    setEditingId(null);
    setEditText("");
    setTasks((prev) => prev.map((task) => (task.id === id ? { ...task, title } : task)));
    updateTask(id, { title }).catch(() => {
      setTasks((prev) => prev.map((task) => (
        task.id === id && previous !== undefined ? { ...task, title: previous } : task
      )));
    });
  }

  function cancelEdit() {
    setEditingId(null);
    setEditText("");
  }

  function removeTask(id: string) {
    const index = tasks.findIndex((g) => g.id === id);
    if (index === -1) return;
    setRemoved({ task: tasks[index], index });
    setTasks((prev) => prev.filter((g) => g.id !== id));
    deleteTask(id).catch(() => {
      setTasks((prev) => {
        const next = [...prev];
        next.splice(Math.min(index, next.length), 0, tasks[index]);
        return next;
      });
      setRemoved(null);
    });
    window.clearTimeout(undoTimer.current);
    undoTimer.current = window.setTimeout(() => setRemoved(null), UNDO_WINDOW_MS);
  }

  function undoRemove() {
    if (!removed) return;
    const { task, index } = removed;
    createTask(task.title, task.completed)
      .then((restored) => setTasks((prev) => {
        const next = [...prev];
        next.splice(Math.min(index, next.length), 0, restored);
        return next;
      }))
      .catch(() => {});
    setRemoved(null);
    window.clearTimeout(undoTimer.current);
    setRemoved(null);
    window.clearTimeout(undoTimer.current);
  }

  async function toggleProjectTask(projectId: string, task: ProjectTask, completed: boolean) {
    setProjectError("");
    try {
      const update = await updateProjectTask(projectId, task.id, { completed });
      setProjectPoints(update.project_points);
      setProjects((current) => current.map((project) => project.id === projectId
        ? {
          ...project,
          completed: update.project_completed,
          tasks: project.tasks.map((item) => item.id === update.task.id ? update.task : item),
        }
        : project));
    } catch (err) {
      setProjectError(err instanceof Error ? err.message : "Unable to update the project task.");
    }
  }

  return (
    <div className="dash">
      <aside className="dash-sidebar" aria-label="Sidebar">
        <p className="dash-brand">{APP_NAME}</p>
        {username && <p className="dash-user">{username}</p>}
        <nav className="dash-nav" aria-label="Main">
          <a className="dash-nav-item" href="#goals" aria-current="page">
            Tasks
          </a>
        </nav>
        <button type="button" className="dash-btn dash-btn-quiet dash-signout" onClick={onSignOut}>
          Sign out
        </button>
      </aside>

      <main className="dash-main" id="tasks">
        <header className="dash-header">
          <h1 className="dash-title">Dashboard</h1>
          <p className="dash-points" aria-label={`${points} points earned`}>
            <strong>{points + projectPoints}</strong> points
          </p>
        </header>

        {/* duck companion placeholder*/}
        <section className="dash-stage" aria-label="Pet companion" data-slot="pet-companion" />

        <section className="dash-panel" aria-labelledby="shared-projects-heading">
          <div className="dash-progress-head">
            <h2 id="shared-projects-heading" className="dash-heading dash-projects-heading">My Projects</h2>
            <p className="dash-muted">{projects.length} shared</p>
          </div>
          {projectError && <p className="dash-error" role="alert">{projectError}</p>}
          {projects.length === 0 ? (
            <p className="dash-empty">No projects have been shared with you yet.</p>
          ) : (
            <ul className="dash-project-list">
              {projects.map((project) => {
                const projectCompletedCount = project.tasks.filter((task) => task.completed).length;
                const projectPercent = project.tasks.length === 0
                  ? 0
                  : Math.round((projectCompletedCount / project.tasks.length) * 100);
                const countdown = deadlineCountdown(project.due_date, project.completed);
                return (
                  <li key={project.id} className="dash-project">
                    <div className="dash-project-head">
                      <h3>{project.title}</h3>
                      <span>{project.completed ? "Completed" : "In progress"}</span>
                    </div>
                    <p className="dash-muted">
                      Timeline: <time dateTime={project.start_date}>{project.start_date}</time>
                      {" – "}
                      <time dateTime={project.due_date}>{project.due_date}</time>
                    </p>
                    {countdown && <p className="dash-deadline">{countdown}</p>}
                    {project.description && <p>{project.description}</p>}
                    <div className="dash-progress-head">
                      <p className="dash-muted">
                        {projectCompletedCount} of {project.tasks.length} tasks complete
                      </p>
                    </div>
                    <div
                      className="dash-bar"
                      role="progressbar"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={projectPercent}
                      aria-label={`${project.title} task completion`}
                    >
                      <div className="dash-bar-fill" style={{ transform: `scaleX(${projectPercent / 100})` }} />
                    </div>
                    {project.tasks.length === 0 ? (
                      <p className="dash-empty">No tasks in this project yet.</p>
                    ) : (
                      <ul className="dash-project-tasks">
                        {project.tasks.map((task) => (
                          <li key={task.id} data-done={task.completed}>
                            <div className="dash-project-task-row">
                              <label className="dash-check">
                                <input
                                  type="checkbox"
                                  checked={task.completed}
                                  onChange={(event) => void toggleProjectTask(project.id, task, event.target.checked)}
                                />
                                <span className="dash-check-box" aria-hidden="true" />
                                <span className="dash-item-title">{task.title}</span>
                              </label>
                              {task.completed_by && (
                                <span className="dash-project-completer">Completed by {task.completed_by}</span>
                              )}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="dash-panel" aria-labelledby="progress-heading">
          <div className="dash-progress-head">
            <h2 id="progress-heading" className="dash-heading">Progress</h2>
            <p className="dash-muted">
              {completedCount} of {tasks.length} complete
            </p>
          </div>
          <div
            className="dash-bar"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
            aria-label="Task completion"
          >
            <div className="dash-bar-fill" style={{ transform: `scaleX(${percent / 100})` }} />
          </div>

          <form className="dash-add" onSubmit={addTask}>
            <label htmlFor="new-task" className="dash-sr">
              New task
            </label>
            <input
              id="new-task"
              className="dash-input"
              type="text"
              placeholder="Add a task"
              value={draft}
              maxLength={120}
              onChange={(e) => setDraft(e.target.value)}
              autoComplete="off"
            />
            <button type="submit" className="dash-btn dash-btn-primary" disabled={!draft.trim()}>
              Add task
            </button>
          </form>

          {tasks.length === 0 ? (
            <p className="dash-empty">No tasks for now!</p>
          ) : (
            <ul className="dash-list">
              {tasks.map((task) => {
                const isEditing = task.id === editingId;
                return (
                  <li key={task.id} className="dash-item" data-done={task.completed}>
                    {isEditing ? (
                      <div className="dash-edit-row" style={{ display: "flex", width: "100%", gap: "8px", alignItems: "center" }}>
                        <input
                          type="text"
                          className="dash-input"
                          value={editText}
                          maxLength={120}
                          onChange={(e) => setEditText(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") saveEdit(task.id);
                            if (e.key === "Escape") cancelEdit();
                          }}
                          autoFocus
                        />
                        <button
                          type="button"
                          className="dash-btn dash-btn-primary"
                          onClick={() => saveEdit(task.id)}
                          disabled={!editText.trim()}
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          className="dash-btn dash-btn-quiet"
                          onClick={cancelEdit}
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <>
                        <label className="dash-check">
                          <input
                            type="checkbox"
                            checked={task.completed}
                            onChange={() => toggleTask(task.id)}
                          />
                          <span className="dash-check-box" aria-hidden="true" />
                          <span className="dash-item-title">{task.title}</span>
                        </label>
                        <div style={{ display: "flex", gap: "4px" }}>
                          <button
                            type="button"
                            className="dash-btn dash-btn-quiet"
                            onClick={() => startEdit(task)}
                            aria-label={`Edit ${task.title}`}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="dash-btn dash-btn-quiet"
                            onClick={() => removeTask(task.id)}
                            aria-label={`Delete ${task.title}`}
                          >
                            Delete
                          </button>
                        </div>
                      </>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </main>

      {removed && (
        <div className="dash-toast" role="status">
          <span>Task deleted</span>
          <button type="button" className="dash-toast-action" onClick={undoRemove}>
            Undo
          </button>
        </div>
      )}
    </div>
  );
}