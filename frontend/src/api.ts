import type { AuthSession, Crawl, CrawlComparison, CrawlConfig, Discovery, Job, Project, ProjectMap, ScanProfile, Tool } from './types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({ detail: 'تعذر تنفيذ الطلب' }))
    throw new Error(payload.detail || 'تعذر تنفيذ الطلب')
  }
  return response.json() as Promise<T>
}

export const api = {
  wsl: () => request<{ available: boolean; distros: string[] }>('/api/wsl'),
  tools: (distro: string) => request<{ distro: string; items: Tool[] }>(`/api/tools?distro=${encodeURIComponent(distro)}`),
  scanProfiles: (distro: string) => request<{ distro: string; items: ScanProfile[] }>(`/api/scan-profiles?distro=${encodeURIComponent(distro)}`),
  discover: (url: string, proxyUrl: string) => request<Discovery>('/api/discover', {
    method: 'POST', body: JSON.stringify({ url, proxy_url: proxyUrl || null }),
  }),
  jobs: () => request<{ items: Job[] }>('/api/jobs'),
  startJob: (toolId: string, target: string, distro: string, confirmed: boolean) => request<Job>('/api/jobs', {
    method: 'POST', body: JSON.stringify({ tool_id: toolId, target, distro, confirm_authorized: confirmed }),
  }),
  runScanProfile: (profileId: string, target: string, distro: string, confirmed: boolean) => request<Job>(`/api/scan-profiles/${profileId}/run`, {
    method: 'POST', body: JSON.stringify({ target, distro, confirm_authorized: confirmed }),
  }),
  stopJob: (jobId: string) => request<Job>(`/api/jobs/${jobId}/stop`, { method: 'POST' }),
  projects: () => request<{ items: Project[] }>('/api/projects'),
  createProject: (name: string, baseUrl: string) => request<Project>('/api/projects', {
    method: 'POST', body: JSON.stringify({ name, base_url: baseUrl }),
  }),
  projectMap: (projectId: string) => request<ProjectMap>(`/api/projects/${projectId}/map`),
  startCrawl: (projectId: string, config: CrawlConfig) => request<Crawl>(`/api/projects/${projectId}/crawls`, {
    method: 'POST', body: JSON.stringify(config),
  }),
  projectCrawls: (projectId: string, completedOnly = false) => request<{ items: Crawl[] }>(`/api/projects/${projectId}/crawls?completed_only=${completedOnly ? 'true' : 'false'}`),
  compareCrawls: (projectId: string, baselineCrawlId: string, candidateCrawlId: string) => request<CrawlComparison>(`/api/projects/${projectId}/crawl-comparison`, {
    method: 'POST', body: JSON.stringify({ baseline_crawl_id: baselineCrawlId, candidate_crawl_id: candidateCrawlId }),
  }),
  stopCrawl: (crawlId: string) => request<Crawl>(`/api/crawls/${crawlId}/stop`, { method: 'POST' }),
  authSessions: (projectId: string) => request<{ items: AuthSession[] }>(`/api/projects/${projectId}/auth-sessions`),
  startAuthSession: (projectId: string, name: string, loginUrl: string) => request<AuthSession>(`/api/projects/${projectId}/auth-sessions/start`, {
    method: 'POST', body: JSON.stringify({ name, login_url: loginUrl }),
  }),
  captureAuthSession: (sessionId: string) => request<AuthSession>(`/api/auth-sessions/${sessionId}/capture`, { method: 'POST' }),
  cancelAuthSession: (sessionId: string) => request<AuthSession>(`/api/auth-sessions/${sessionId}/cancel`, { method: 'POST' }),
  deleteAuthSession: (sessionId: string) => request<{ deleted: boolean }>(`/api/auth-sessions/${sessionId}/delete`, { method: 'POST' }),
}
