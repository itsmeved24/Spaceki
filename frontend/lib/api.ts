import axios from 'axios'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

const api = axios.create({
  baseURL: API_URL,
  headers: { 'Content-Type': 'application/json' },
})

// Attach bearer token from localStorage
api.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('access_token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
  }
  return config
})

// Auto-logout on 401
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401 && typeof window !== 'undefined') {
      localStorage.removeItem('access_token')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

export default api

// ── Auth ──────────────────────────────────────────────────────────────────────

export const authApi = {
  register: (email: string, password: string, username: string) =>
    api.post('/auth/register', { email, password, username }),

  login: (email: string, password: string) =>
    api.post('/auth/login', { email, password }),

  me: () => api.get('/auth/me'),

  logout: () => api.post('/auth/logout'),
}

// ── Documents ─────────────────────────────────────────────────────────────────

export const documentsApi = {
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return api.post('/documents/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  list: () => api.get('/documents/'),

  get: (id: number) => api.get(`/documents/${id}`),

  delete: (id: number) => api.delete(`/documents/${id}`),
}

// ── Chat ──────────────────────────────────────────────────────────────────────

export const chatApi = {
  createSession: (title?: string, documentId?: number) =>
    api.post('/chat/sessions', { title, document_id: documentId }),

  listSessions: () => api.get('/chat/sessions'),

  deleteSession: (id: number) => api.delete(`/chat/sessions/${id}`),

  getMessages: (sessionId: number) =>
    api.get(`/chat/sessions/${sessionId}/messages`),

  ask: (sessionId: number, question: string, promptVersion?: string) =>
    api.post(`/chat/sessions/${sessionId}/ask`, {
      question,
      prompt_version: promptVersion,
    }),

  spacekiAnalyze: (question: string) =>
    api.post('/chat/spaceki-analyze', { question }),
}
