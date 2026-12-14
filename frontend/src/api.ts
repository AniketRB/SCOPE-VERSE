export class ApiError extends Error {
  code?: string
  constructor(message: string, code?: string) { super(message); this.code = code }
}
let csrf = ''
export function setCsrf(value:string){csrf=value}
export async function api<T>(path:string, options:RequestInit = {}):Promise<T> {
  const response = await fetch(path, {credentials:'same-origin', ...options, headers:{'Content-Type':'application/json', 'X-CSRFToken':csrf, ...options.headers}})
  const contentType = response.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) {
    if (!response.ok) throw new Error(`SCOPE could not process this request (HTTP ${response.status}). Refresh the page and try again; if it continues, the backend or API route needs attention.`)
    throw new Error('SCOPE received a web page instead of API data. Check that the Django backend and Vite API proxy are running.')
  }
  const data = await response.json()
  if (!response.ok) throw new ApiError(data.error || 'Something went wrong. Please try again.', data.code)
  return data as T
}
export const post = <T,>(path:string, body:unknown) => api<T>(path,{method:'POST',body:JSON.stringify(body)})
