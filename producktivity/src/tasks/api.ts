import { getSession } from "../auth/api";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:5001";

export interface Task {
  id: string;
  title: string;
  completed: boolean;
  is_project_task?: boolean;
  project_id?: string;
  project_task_id?: string;
  project_title?: string;
  /** Set by the AI when the task is created (5-50) */
  points: number;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const session = getSession();
  if (!session) throw new Error("Please sign in again to manage your tasks.");

  const headers = new Headers(options?.headers);
  headers.set("Authorization", `Bearer ${session.token}`);
  if (options?.body) headers.set("Content-Type", "application/json");

  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error ?? "Something went wrong.");
  }
  return data as T;
}

export function listTasks(): Promise<Task[]> {
  return request<Task[]>("/tasks");
}

export function createTask(title: string, completed = false): Promise<Task> {
  return request<Task>("/tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, completed }),
  });
}

export function updateTask(id: string, fields: Partial<Pick<Task, "title" | "completed">>): Promise<Task> {
  return request<Task>(`/tasks/${encodeURIComponent(id)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(fields),
  });
}

export function deleteTask(id: string): Promise<void> {
  return request<void>(`/tasks/${encodeURIComponent(id)}`, { method: "DELETE" });
}
