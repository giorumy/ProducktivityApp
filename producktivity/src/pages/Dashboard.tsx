import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { createTask, deleteTask, listTasks, updateTask } from "../tasks/api";
import { listProjects, updateProjectTask, type Project, type ProjectTask } from "../projects/api";
import { getDeadlineCountdown } from "../projects/deadline";
import { getSession, type User, type UserRole } from "../auth/api";
import ProjectLeaderDashboard from "./ProjectLeaderDashboard";
import FriendsPanel from "./FriendsPanel";
import ProfilePage from "./ProfilePage";
import PetCompanion from "../pets/PetCompanion";
import TaskPoints, { DEFAULT_TASK_POINTS } from "../components/TaskPoints";
import "./Dashboard.css";

export interface Task {
  id: string;
  title: string;
  completed: boolean;
  is_project_task?: boolean;
  project_id?: string;
  project_task_id?: string;
  project_title?: string;
  points?: number;
}

interface DashboardProps {
  onSignOut: () => void;
  username?: string;
  role?: UserRole;
  initialTasks?: Task[];
  onAccountChange?: (user: User) => void;
}

interface RemovedTask {
  task: Task;
  index: number;
}

type DashboardTab = "tasks" | "projects" | "friends" | "profile";

const TAB_ORDER: DashboardTab[] = ["tasks", "projects", "friends", "profile"];
const TAB_TITLES: Record<DashboardTab, string> = {
  tasks: "My Tasks",
  projects: "My Projects",
  friends: "Friends",
  profile: "Profile & settings",
};

const APP_NAME = "Producktivity";
const UNDO_WINDOW_MS = 5000;

export default function Dashboard({
  onSignOut,
  username,
  role = "member",
  initialTasks = [],
  onAccountChange,
}: DashboardProps) {
  if (role === "project_leader") {
    return <ProjectLeaderDashboard onSignOut={onSignOut} username={username} onAccountChange={onAccountChange} />;
  }
  return (
    <TasksDashboard
      onSignOut={onSignOut}
      username={username}
      initialTasks={initialTasks}
      onAccountChange={onAccountChange}
    />
  );
}

function TasksDashboard({ onSignOut, username, initialTasks = [], onAccountChange }: Omit<DashboardProps, "role">) {
  const [activeTab, setActiveTab] = useState<DashboardTab>("tasks");
  const [tasks, setTasks] = useState<Task[]>(initialTasks);
  const [projects, setProjects] = useState<Project[]>([]);
  const currentUserId = getSession()?.user.id ?? null;
  const [tasksLoaded, setTasksLoaded] = useState(false);
  const [projectError, setProjectError] = useState("");
  const [draft, setDraft] = useState("");
  const [adding, setAdding] = useState(false);
  const [removed, setRemoved] = useState<RemovedTask | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const undoTimer = useRef<number | undefined>(undefined);
  const tasksTabRef = useRef<HTMLButtonElement>(null);
  const projectsTabRef = useRef<HTMLButtonElement>(null);
  const friendsTabRef = useRef<HTMLButtonElement>(null);
  const profileTabRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    let active = true;
    listTasks()
      .then((loadedTasks) => {
        if (!active) return;
        setTasks(loadedTasks);
        setTasksLoaded(true);
      })
      .catch(() => {});
    listProjects()
      .then((loadedProjects) => {
        if (active) setProjects(loadedProjects);
      })
      .catch((err: unknown) => {
        if (active) setProjectError(err instanceof Error ? err.message : "Unable to load shared projects.");
      });
    return () => {
      active = false;
      window.clearTimeout(undoTimer.current);
    };
  }, []);

  const completedCount = tasks.filter((g) => g.completed).length;
  const percent = tasks.length === 0 ? 0 : Math.round((completedCount / tasks.length) * 100);
  // Each task's points come from the AI when it's created
  const points = tasks
    .filter((task) => task.completed)
    .reduce((total, task) => total + (task.points ?? DEFAULT_TASK_POINTS), 0);

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const index = TAB_ORDER.indexOf(activeTab);
    let nextTab: DashboardTab;
    if (event.key === "Home") {
      nextTab = TAB_ORDER[0];
    } else if (event.key === "End") {
      nextTab = TAB_ORDER[TAB_ORDER.length - 1];
    } else if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      nextTab = TAB_ORDER[(index + 1) % TAB_ORDER.length];
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      nextTab = TAB_ORDER[(index - 1 + TAB_ORDER.length) % TAB_ORDER.length];
    } else {
      return;
    }
    event.preventDefault();
    setActiveTab(nextTab);
    const refs = { tasks: tasksTabRef, projects: projectsTabRef, friends: friendsTabRef, profile: profileTabRef };
    refs[nextTab].current?.focus();
  }

  //connect backend calls with task handlers

  function addTask(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const title = draft.trim();
    if (!title || adding) return;
    setDraft("");
    setAdding(true);
    createTask(title)
      .then((task) => setTasks((prev) => [...prev, task]))
      .catch(() => setDraft(title))
      .finally(() => setAdding(false));
  }

  function toggleTask(id: string) {
    const task = tasks.find((item) => item.id === id);
    if (!task) return;
    const completed = !task.completed;
    setTasks((prev) => prev.map((item) => (item.id === id ? { ...item, completed } : item)));
    updateTask(id, { completed })
      .then(() => {
        if (task.is_project_task && task.project_id && task.project_task_id) {
          setProjects((current) => current.map((project) => project.id === task.project_id
            ? {
              ...project,
              tasks: project.tasks.map((item) => item.id === task.project_task_id
                ? { ...item, completed }
                : item),
            }
            : project));
        }
      })
      .catch(() => {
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
      const updated = await updateProjectTask(projectId, task.id, { completed });
      setProjects((current) => current.map((project) => project.id === projectId
        ? { ...project, tasks: project.tasks.map((item) => item.id === updated.id ? updated : item) }
        : project));
      setTasks((current) => current.map((item) => (
        item.is_project_task && item.project_id === projectId && item.project_task_id === updated.id
          ? { ...item, completed: updated.completed }
          : item
      )));
    } catch (err) {
      setProjectError(err instanceof Error ? err.message : "Unable to update the project task.");
    }
  }

  return (
    <div className="dash">
      <aside className="dash-sidebar" aria-label="Sidebar">
        <p className="dash-brand">{APP_NAME}</p>
        {username && <p className="dash-user">{username}</p>}
        <nav className="dash-nav" role="tablist" aria-label="Dashboard sections" aria-orientation="vertical">
          <button
            ref={tasksTabRef}
            id="tab-my-tasks"
            type="button"
            role="tab"
            className="dash-nav-item"
            aria-selected={activeTab === "tasks"}
            aria-controls="my-tasks"
            tabIndex={activeTab === "tasks" ? 0 : -1}
            onClick={() => setActiveTab("tasks")}
            onKeyDown={handleTabKeyDown}
          >
            My Tasks
          </button>
          <button
            ref={projectsTabRef}
            id="tab-my-projects"
            type="button"
            role="tab"
            className="dash-nav-item"
            aria-selected={activeTab === "projects"}
            aria-controls="my-projects"
            tabIndex={activeTab === "projects" ? 0 : -1}
            onClick={() => setActiveTab("projects")}
            onKeyDown={handleTabKeyDown}
          >
            My Projects
          </button>
          <button
            ref={friendsTabRef}
            id="tab-friends"
            type="button"
            role="tab"
            className="dash-nav-item"
            aria-selected={activeTab === "friends"}
            aria-controls="friends"
            tabIndex={activeTab === "friends" ? 0 : -1}
            onClick={() => setActiveTab("friends")}
            onKeyDown={handleTabKeyDown}
          >
            Friends
          </button>
          <button
            ref={profileTabRef}
            id="tab-profile"
            type="button"
            role="tab"
            className="dash-nav-item"
            aria-selected={activeTab === "profile"}
            aria-controls="profile"
            tabIndex={activeTab === "profile" ? 0 : -1}
            onClick={() => setActiveTab("profile")}
            onKeyDown={handleTabKeyDown}
          >
            Profile
          </button>
        </nav>
        <button type="button" className="dash-btn dash-btn-quiet dash-signout" onClick={onSignOut}>
          Sign out
        </button>
      </aside>

      <main className="dash-main">
        <header className="dash-header">
          <h1 className="dash-title">{TAB_TITLES[activeTab]}</h1>
          {activeTab === "tasks" && (
            <p className="dash-points" aria-label={`${points} points earned`}>
              <strong>{points}</strong> points
            </p>
          )}
        </header>

        {activeTab === "tasks" && (
          <section className="dash-stage" aria-label="Pet companion" data-slot="pet-companion">
            {/* Points are only sent once the tasks have loaded, so the duck never sees a temporary 0 */}
            <PetCompanion points={tasksLoaded ? points : null} />
          </section>
        )}

        {activeTab === "friends" && (
          <div id="friends" role="tabpanel" aria-labelledby="tab-friends">
            <FriendsPanel />
          </div>
        )}

        {activeTab === "profile" && (
          <div id="profile" role="tabpanel" aria-labelledby="tab-profile">
            <ProfilePage onAccountChange={onAccountChange} />
          </div>
        )}

        <section
          className="dash-panel"
          id="my-projects"
          role="tabpanel"
          aria-labelledby="tab-my-projects"
          tabIndex={0}
          hidden={activeTab !== "projects"}
        >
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
                const deadlineCountdown = getDeadlineCountdown(project.due_date);
                const groupLeader = project.members.find((member) => member.id === project.owner_id);
                return (
                  <li key={project.id} className="dash-project">
                    <div className="dash-project-head">
                      <div>
                        <h3>{project.title}</h3>
                        {groupLeader && (
                          <p className="dash-project-leader">Group leader: {groupLeader.username}</p>
                        )}
                      </div>
                      <span>{project.completed ? "Completed" : "In progress"}</span>
                    </div>
                    <p className="dash-muted">
                      Timeline: <time dateTime={project.start_date}>{project.start_date}</time>
                      {" – "}
                      <time dateTime={project.due_date}>{project.due_date}</time>
                    </p>
                    <p className="dash-deadline-countdown" data-overdue={deadlineCountdown.overdue}>
                      {deadlineCountdown.label}
                    </p>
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
                        {project.tasks.map((task) => {
  const assignee = project.members.find(
    (member) => member.id === task.assignee_id
  );

  const canChangeStatus = task.assignee_id === currentUserId;

  return (
    <li key={task.id} data-done={task.completed}>
      <label
        className={
          canChangeStatus
            ? "dash-check"
            : "dash-check dash-check--disabled"
        }
      >
        <input
          type="checkbox"
          checked={task.completed}
          disabled={!canChangeStatus}
          aria-label={
            assignee
              ? `${task.title}, assigned to ${assignee.username}`
              : `${task.title}, unassigned`
          }
          onChange={(event) =>
            void toggleProjectTask(
              project.id,
              task,
              event.target.checked
            )
          }
        />
        <span className="dash-check-box" aria-hidden="true" />
        <span className="dash-item-title">{task.title}</span>
        <span className="dash-item-assignee">
          Assigned to: {assignee?.username ?? "Unassigned"}
        </span>
      </label>

      <TaskPoints points={task.points} />
    </li>
  );
})}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section
          className="dash-panel"
          id="my-tasks"
          role="tabpanel"
          aria-labelledby="tab-my-tasks"
          tabIndex={0}
          hidden={activeTab !== "tasks"}
        >
          <div className="dash-progress-head">
            <h2 className="dash-heading">My Tasks</h2>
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
            <button type="submit" className="dash-btn dash-btn-primary" disabled={!draft.trim() || adding}>
              {adding ? "Scoring…" : "Add task"}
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
                          {task.is_project_task && task.project_title && (
                            <span className="dash-item-project">Project: {task.project_title}</span>
                          )}
                        </label>
                        <TaskPoints points={task.points} />

                        {!task.is_project_task && (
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
                        )}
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