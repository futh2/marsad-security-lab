export type Risk = 'passive' | 'active' | 'restricted'

export interface Tool {
  id: string
  name: string
  binary: string
  description: string
  risk: Risk
  install_command: string
  executable: boolean
  installed: boolean
}

export interface ScanProfile {
  id: string
  name: string
  description: string
  risk: Risk
  requires_confirmation: boolean
  tools: Tool[]
}

export interface Job {
  id: string
  tool_id: string
  tool_name: string
  target: string
  distro: string
  risk: Risk
  status: 'queued' | 'running' | 'completed' | 'failed' | 'stopped'
  output: string
  return_code: number | null
  created_at: string
  finished_at: string | null
}

export interface Discovery {
  url: string
  status_code: number
  title: string
  headers: Record<string, string>
  security_headers: Record<string, string | null>
  links: string[]
  forms: Array<{ action: string; method: string; inputs: Array<{ name: string; type: string }> }>
  technologies: string[]
  blocked: boolean
  redirect: string | null
}

export interface Project {
  id: string
  name: string
  base_url: string
  created_at: string
  updated_at: string
  last_crawl_id?: string | null
  last_crawl_status?: Crawl['status'] | null
  pages_count?: number | null
  requests_count?: number | null
  last_crawl_at?: string | null
}

export interface CrawlConfig {
  max_pages: number
  max_depth: number
  max_requests: number
  timeout_seconds: number
  stop_on_block: boolean
  auth_session_id: string | null
}

export interface AuthSession {
  id: string
  project_id: string
  name: string
  login_url: string
  status: 'opening' | 'recording' | 'ready' | 'failed' | 'cancelled'
  cookies_count: number
  origins_count: number
  created_at: string
  updated_at: string
  last_used_at: string | null
  error: string | null
}

export interface Crawl {
  id: string
  project_id: string
  status: 'queued' | 'running' | 'completed' | 'failed' | 'stopped'
  config: CrawlConfig
  pages_count: number
  requests_count: number
  blocked: boolean
  started_at: string
  finished_at: string | null
  error: string | null
  identity_label?: string
}

export interface CrawlPage {
  id: string
  crawl_id: string
  url: string
  title: string
  status_code: number | null
  depth: number
  links: string[]
  forms: Array<{ action: string; method: string; inputs: Array<{ name: string; type: string }> }>
  error: string | null
  discovered_at: string
}

export interface CrawlRequest {
  id: string
  crawl_id: string
  page_url: string
  method: string
  url: string
  resource_type: string
  status_code: number | null
  mime_type: string | null
  error: string | null
  started_at: string
  finished_at: string | null
}

export interface ProjectMap {
  crawl: Crawl | null
  pages: CrawlPage[]
  requests: CrawlRequest[]
}

export interface CrawlComparison {
  baseline: Pick<Crawl, 'id' | 'status' | 'config' | 'pages_count' | 'requests_count' | 'started_at' | 'finished_at'>
  candidate: Pick<Crawl, 'id' | 'status' | 'config' | 'pages_count' | 'requests_count' | 'started_at' | 'finished_at'>
  summary: {
    shared_pages: number
    baseline_only_pages: number
    candidate_only_pages: number
    shared_requests: number
    candidate_only_requests: number
    candidate_only_forms: number
  }
  pages: {
    shared: CrawlPage[]
    baseline_only: CrawlPage[]
    candidate_only: CrawlPage[]
  }
  requests: {
    candidate_only: CrawlRequest[]
  }
  forms: {
    candidate_only: Array<{ page_url: string; action: string; method: string; inputs: Array<{ name: string; type: string }> }>
  }
  findings: Array<{ severity: 'info' | 'warning'; title: string; detail: string }>
}
