export interface FileEntry { path: string; lines: number }
export type SkipReason = 'non_regular' | 'excluded' | 'too_large' | 'empty' | 'file_limit' | 'unreadable'
export interface Coverage {
  limit: number
  tree_truncated: boolean
  skipped: Partial<Record<SkipReason, { count: number; examples: string[] }>>
}
export interface Repository {
  id: string; name: string; description: string; branch: string; sha: string
  url: string | null; files: FileEntry[]; chunks: number; truncated: boolean
  coverage?: Coverage
  refresh_deferred?: boolean
  demo: boolean; generation: 'ai' | 'local'
}
export interface Source { path: string; start: number; end: number; url: string | null }
export interface Answer { answer: string; sources: Source[]; mode: string }
export interface SourceFile { path: string; text: string; url: string | null }
export interface Diagram { diagram: string; groups: Record<string, string[]>; connections: number }
export interface Pull { number: number; title: string; author: string; url: string | null }
export interface Finding {
  path: string; line: number; severity: 'high' | 'medium' | 'low'
  title: string; detail: string; fix: string; rule: string
}
export interface Review {
  title: string; changed_files: number | null; reviewed_files: number
  ai_files: number; mode: string; note: string | null; findings: Finding[]
}

const base = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

export async function request<T>(path: string, options: { post?: boolean; body?: object; signal?: AbortSignal } = {}): Promise<T> {
  const { post, body, signal } = options
  let response: Response
  try {
    response = await fetch(`${base}/api${path}`, {
      method: post ? 'POST' : 'GET', signal,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch (error) {
    if (!(error instanceof TypeError)) throw error
    throw new Error('RepoLens could not reach its API. Check that the preview or local server is running and try again.')
  }
  const value = await response.json().catch(() => null)
  if (!response.ok) {
    const message = typeof value?.detail === 'string' ? value.detail : `Request failed (HTTP ${response.status}).`
    throw new ApiError(message, response.status)
  }
  return value as T
}

export function fileQuery(path: string) {
  return `/file?${new URLSearchParams({ path })}`
}
