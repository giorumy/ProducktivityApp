import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { getSession } from "../auth/api";
import {
  addProjectMember,
  createProject,
  createProjectTask,
  deleteProject,
  deleteProjectTask,
  listProjects,
  removeProjectMember,
  updateProject,
  updateProjectTask,
  type NewProject,
  type Project,
  type ProjectTask,
} from "../projects/api";
import { createTask, deleteTask, listTasks, updateTask, type Task as PersonalTask } from "../tasks/api";
import { getDeadlineCountdown } from "../projects/deadline";
import type { User } from "../auth/api";
import FriendsPanel from "./FriendsPanel";
import ProfilePage from "./ProfilePage";
import "./ProjectLeaderDashboard.css";
import TaskPoints, { DEFAULT_TASK_POINTS } from "../components/TaskPoints";

interface ProjectLeaderDashboardProps {
  onSignOut: () => void;
  username?: string;
  onAccountChange?: (user: User) => void;
}

const EMPTY_PROJECT: NewProject = {
  title: "",
  description: "",
  start_date: "",
  due_date: "",
};

export default function ProjectLeaderDashboard({ onSignOut, username, onAccountChange }: ProjectLeaderDashboardProps) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<PersonalTask[]>([]);
  const [draft, setDraft] = useState(EMPTY_PROJECT);
  const [taskDraft, setTaskDraft] = useState("");
  const [error, setError] = useState("");
  const [taskError, setTaskError] = useState("");
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<"projects" | "tasks" | "friends" | "profile">("projects");

  useEffect(() => {
    let active = true;
    listProjects()
      .then((loadedProjects) => {
        if (active) setProjects(loadedProjects);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Unable to load your projects.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    listTasks()
      .then((loadedTasks) => {
        if (active) setTasks(loadedTasks.filter((task) => !task.is_project_task));
      })
      .catch((err: unknown) => {
        if (active) setTaskError(err instanceof Error ? err.message : "Unable to load your tasks.");
      });
    return () => {
      active = false;
    };
  }, []);

  async function submitProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    try {
      const project = await createProject(draft);
      setProjects((current) => [...current, project]);
      setDraft(EMPTY_PROJECT);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create the project.");
    }
  }

  async function submitPersonalTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const title = taskDraft.trim();
    if (!title) return;
    setTaskError("");
    try {
      const task = await createTask(title);
      setTasks((current) => [...current, task]);
      setTaskDraft("");
    } catch (err) {
      setTaskError(err instanceof Error ? err.message : "Unable to create the task.");
    }
  }

  async function togglePersonalTask(task: PersonalTask, completed: boolean) {
    setTaskError("");
    try {
      const updated = await updateTask(task.id, { completed });
      if (updated.is_project_task && updated.project_id && updated.project_task_id) {
        setProjects((current) => current.map((project) => project.id === updated.project_id
          ? {
            ...project,
            tasks: project.tasks.map((item) => item.id === updated.project_task_id
              ? { ...item, completed: updated.completed }
              : item),
          }
          : project));
      } else {
        setTasks((current) => current.map((item) => item.id === updated.id ? updated : item));
      }
    } catch (err) {
      setTaskError(err instanceof Error ? err.message : "Unable to update the task.");
    }
  }

  async function removePersonalTask(task: PersonalTask) {
    setTaskError("");
    try {
      await deleteTask(task.id);
      setTasks((current) => current.filter((item) => item.id !== task.id));
    } catch (err) {
      setTaskError(err instanceof Error ? err.message : "Unable to delete the task.");
    }
  }

  function updateProjectState(projectId: string, update: (project: Project) => Project) {
    setError("");
    setProjects((current) => current.map((project) => project.id === projectId ? update(project) : project));
  }

  function showError(err: unknown) {
    setError(err instanceof Error ? err.message : "Unable to update the project.");
  }

  const userId = getSession()?.user.id;
  const myTasks = [
    ...tasks,
    ...projects.flatMap((project) => project.tasks
      .filter((task) => userId !== undefined && task.assignee_id === userId)
      .map((task) => ({
        id: `project:${project.id}:${task.id}`,
        title: task.title,
        completed: task.completed,
        is_project_task: true,
        project_id: project.id,
        project_task_id: task.id,
        project_title: project.title,
        points: task.points ?? DEFAULT_TASK_POINTS,
      }))),
  ];

  return (
    <div className="projects">
      <aside className="projects__sidebar" aria-label="Sidebar">
        <p className="projects__brand">Producktivity</p>
        {username && <p className="projects__user">{username}</p>}
        <nav className="projects__nav" aria-label="Main">
          <button
            type="button"
            className="projects__nav-item"
            aria-current={view === "projects" ? "page" : undefined}
            onClick={() => setView("projects")}
          >
            My Projects
          </button>
          <button
            type="button"
            className="projects__nav-item"
            aria-current={view === "tasks" ? "page" : undefined}
            onClick={() => setView("tasks")}
          >
            My Tasks
          </button>
          <button
            type="button"
            className="projects__nav-item"
            aria-current={view === "friends" ? "page" : undefined}
            onClick={() => setView("friends")}
          >
            Friends
          </button>
          <button
            type="button"
            className="projects__nav-item"
            aria-current={view === "profile" ? "page" : undefined}
            onClick={() => setView("profile")}
          >
            Profile
          </button>
        </nav>
        <button type="button" className="projects__button projects__button--quiet projects__signout" onClick={onSignOut}>
          Sign out
        </button>
      </aside>

      <main className="projects__main" id="my-tasks" hidden={view !== "tasks"}>
        <header className="projects__header">
          <div>
            <p className="projects__eyebrow">Project leader</p>
            <h1 className="projects__title">My Tasks</h1>
          </div>
        </header>
        <section className="projects__panel" aria-labelledby="leader-tasks-heading">
          <h2 id="leader-tasks-heading" className="projects__heading">My Tasks</h2>
          {taskError && <p className="projects__error" role="alert">{taskError}</p>}
          <form className="projects__inline-form" onSubmit={submitPersonalTask}>
            <label className="projects__sr" htmlFor="leader-new-task">New task</label>
            <input
              id="leader-new-task"
              maxLength={120}
              placeholder="Add a task"
              value={taskDraft}
              onChange={(event) => setTaskDraft(event.target.value)}
            />
            <button type="submit" className="projects__button" disabled={!taskDraft.trim()}>
              Add task
            </button>
          </form>
          {myTasks.length === 0 ? (
            <p className="projects__muted">No tasks for now.</p>
          ) : (
            <ul className="projects__task-list">
              {myTasks.map((task) => (
                <li key={task.id} data-completed={task.completed}>
                  <div className="projects__task-row">
                    <label className="dash-check">
                      <input
                        type="checkbox"
                        checked={task.completed}
                        onChange={(event) => void togglePersonalTask(task, event.target.checked)}
                      />
                      <span className="dash-check-box" aria-hidden="true" />
                      <span className="dash-item-title">{task.title}</span>
                      {task.is_project_task && task.project_title && (
                        <span className="dash-item-project">Project: {task.project_title}</span>
                      )}
                    </label>
                    {!task.is_project_task && (
                      <button
                        type="button"
                        className="projects__button projects__button--danger"
                        aria-label={`Delete ${task.title}`}
                        onClick={() => void removePersonalTask(task)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>

      <main className="projects__main" hidden={view !== "friends"}>
        <header className="projects__header">
          <div>
            <p className="projects__eyebrow">Project leader</p>
            <h1 className="projects__title">Friends</h1>
          </div>
        </header>
        <FriendsPanel />
      </main>

      <main className="projects__main" hidden={view !== "profile"}>
        <header className="projects__header">
          <div>
            <p className="projects__eyebrow">Project leader</p>
            <h1 className="projects__title">Profile &amp; settings</h1>
          </div>
        </header>
        {view === "profile" && <ProfilePage onAccountChange={onAccountChange} />}
      </main>

      <main className="projects__main" id="my-projects" hidden={view !== "projects"}>
        <header className="projects__header">
          <div>
            <p className="projects__eyebrow">Project leader</p>
            <h1 className="projects__title">My Projects</h1>
          </div>
        </header>

        {error && <p className="projects__error" role="alert">{error}</p>}

        <section className="projects__panel" aria-labelledby="create-project-heading">
          <h2 id="create-project-heading" className="projects__heading">Create a project</h2>
          <form className="projects__form" onSubmit={submitProject}>
            <label>
              <span>Project name</span>
              <input
                required
                maxLength={120}
                value={draft.title}
                onChange={(event) => setDraft((current) => ({ ...current, title: event.target.value }))}
              />
            </label>
            <label>
              <span>Description</span>
              <textarea
                rows={2}
                maxLength={500}
                value={draft.description}
                onChange={(event) => setDraft((current) => ({ ...current, description: event.target.value }))}
              />
            </label>
            <div className="projects__date-fields">
              <label>
                <span>Start date</span>
                <input
                  type="date"
                  required
                  value={draft.start_date}
                  max={draft.due_date || undefined}
                  onChange={(event) => setDraft((current) => ({ ...current, start_date: event.target.value }))}
                />
              </label>
              <label>
                <span>Due date</span>
                <input
                  type="date"
                  required
                  value={draft.due_date}
                  min={draft.start_date || undefined}
                  onChange={(event) => setDraft((current) => ({ ...current, due_date: event.target.value }))}
                />
              </label>
            </div>
            <button type="submit" className="projects__button projects__button--primary">
              Create project
            </button>
          </form>
        </section>

        <section className="projects__list" aria-labelledby="project-list-heading">
          <h2 id="project-list-heading" className="projects__heading">Your projects</h2>
          {loading ? (
            <p className="projects__muted">Loading projects…</p>
          ) : projects.length === 0 ? (
            <p className="projects__muted">Your projects will appear here.</p>
          ) : (
            projects.map((project) => (
              <ProjectCard
                key={project.id}
                project={project}
                onProjectUpdate={updateProjectState}
                onProjectDelete={(projectId) => {
                  setProjects((current) => current.filter((item) => item.id !== projectId));
                }}
                onError={showError}
              />
            ))
          )}
        </section>
      </main>
    </div>
  );
}

interface ProjectCardProps {
  project: Project;
  onProjectUpdate: (projectId: string, update: (project: Project) => Project) => void;
  onProjectDelete: (projectId: string) => void;
  onError: (error: unknown) => void;
}

function ProjectCard({ project, onProjectUpdate, onProjectDelete, onError }: ProjectCardProps) {
  const [memberDraft, setMemberDraft] = useState("");
  const [memberError, setMemberError] = useState("");
  const [memberRemovalError, setMemberRemovalError] = useState("");
  const [removingMemberId, setRemovingMemberId] = useState<string | null>(null);
  const [taskDraft, setTaskDraft] = useState("");
  const [addingTask, setAddingTask] = useState(false);
  const [editingTaskId, setEditingTaskId] = useState<string | null>(null);
  const [taskTitleDraft, setTaskTitleDraft] = useState("");
  const [deletingTaskId, setDeletingTaskId] = useState<string | null>(null);
  const [editingProjectDetails, setEditingProjectDetails] = useState(false);
  const [titleDraft, setTitleDraft] = useState(project.title);
  const [descriptionDraft, setDescriptionDraft] = useState(project.description);
  const [startDate, setStartDate] = useState(project.start_date);
  const [dueDate, setDueDate] = useState(project.due_date);

  function startEditingProjectDetails() {
    setTitleDraft(project.title);
    setDescriptionDraft(project.description);
    setEditingProjectDetails(true);
  }

  function cancelEditingProjectDetails() {
    setTitleDraft(project.title);
    setDescriptionDraft(project.description);
    setEditingProjectDetails(false);
  }

  async function submitProjectDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const updated = await updateProject(project.id, {
        title: titleDraft,
        description: descriptionDraft,
      });
      onProjectUpdate(project.id, (current) => ({
        ...current,
        title: updated.title,
        description: updated.description,
      }));
      setEditingProjectDetails(false);
    } catch (err) {
      onError(err);
    }
  }

  async function removeProject() {
    if (!window.confirm(`Delete "${project.title}" and all of its tasks?`)) return;
    try {
      await deleteProject(project.id);
      onProjectDelete(project.id);
    } catch (err) {
      onError(err);
    }
  }

  async function submitMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMemberError("");
    try {
      const updated = await addProjectMember(project.id, memberDraft);
      onProjectUpdate(project.id, (current) => ({ ...current, members: updated.members }));
      setMemberDraft("");
    } catch (err) {
      setMemberError(err instanceof Error ? err.message : "Unable to add this member.");
    }
  }

  async function removeMember(memberId: string) {
    setMemberRemovalError("");
    setRemovingMemberId(memberId);
    try {
      const updated = await removeProjectMember(project.id, memberId);
      onProjectUpdate(project.id, (current) => ({
        ...current,
        members: updated.members,
        tasks: updated.tasks,
      }));
    } catch (err) {
      setMemberRemovalError(err instanceof Error ? err.message : "Unable to remove this member.");
    } finally {
      setRemovingMemberId(null);
    }
  }

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (addingTask) return;
    setAddingTask(true);
    try {
      const task = await createProjectTask(project.id, taskDraft);
      onProjectUpdate(project.id, (current) => ({ ...current, tasks: [...current.tasks, task] }));
      setTaskDraft("");
    } catch (err) {
      onError(err);
    } finally {
      setAddingTask(false);
    }
  }

  function startEditingTask(task: ProjectTask) {
    setEditingTaskId(task.id);
    setTaskTitleDraft(task.title);
  }

  async function submitTaskEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const task = project.tasks.find((item) => item.id === editingTaskId);
    if (!task) return;
    try {
      const updatedTask = await updateProjectTask(project.id, task.id, { title: taskTitleDraft });
      onProjectUpdate(project.id, (current) => ({
        ...current,
        tasks: current.tasks.map((item) => item.id === updatedTask.id ? updatedTask : item),
      }));
      setEditingTaskId(null);
      setTaskTitleDraft("");
    } catch (err) {
      onError(err);
    }
  }

  async function removeTask(task: ProjectTask) {
    setDeletingTaskId(task.id);
    try {
      await deleteProjectTask(project.id, task.id);
      onProjectUpdate(project.id, (current) => ({
        ...current,
        tasks: current.tasks.filter((item) => item.id !== task.id),
      }));
    } catch (err) {
      onError(err);
    } finally {
      setDeletingTaskId(null);
    }
  }

  async function removeProjectTask(task: ProjectTask) {
    if (!window.confirm(`Delete the task "${task.title}"?`)) return;
    await removeTask(task);
  }

  async function toggleProject(completed: boolean) {
    try {
      const updated = await updateProject(project.id, { completed });
      onProjectUpdate(project.id, (current) => ({ ...current, completed: updated.completed }));
    } catch (err) {
      onError(err);
    }
  }

  async function submitTimeline(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const updated = await updateProject(project.id, { start_date: startDate, due_date: dueDate });
      onProjectUpdate(project.id, (current) => ({
        ...current,
        start_date: updated.start_date,
        due_date: updated.due_date,
      }));
    } catch (err) {
      onError(err);
    }
  }

  async function toggleTask(task: ProjectTask, completed: boolean) {
    try {
      const updatedTask = await updateProjectTask(project.id, task.id, { completed });
      onProjectUpdate(project.id, (current) => ({
        ...current,
        tasks: current.tasks.map((item) => item.id === updatedTask.id ? updatedTask : item),
      }));
    } catch (err) {
      onError(err);
    }
  }

  async function assignTask(task: ProjectTask, assigneeId: string) {
    try {
      const updatedTask = await updateProjectTask(project.id, task.id, {
        assignee_id: assigneeId || null,
      });
      onProjectUpdate(project.id, (current) => ({
        ...current,
        tasks: current.tasks.map((item) => item.id === updatedTask.id ? updatedTask : item),
      }));
    } catch (err) {
      onError(err);
    }
  }

  const completedTasks = project.tasks.filter((task) => task.completed).length;
  const taskProgress = project.tasks.length === 0
    ? 0
    : Math.round((completedTasks / project.tasks.length) * 100);
  const deadlineCountdown = getDeadlineCountdown(project.due_date);

  return (
    <article className="projects__card" data-completed={project.completed}>
      <div className="projects__card-header">
        <div>
          <h3 className="projects__card-title">{project.title}</h3>
          <p className="projects__timeline">
            <time dateTime={project.start_date}>{project.start_date}</time>
            <span aria-hidden="true"> – </span>
            <time dateTime={project.due_date}>{project.due_date}</time>
          </p>
          <p className="projects__deadline-countdown" data-overdue={deadlineCountdown.overdue}>
            {deadlineCountdown.label}
          </p>
        </div>
        <div className="projects__card-actions">
          <label className="projects__complete">
            <input
              type="checkbox"
              checked={project.completed}
              onChange={(event) => void toggleProject(event.target.checked)}
            />
            Completed
          </label>
          {!editingProjectDetails && (
            <button type="button" className="projects__button" onClick={startEditingProjectDetails}>
              Edit project
            </button>
          )}
          <button type="button" className="projects__button projects__button--danger" onClick={() => void removeProject()}>
            Delete project
          </button>
        </div>
      </div>
      {!editingProjectDetails && project.description && (
        <p className="projects__description">{project.description}</p>
      )}
      {editingProjectDetails && (
        <form className="projects__form projects__details-form" onSubmit={submitProjectDetails}>
          <label>
            <span>Project name</span>
            <input
              required
              maxLength={120}
              value={titleDraft}
              onChange={(event) => setTitleDraft(event.target.value)}
            />
          </label>
          <label>
            <span>Description</span>
            <textarea
              rows={2}
              maxLength={500}
              value={descriptionDraft}
              onChange={(event) => setDescriptionDraft(event.target.value)}
            />
          </label>
          <div className="projects__task-actions">
            <button
              type="submit"
              className="projects__button"
              disabled={titleDraft.trim() === project.title && descriptionDraft === project.description}
            >
              Save project details
            </button>
            <button type="button" className="projects__button" onClick={cancelEditingProjectDetails}>
              Cancel
            </button>
          </div>
        </form>
      )}
      <form className="projects__timeline-form" onSubmit={submitTimeline}>
        <label>
          <span>Start date</span>
          <input
            type="date"
            required
            value={startDate}
            max={dueDate}
            onChange={(event) => setStartDate(event.target.value)}
          />
        </label>
        <label>
          <span>Due date</span>
          <input
            type="date"
            required
            value={dueDate}
            min={startDate}
            onChange={(event) => setDueDate(event.target.value)}
          />
        </label>
        <button type="submit" className="projects__button" disabled={
          startDate === project.start_date && dueDate === project.due_date
        }>
          Update timeline
        </button>
      </form>

      <div className="projects__members">
        <h4>Members ({project.members.length})</h4>
        <ul>
          {project.members.map((member) => (
            <li key={member.id}>
              {member.username}
              {member.id !== project.owner_id && (
                <button
                  type="button"
                  className="projects__member-remove"
                  aria-label={`Remove ${member.username} from project`}
                  title={`Remove ${member.username}`}
                  disabled={Boolean(removingMemberId)}
                  onClick={() => void removeMember(member.id)}
                >
                  x
                </button>
              )}
            </li>
          ))}
        </ul>
        {memberRemovalError && <p className="projects__error" role="alert">{memberRemovalError}</p>}
        <form className="projects__inline-form" onSubmit={submitMember}>
          <label className="projects__sr" htmlFor={`member-${project.id}`}>Member username or email</label>
          <input
            id={`member-${project.id}`}
            value={memberDraft}
            placeholder="Username or email"
            aria-invalid={Boolean(memberError)}
            aria-describedby={memberError ? `member-error-${project.id}` : undefined}
            onChange={(event) => {
              setMemberDraft(event.target.value);
              setMemberError("");
            }}
          />
          <button type="submit" className="projects__button" disabled={!memberDraft.trim()}>
            Add member
          </button>
        </form>
        {memberError && (
          <p id={`member-error-${project.id}`} className="projects__error" role="alert">
            {memberError}
          </p>
        )}
      </div>

      <div className="projects__tasks">
        <div className="projects__task-heading">
          <h4>Tasks</h4>
          <span>{completedTasks} of {project.tasks.length} complete</span>
        </div>
        <div
          className="projects__progress"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={taskProgress}
          aria-label={`${project.title} task completion`}
        >
          <div className="projects__progress-fill" style={{ transform: `scaleX(${taskProgress / 100})` }} />
        </div>
        {project.tasks.length === 0 ? (
          <p className="projects__muted">No tasks yet.</p>
        ) : (
          <ul className="projects__task-list">
            {project.tasks.map((task) => (
              <li key={task.id} data-completed={task.completed}>
                {editingTaskId === task.id ? (
                  <form className="projects__inline-form projects__task-edit" onSubmit={submitTaskEdit}>
                    <label className="projects__sr" htmlFor={`edit-task-${project.id}-${task.id}`}>Task name</label>
                    <input
                      id={`edit-task-${project.id}-${task.id}`}
                      required
                      maxLength={120}
                      value={taskTitleDraft}
                      onChange={(event) => setTaskTitleDraft(event.target.value)}
                    />
                    <div className="projects__task-actions">
                      <button type="submit" className="projects__button" disabled={!taskTitleDraft.trim()}>
                        Save
                      </button>
                      <button
                        type="button"
                        className="projects__button"
                        onClick={() => {
                          setEditingTaskId(null);
                          setTaskTitleDraft("");
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="projects__task-row">
                    <label className="dash-check">
                      <input
                        type="checkbox"
                        checked={task.completed}
                        onChange={(event) => void toggleTask(task, event.target.checked)}
                      />
                      <span className="dash-check-box" aria-hidden="true" />
                      <span className="dash-item-title">{task.title}</span>
                    </label>
                    <TaskPoints points={task.points} />
                    <div className="projects__task-actions">
                      <button type="button" className="projects__button" onClick={() => startEditingTask(task)}>
                        Edit
                      </button>
                      <button
                        type="button"
                        className="projects__button projects__button--danger"
                        aria-label={`Delete task ${task.title}`}
                        disabled={Boolean(deletingTaskId)}
                        onClick={() => void removeProjectTask(task)}
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                )}
                {editingTaskId !== task.id && (
                  <label className="projects__task-assignee">
                    <span>Assigned to</span>
                    <select
                      aria-label={`Assign ${task.title} to a project member`}
                      value={task.assignee_id ?? ""}
                      onChange={(event) => void assignTask(task, event.target.value)}
                    >
                      <option value="">Unassigned</option>
                      {project.members.map((member) => (
                        <option key={member.id} value={member.id}>{member.username}</option>
                      ))}
                    </select>
                  </label>
                )}
              </li>
            ))}
          </ul>
        )}
        <form className="projects__inline-form" onSubmit={submitTask}>
          <label className="projects__sr" htmlFor={`task-${project.id}`}>New project task</label>
          <input
            id={`task-${project.id}`}
            value={taskDraft}
            maxLength={120}
            placeholder="Add a task"
            onChange={(event) => setTaskDraft(event.target.value)}
          />
          <button type="submit" className="projects__button" disabled={!taskDraft.trim() || addingTask}>
            {addingTask ? "Scoring…" : "Add task"}
          </button>
        </form>
      </div>
    </article>
  );
}
