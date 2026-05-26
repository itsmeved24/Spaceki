'use client'

import { useEffect, useRef, useState, Suspense } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import ReactMarkdown from 'react-markdown'
import {
  IconPlus, IconUpload, IconSettings, IconFileTypePdf,
  IconDownload, IconShare, IconChevronDown, IconPaperclip,
  IconArrowUp, IconX, IconAlertTriangle, IconCube,
  IconFileText, IconCheck, IconCpu
} from '@tabler/icons-react'
import { chatApi, documentsApi } from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import styles from './chat.module.css'

interface Session {
  id: number
  title: string
  document_id: number | null
  created_at: string
  updated_at: string
}

interface Source {
  document_name: string
  chunk_index: number
  score: number
  preview: string
}

interface ReasoningStep {
  step: string
  decision?: string
  latency_ms?: number
  input?: string
  output?: string
}

interface Message {
  id: number
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
  reasoning_log?: ReasoningStep[]
  routing_decision?: string
  created_at: string
}

interface Document {
  id: number
  original_name: string
  file_size: number
  chunk_count: number
  status: string
}

function timeAgo(d: string) {
  const diff = Date.now() - new Date(d).getTime()
  const m = Math.floor(diff / 60000)
  if (m < 1) return 'just now'
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h ago`
  if (h < 48) return 'Yesterday'
  return `${Math.floor(h / 24)} days ago`
}

function formatBytes(b: number) {
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / (1024 * 1024)).toFixed(1)} MB`
}

/* ── Sidebar Logo ─────────────────────────────────────────────────────────── */
function LogoMark() {
  return (
    <div className={styles.logoMark}>
      <svg viewBox="0 0 15 15" fill="none" width={15} height={15}>
        <rect x="2" y="2" width="5" height="5" rx="1.5" fill="#1a1a2e" />
        <rect x="8" y="2" width="5" height="5" rx="1.5" fill="#1a1a2e" opacity="0.5" />
        <rect x="2" y="8" width="5" height="5" rx="1.5" fill="#1a1a2e" opacity="0.5" />
        <rect x="8" y="8" width="5" height="5" rx="1.5" fill="#1a1a2e" />
      </svg>
    </div>
  )
}

/* ── Reasoning Trace ─────────────────────────────────────────────────────── */
function ReasoningTrace({ steps }: { steps: ReasoningStep[] }) {
  return (
    <div className={styles.reasoningTrace}>
      {steps.map((step, i) => (
        <div key={i} className={styles.traceNode}>
          <div className={`${styles.traceDot} ${styles.dotDone}`} />
          <span className={styles.traceLabel}>{step.step}</span>
          {step.decision && (
            <span className={styles.traceMs}>→ {step.decision} · {step.latency_ms || 0}ms</span>
          )}
        </div>
      ))}
    </div>
  )
}

/* ── BOQ Answer Card ─────────────────────────────────────────────────────── */
function BOQCard({ content, sources }: { content: string; sources?: Source[] }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxWidth: '80%' }}>
      <div className={styles.boqCard}>
        <div className={styles.boqCardHeader}>
          <IconCube size={14} color="#c8f135" />
          <span className={styles.boqCardTitle}>AI Analysis</span>
          <span className={styles.boqBadge}>SPACEKI AI</span>
        </div>
        <div className={styles.boqCardBody}>
          <ReactMarkdown
            components={{
              p: ({ children }) => <p className={styles.mdPara}>{children}</p>,
              ul: ({ children }) => <ul className={styles.mdUl}>{children}</ul>,
              li: ({ children }) => <li className={styles.mdLi}>{children}</li>,
              strong: ({ children }) => <strong style={{ color: '#1a1a1a', fontWeight: 600 }}>{children}</strong>,
            }}
          >{content}</ReactMarkdown>
        </div>
      </div>

      {/* Source chips */}
      {sources && sources.length > 0 && (
        <div className={styles.sources}>
          <span className={styles.sourcesLabel}>Sources:</span>
          {sources.slice(0, 4).map((s, i) => (
            <span key={i} className={styles.sourceChip} title={s.preview}>
              <IconFileText size={11} />
              {s.document_name.replace(/\.[^.]+$/, '')} · chunk {s.chunk_index}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

/* ── Typing indicator ────────────────────────────────────────────────────── */
function TypingIndicator() {
  return (
    <div className={styles.typingRow} id="typing-indicator">
      <div className={`${styles.msgAvatar} ${styles.avatarAi}`}>S</div>
      <div className={styles.typingDots}>
        <div className={styles.dot} />
        <div className={styles.dot} />
        <div className={styles.dot} />
      </div>
      <span className={styles.typingLabel}>Analysing document…</span>
    </div>
  )
}

function ChatPageInner() {
  const [sessions, setSessions] = useState<Session[]>([])
  const [activeSession, setActiveSession] = useState<Session | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [documents, setDocuments] = useState<Document[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [newSessionLoading, setNewSessionLoading] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [promptVersion, setPromptVersion] = useState('v2')

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const { user, loading, logout } = useAuth()
  const router = useRouter()
  const searchParams = useSearchParams()

  useEffect(() => {
    if (!loading && !user) router.replace('/login')
  }, [user, loading, router])

  useEffect(() => {
    if (user) {
      fetchSessions()
      fetchDocuments()
    }
  }, [user])

  useEffect(() => {
    const sid = searchParams.get('session')
    if (sid && sessions.length > 0) {
      const found = sessions.find(s => s.id === parseInt(sid))
      if (found) selectSession(found)
    } else if (sessions.length > 0 && !activeSession) {
      selectSession(sessions[0])
    }
  }, [sessions, searchParams])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const fetchSessions = async () => {
    try { const r = await chatApi.listSessions(); setSessions(r.data) } catch {}
  }

  const fetchDocuments = async () => {
    try { const r = await documentsApi.list(); setDocuments(r.data.filter((d: Document) => d.status === 'ready')) } catch {}
  }

  const selectSession = async (s: Session) => {
    setActiveSession(s)
    try { const r = await chatApi.getMessages(s.id); setMessages(r.data) } catch {}
  }

  const createNewSession = async () => {
    setNewSessionLoading(true)
    try {
      const r = await chatApi.createSession('New analysis')
      setSessions(p => [r.data, ...p])
      setActiveSession(r.data)
      setMessages([])
    } finally { setNewSessionLoading(false) }
  }

  const deleteSession = async (id: number, e: React.MouseEvent) => {
    e.stopPropagation()
    setDeletingId(id)
    try {
      await chatApi.deleteSession(id)
      setSessions(p => p.filter(s => s.id !== id))
      if (activeSession?.id === id) { setActiveSession(null); setMessages([]) }
    } finally { setDeletingId(null) }
  }

  const sendMessage = async () => {
    if (!input.trim() || !activeSession || sending) return
    const question = input.trim()
    setInput('')
    setSending(true)

    const tempMsg: Message = { id: Date.now(), role: 'user', content: question, created_at: new Date().toISOString() }
    setMessages(p => [...p, tempMsg])

    try {
      const r = await chatApi.ask(activeSession.id, question, promptVersion)
      const assistantMsg: Message = {
        id: r.data.message_id,
        role: 'assistant',
        content: r.data.answer,
        sources: r.data.sources,
        reasoning_log: r.data.reasoning_steps,
        routing_decision: r.data.routing_decision,
        created_at: new Date().toISOString(),
      }
      setMessages(p => [...p, assistantMsg])
      setSessions(p => p.map(s =>
        s.id === activeSession.id
          ? { ...s, title: question.slice(0, 45) + (question.length > 45 ? '…' : '') }
          : s
      ))
    } catch (err: any) {
      const errMsg: Message = {
        id: Date.now() + 1, role: 'assistant',
        content: `Sorry, something went wrong: ${err?.response?.data?.detail || 'Please try again.'}`,
        created_at: new Date().toISOString(),
      }
      setMessages(p => [...p, errMsg])
    } finally {
      setSending(false)
      inputRef.current?.focus()
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() }
  }

  const userInitials = user?.email?.slice(0, 2).toUpperCase() || 'U'
  const activeDoc = documents.find(d => d.id === activeSession?.document_id)

  const BOQ_SUGGESTIONS = [
    { icon: IconCube, text: 'What is the total aluminium quantity?' },
    { icon: IconAlertTriangle, text: 'Flag any risks in this BOQ' },
    { icon: IconFileText, text: 'What glass types are specified?' },
    { icon: IconCheck, text: 'Estimate the project value' },
  ]

  if (loading) return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#f8f7f4' }}>
      <span className="spinner" style={{ width: 24, height: 24, borderTopColor: '#1a1a2e' }} />
    </div>
  )

  return (
    <div className={styles.shell}>

      {/* ── SIDEBAR ─────────────────────────────────────────────── */}
      <aside className={styles.sidebar}>
        {/* Logo */}
        <div className={styles.sidebarLogo}>
          <LogoMark />
          <span className={styles.logoText}>Spaceki AI</span>
          <span className={styles.logoBadge}>BETA</span>
        </div>

        {/* New chat */}
        <button className={styles.newChatBtn} onClick={createNewSession}
          disabled={newSessionLoading} id="new-chat-btn">
          {newSessionLoading
            ? <span className="spinner" style={{ width: 13, height: 13, borderTopColor: '#c8f135' }} />
            : <IconPlus size={14} />}
          New analysis
        </button>

        {/* Recent sessions */}
        {sessions.length > 0 && (
          <>
            <div className={styles.sidebarSection}>Recent</div>
            {sessions.map(s => (
              <div
                key={s.id}
                className={`${styles.sessionItem} ${activeSession?.id === s.id ? styles.sessionActive : ''}`}
                onClick={() => selectSession(s)}
                id={`session-${s.id}`}
                role="button" tabIndex={0}
              >
                <div className={styles.sessionTitle}>{s.title}</div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 2 }}>
                  <div className={styles.sessionMeta}>{timeAgo(s.updated_at)}</div>
                  <button
                    className={styles.sessionDel}
                    onClick={e => deleteSession(s.id, e)}
                    disabled={deletingId === s.id}
                    id={`del-session-${s.id}-btn`}
                  >
                    {deletingId === s.id
                      ? <span className="spinner" style={{ width: 9, height: 9 }} />
                      : <IconX size={10} />}
                  </button>
                </div>
              </div>
            ))}
          </>
        )}

        {/* Documents */}
        {documents.length > 0 && (
          <>
            <div className={styles.sidebarSection} style={{ marginTop: 10 }}>Documents</div>
            {documents.map(doc => (
              <div key={doc.id} className={styles.sessionItem}>
                <div className={styles.sessionTitle} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <IconFileTypePdf size={12} color="rgba(255,255,255,0.35)" />
                  {doc.original_name}
                </div>
                <div className={styles.sessionMeta}>
                  {formatBytes(doc.file_size)} · {doc.chunk_count.toLocaleString()} chunks
                </div>
              </div>
            ))}
          </>
        )}

        {/* Bottom nav */}
        <div className={styles.sidebarNav}>
          <div className={styles.navItem} onClick={() => router.push('/upload')} role="button">
            <IconUpload size={15} />
            Upload document
          </div>
          <div className={styles.navItem} role="button">
            <IconSettings size={15} />
            Settings
          </div>
        </div>

        {/* User row */}
        <div className={styles.userRow}>
          <div className={styles.userAvatar}>{userInitials}</div>
          <div>
            <div className={styles.userName}>{user?.email?.split('@')[0]}</div>
            <div className={styles.userEmail}>{user?.email}</div>
          </div>
        </div>
      </aside>

      {/* ── MAIN ────────────────────────────────────────────────── */}
      <div className={styles.main}>

        {/* Topbar */}
        <div className={styles.topbar}>
          <div className={styles.topbarTitle}>
            {activeSession ? activeSession.title : 'Spaceki AI'}
            {activeSession && <span> · active session</span>}
          </div>
          {activeDoc && (
            <div className={styles.docPill}>
              <IconFileTypePdf size={13} color="#6c63ff" />
              {activeDoc.original_name}
              <IconChevronDown size={11} style={{ marginLeft: 2 }} />
            </div>
          )}
          <div className={styles.topbarActions}>
            <button className={`btn btn-icon ${styles.iconBtn}`} title="Export" id="export-btn">
              <IconDownload size={15} />
            </button>
            <button className={`btn btn-icon ${styles.iconBtn}`} title="Share" id="share-btn">
              <IconShare size={15} />
            </button>
            <button className={`btn btn-ghost ${styles.logoutBtn}`} onClick={logout} id="logout-btn">
              Sign out
            </button>
          </div>
        </div>

        {/* Prompt mode selector (compact) */}
        <div className={styles.modeBar}>
          <label style={{ fontSize: 10, color: '#999', marginRight: 8, fontWeight: 600, letterSpacing: '0.05em', textTransform: 'uppercase' }}>
            Mode
          </label>
          <div className={styles.modeTabs}>
            <button
              className={`${styles.modeTab} ${promptVersion === 'v2' ? styles.modeTabActive : ''}`}
              onClick={() => setPromptVersion('v2')} id="mode-boq-btn">
              BOQ Specialist
            </button>
            <button
              className={`${styles.modeTab} ${promptVersion === 'v1' ? styles.modeTabActive : ''}`}
              onClick={() => setPromptVersion('v1')} id="mode-general-btn">
              General QA
            </button>
          </div>
        </div>

        {/* Chat area */}
        <div className={styles.chatArea} id="messages-container">

          {/* Welcome state */}
          {!activeSession || messages.length === 0 ? (
            <div className={styles.welcomeArea}>
              <div className={styles.welcomeIcon}>
                <svg viewBox="0 0 15 15" fill="none" width={28} height={28}>
                  <rect x="2" y="2" width="5" height="5" rx="1.5" fill="#c8f135" />
                  <rect x="8" y="2" width="5" height="5" rx="1.5" fill="#c8f135" opacity="0.5" />
                  <rect x="2" y="8" width="5" height="5" rx="1.5" fill="#c8f135" opacity="0.5" />
                  <rect x="8" y="8" width="5" height="5" rx="1.5" fill="#c8f135" />
                </svg>
              </div>
              <div className={styles.welcomeTitle}>Spaceki BOQ Assistant</div>
              <div className={styles.welcomeSub}>
                {documents.length > 0
                  ? 'Ask anything about your uploaded BOQ documents'
                  : 'Upload a BOQ document to get started'}
              </div>
              {documents.length > 0 && (
                <div className={styles.boqQuestions}>
                  {BOQ_SUGGESTIONS.map(({ icon: Icon, text }) => (
                    <button
                      key={text}
                      className={styles.boqQ}
                      onClick={() => { setInput(text); inputRef.current?.focus() }}
                    >
                      <Icon size={14} color="#6c63ff" style={{ display: 'block', marginBottom: 5 }} />
                      {text}
                    </button>
                  ))}
                </div>
              )}
              {documents.length === 0 && (
                <button className="btn btn-navy" onClick={() => router.push('/upload')} id="go-upload-btn"
                  style={{ fontSize: 13, padding: '10px 18px', borderRadius: 9, marginTop: 8 }}>
                  <IconUpload size={14} color="#c8f135" />
                  Upload a BOQ
                </button>
              )}
            </div>
          ) : (
            <>
              {messages.map((msg, i) => (
                <div key={msg.id} id={`msg-${msg.id}`}>
                  {/* Reasoning trace above AI responses */}
                  {msg.role === 'assistant' && msg.reasoning_log && msg.reasoning_log.length > 0 && (
                    <div style={{ padding: '0 36px', marginBottom: 4 }}>
                      <ReasoningTrace steps={msg.reasoning_log} />
                    </div>
                  )}

                  {/* Bubble label */}
                  <div className={`${styles.bubbleLabel} ${msg.role === 'user' ? styles.bubbleLabelUser : ''}`}>
                    {msg.role === 'user' ? 'You' : 'Spaceki AI'}
                  </div>

                  <div className={`${styles.msgRow} ${msg.role === 'user' ? styles.msgRowUser : ''}`}>
                    <div className={`${styles.msgAvatar} ${msg.role === 'user' ? styles.avatarUser : styles.avatarAi}`}>
                      {msg.role === 'user' ? userInitials : 'S'}
                    </div>

                    {msg.role === 'user' ? (
                      <div className={`${styles.bubble} ${styles.bubbleUser}`}>
                        {msg.content}
                      </div>
                    ) : (
                      <BOQCard content={msg.content} sources={msg.sources} />
                    )}
                  </div>
                </div>
              ))}

              {sending && <TypingIndicator />}
            </>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input area */}
        <div className={styles.inputArea}>
          <div className={styles.inputWrapper}>
            <textarea
              ref={inputRef}
              id="chat-input"
              className={styles.chatTextarea}
              placeholder="Ask anything about this BOQ…"
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              rows={1}
              onInput={e => {
                const t = e.target as HTMLTextAreaElement
                t.style.height = 'auto'
                t.style.height = Math.min(t.scrollHeight, 100) + 'px'
              }}
              disabled={sending}
            />
            <div className={styles.inputActions}>
              <button className={styles.attachBtn} title="Attach" id="attach-btn" type="button"
                onClick={() => router.push('/upload')}>
                <IconPaperclip size={15} />
              </button>
              <button
                id="send-btn"
                className={styles.sendBtn}
                onClick={sendMessage}
                disabled={!input.trim() || sending}
                title="Send"
              >
                {sending
                  ? <span className="spinner" style={{ width: 14, height: 14, borderTopColor: '#c8f135' }} />
                  : <IconArrowUp size={15} color="#c8f135" />}
              </button>
            </div>
          </div>
          <div className={styles.inputHint}>
            Ask about <span>aluminium qty</span> · <span>glass types</span> · <span>project value</span> · <span>risks</span> · <span>missing items</span>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function ChatPage() {
  return (
    <Suspense fallback={
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#f8f7f4' }}>
        <span className="spinner" style={{ width: 24, height: 24, borderTopColor: '#1a1a2e' }} />
      </div>
    }>
      <ChatPageInner />
    </Suspense>
  )
}
