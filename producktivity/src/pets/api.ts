import { getSession } from "../auth/api";
import type { DuckColor } from "./colors";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:5001";

export type DuckMood = "happy" | "content" | "sleepy" | "sad";

export interface MyPet {
  id: string;
  type: string;
  name: string;
  color: DuckColor;
  points: number;
  level: number;
  mood: DuckMood;
  /** Points where the current level starts and where the next one begins. */
  level_start: number;
  next_level_at: number;
}

export interface PetFields {
  name: string;
  color: DuckColor;
  points: number;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const session = getSession();
  if (!session) throw new Error("Please sign in again.");

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${session.token}`);
  if (options.body) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new Error("Can't reach the server. Make sure the backend is running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error ?? "Something went wrong. Try again.");
  return data as T;
}

/** The signed-in user's duck, or null if they haven't adopted one yet. */
export async function getMyPet(): Promise<MyPet | null> {
  const { pet } = await request<{ pet: MyPet | null }>("/api/pets/me");
  return pet;
}

export function createPet(fields: Pick<PetFields, "name" | "color"> & Partial<Pick<PetFields, "points">>): Promise<MyPet> {
  return request<MyPet>("/api/pets", { method: "POST", body: JSON.stringify(fields) });
}

export function updatePet(fields: Partial<PetFields>): Promise<MyPet> {
  return request<MyPet>("/api/pets/me", { method: "PATCH", body: JSON.stringify(fields) });
}
