import { getSession } from "../auth/api";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:5001";

export interface ProjectTask {
  id: string;
  title: string;
  completed: boolean;
  completed_by: string | null;
}

export interface ProjectTaskUpdate {
  task: ProjectTask;
  project_completed: boolean;
  points_awarded: number;
  project_points: number;
}

export interface ProjectMember {
  id: string;
  username: string;
}

export interface Project {
  id: string;
  title: string;
  description: string;
  owner_id: string;
  members: ProjectMember[];
  tasks: ProjectTask[];
  start_date: string;
  due_date: string;
  completed: boolean;
}

export interface NewProject {
  title: string;
  description: string;
  start_date: string;
  due_date: string;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const session = getSession();
  if (!session) throw new Error("Please sign in again to manage projects.");

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${session.token}`);
  if (options.body) headers.set("Content-Type", "application/json");

  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error ?? "Unable to complete the project request.");
  return data as T;
}

export function listProjects(): Promise<Project[]> {
  return request<Project[]>("/api/projects");
}

export function getProjectPoints(): Promise<{ project_points: number }> {
  return request<{ project_points: number }>("/api/projects/points");
}

export function createProject(project: NewProject): Promise<Project> {
  return request<Project>("/api/projects", {
    method: "POST",
    body: JSON.stringify(project),
  });
}

export function updateProject(
  id: string,
  fields: Partial<Pick<Project, "start_date" | "due_date">>,
): Promise<Project> {
  return request<Project>(`/api/projects/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(fields),
  });
}

export function addProjectMember(id: string, usernameOrEmail: string): Promise<Project> {
  return request<Project>(`/api/projects/${encodeURIComponent(id)}/members`, {
    method: "POST",
    body: JSON.stringify({ username_or_email: usernameOrEmail }),
  });
}

export function removeProjectMember(projectId: string, memberId: string): Promise<Project> {
  return request<Project>(
    `/api/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(memberId)}`,
    { method: "DELETE" },
  );
}

export function createProjectTask(projectId: string, title: string): Promise<ProjectTask> {
  return request<ProjectTask>(`/api/projects/${encodeURIComponent(projectId)}/tasks`, {
    method: "POST",
    body: JSON.stringify({ title }),
  });
}

export function updateProjectTask(
  projectId: string,
  taskId: string,
  fields: Partial<Pick<ProjectTask, "completed">> & { title?: string },
): Promise<ProjectTaskUpdate> {
  return request<ProjectTaskUpdate>(
    `/api/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(taskId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(fields),
    },
  );
}
