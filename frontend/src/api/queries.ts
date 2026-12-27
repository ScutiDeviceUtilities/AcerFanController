import type { Api } from './api'

export const QUERIES = {
  state: (api: Api) => api.getState(),
  report: (api: Api) => api.getReport(),
  settings: (api: Api) => api.getSettings(),
  mcp: (api: Api) => api.getMcp(),
}
