import {useEffect, useState} from "react";

export interface Snapshot {
  id: number;
  repository_id: number;
  path: string;
  git_commit: string;
  index_version: string;
  created_at?: string;
  files?: number;
  components?: number;
  archived?: boolean;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (HTTP ${response.status}).`);
  }
  return response.json() as Promise<T>;
}

export function useRecord<T>(path: string | null) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{path:string; attempt:number; data:T|null; error:string} | null>(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, {signal: controller.signal}).then(data => {
      if (!controller.signal.aborted) setResult({path, attempt, data, error:""});
    }).catch(error => {
      if (!controller.signal.aborted) setResult({path, attempt, data:null, error:String(error.message || error)});
    });
    return () => controller.abort();
  }, [path, attempt]);
  const current = result?.path === path && result?.attempt === attempt ? result : null;
  return { data:current?.data ?? null, error:current?.error ?? "", loading:!!path && !current,
    retry:() => setAttempt(value => value + 1) };
}
