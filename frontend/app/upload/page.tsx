'use client'

import { useEffect, useState, useCallback } from 'react'
import { useRouter } from 'next/navigation'
import { useDropzone } from 'react-dropzone'
import {
  IconFileUpload, IconFileTypePdf, IconTxt, IconCloudUpload,
  IconCheck, IconCpu, IconMessage2, IconTrash, IconX
} from '@tabler/icons-react'
import { documentsApi, chatApi } from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import styles from './upload.module.css'

interface Document {
  id: number
  original_name: string
  file_type: string
  file_size: number
  page_count: number
  chunk_count: number
  status: string
  created_at: string
}

function formatBytes(b: number) {
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / (1024 * 1024)).toFixed(1)} MB`
}

function timeAgo(d: string) {
  const diff = Date.now() - new Date(d).getTime()
  const m = Math.floor(diff / 60000)
  if (m < 1) return 'just now'
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h ago`
  return `${Math.floor(h / 24)}d ago`
}

/* Pipeline steps component */
function PipelineSteps({ status }: { status: string }) {
  const steps = [
    { label: 'Upload', done: true },
    { label: 'Extract text', done: status !== 'processing' || true },
    { label: 'Embedding', done: status === 'ready', active: status === 'processing' },
    { label: 'Ready', done: status === 'ready', wait: status !== 'ready' },
  ]

  return (
    <div className={styles.pipeline}>
      {steps.map((step, i) => (
        <div key={step.label} className={styles.pipelineStep}>
          <div className={`${styles.stepDot} ${step.done ? styles.stepDone : step.active ? styles.stepActive : styles.stepWait}`}>
            {step.done ? <IconCheck size={11} /> : step.active ? <IconCpu size={11} /> : i + 1}
          </div>
          {i < steps.length - 1 && (
            <div className={`${styles.pipelineLine} ${step.done ? styles.pipelineLineDone : ''}`} />
          )}
          <div className={`${styles.stepLabel} ${step.active ? styles.stepLabelActive : ''}`}>
            {step.label}
          </div>
        </div>
      ))}
    </div>
  )
}

export default function UploadPage() {
  const [documents, setDocuments] = useState<Document[]>([])
  const [uploading, setUploading] = useState(false)
  const [uploadMsg, setUploadMsg] = useState('')
  const [uploadErr, setUploadErr] = useState('')
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const { user, loading } = useAuth()
  const router = useRouter()

  useEffect(() => {
    if (!loading && !user) router.replace('/login')
  }, [user, loading, router])

  useEffect(() => {
    if (user) fetchDocs()
  }, [user])

  // Poll while processing
  useEffect(() => {
    const processing = documents.some(d => d.status === 'processing')
    if (!processing) return
    const t = setInterval(fetchDocs, 3000)
    return () => clearInterval(t)
  }, [documents])

  const fetchDocs = async () => {
    try {
      const res = await documentsApi.list()
      setDocuments(res.data)
    } catch {}
  }

  const onDrop = useCallback(async (accepted: File[]) => {
    if (!accepted.length) return
    setUploading(true)
    setUploadErr('')
    setUploadMsg('')
    try {
      await documentsApi.upload(accepted[0])
      setUploadMsg(`"${accepted[0].name}" uploaded! Embedding in progress…`)
      await fetchDocs()
    } catch (e: any) {
      setUploadErr(e?.response?.data?.detail || 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'application/pdf': ['.pdf'], 'text/plain': ['.txt'] },
    maxFiles: 1,
    disabled: uploading,
  })

  const handleDelete = async (id: number) => {
    setDeletingId(id)
    try {
      await documentsApi.delete(id)
      setDocuments(p => p.filter(d => d.id !== id))
    } finally { setDeletingId(null) }
  }

  const handleChat = async (doc: Document) => {
    const res = await chatApi.createSession(`Chat: ${doc.original_name}`, doc.id)
    router.push(`/chat?session=${res.data.id}`)
  }

  if (loading) return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#f8f7f4' }}>
      <span className="spinner" style={{ width: 24, height: 24, borderTopColor: '#1a1a2e' }} />
    </div>
  )

  const processingDoc = documents.find(d => d.status === 'processing')
  const readyDocs = documents.filter(d => d.status === 'ready')

  return (
    <div className={styles.page}>
      {/* Header */}
      <div className={styles.header}>
        <div className={styles.headerIcon}>
          <IconFileUpload size={20} color="#c8f135" />
        </div>
        <div>
          <div className={styles.headerTitle}>Upload BOQ Document</div>
          <div className={styles.headerSub}>PDF or text file · max 50 MB</div>
        </div>
      </div>

      {/* Pipeline (show when something is processing or just completed) */}
      {(processingDoc || documents.length > 0) && (
        <PipelineSteps status={processingDoc ? 'processing' : 'ready'} />
      )}

      {/* File cards */}
      {documents.map(doc => (
        <div key={doc.id} className={`${styles.fileCard} ${doc.status === 'ready' ? styles.fileCardReady : ''}`}
          id={`doc-card-${doc.id}`}>
          <div className={styles.fileIconWrap}>
            <IconFileTypePdf size={22} color="#c0392b" />
          </div>
          <div className={styles.fileInfo}>
            <div className={styles.fileName}>{doc.original_name}</div>
            <div className={styles.fileMeta}>
              {formatBytes(doc.file_size)}
              {doc.chunk_count > 0 && ` · ${doc.chunk_count.toLocaleString()} chunks`}
              {doc.page_count > 0 && ` · ${doc.page_count} pages`}
            </div>
          </div>
          <div className={styles.fileStatus}>
            {doc.status === 'ready' && <span className="chip chip-green">Ready</span>}
            {doc.status === 'processing' && (
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 5 }}>
                <span className="chip chip-orange">Embedding…</span>
                <div className={styles.progressWrap}>
                  <div className={styles.progressBar} style={{ width: '68%' }} />
                </div>
              </div>
            )}
            {doc.status === 'error' && <span className="chip chip-red">Error</span>}
          </div>
          <div className={styles.fileActions}>
            {doc.status === 'ready' && (
              <button className={`btn btn-navy ${styles.chatBtn}`}
                onClick={() => handleChat(doc)}
                id={`chat-doc-${doc.id}-btn`}>
                <IconMessage2 size={14} color="#c8f135" />
                Analyse
              </button>
            )}
            <button className={`btn btn-icon ${styles.delBtn}`}
              onClick={() => handleDelete(doc.id)}
              disabled={deletingId === doc.id}
              title="Delete"
              id={`delete-doc-${doc.id}-btn`}>
              {deletingId === doc.id
                ? <span className="spinner" style={{ width: 12, height: 12, borderTopColor: '#999' }} />
                : <IconTrash size={14} />}
            </button>
          </div>
        </div>
      ))}

      {/* Drop zone */}
      <div
        {...getRootProps()}
        id="dropzone"
        className={`${styles.dropZone} ${isDragActive ? styles.dropZoneDrag : ''} ${uploading ? styles.dropZoneDisabled : ''}`}
      >
        <input {...getInputProps()} id="file-input" />
        <div className={styles.dropIcon}>
          {uploading
            ? <span className="spinner" style={{ width: 24, height: 24, borderTopColor: '#6c63ff' }} />
            : <IconCloudUpload size={26} color="#6c63ff" />
          }
        </div>
        <div className={styles.dropTitle}>
          {uploading ? 'Processing…' : isDragActive ? 'Drop it here!' : documents.length > 0 ? 'Drop another BOQ here' : 'Drop your BOQ here'}
        </div>
        <div className={styles.dropSub}>
          {uploading ? 'Extracting text and creating embeddings' : 'or click to browse files from your computer'}
        </div>
        <div className={styles.dropTypes}>
          <span className={styles.typePdf}>PDF</span>
          <span className={styles.typeTxt}>TXT</span>
        </div>
      </div>

      {uploadMsg && <p className={styles.successMsg}>{uploadMsg}</p>}
      {uploadErr && <p className={styles.errorMsg}>{uploadErr}</p>}

      {/* CTA — start analysing the most recent ready doc */}
      {readyDocs.length > 0 && (
        <button
          className={`btn btn-navy ${styles.ctaBtn}`}
          onClick={() => handleChat(readyDocs[0])}
          id="start-analyse-btn"
        >
          <IconMessage2 size={15} color="#c8f135" />
          Start analysing {readyDocs[0].original_name.replace(/\.[^.]+$/, '')}
        </button>
      )}
    </div>
  )
}
