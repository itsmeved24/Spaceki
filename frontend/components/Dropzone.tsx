'use client'

import { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import styles from './Dropzone.module.css'

interface Props {
  onUpload: (file: File) => Promise<void>
  uploading: boolean
}

export default function Dropzone({ onUpload, uploading }: Props) {
  const [dragError, setDragError] = useState('')

  const onDrop = useCallback(async (accepted: File[], rejected: any[]) => {
    setDragError('')
    if (rejected.length > 0) {
      setDragError('Only PDF and TXT files are accepted.')
      return
    }
    if (accepted.length > 0) {
      await onUpload(accepted[0])
    }
  }, [onUpload])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'application/pdf': ['.pdf'], 'text/plain': ['.txt'] },
    maxFiles: 1,
    disabled: uploading,
  })

  return (
    <div>
      <div
        {...getRootProps()}
        id="dropzone"
        className={`${styles.zone} ${isDragActive ? styles.zoneDrag : ''} ${uploading ? styles.zoneDisabled : ''}`}
      >
        <input {...getInputProps()} id="file-input" />

        <div className={styles.icon}>
          {uploading ? (
            <div className="spinner" style={{ width: 36, height: 36 }} />
          ) : (
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
          )}
        </div>

        <div className={styles.text}>
          {uploading ? (
            <>
              <p className={styles.heading}>Processing document...</p>
              <p className={styles.sub}>Extracting text and creating embeddings</p>
            </>
          ) : isDragActive ? (
            <>
              <p className={styles.heading}>Drop it here!</p>
              <p className={styles.sub}>Release to upload your document</p>
            </>
          ) : (
            <>
              <p className={styles.heading}>Drag & drop your BOQ file here</p>
              <p className={styles.sub}>or <span className={styles.browse}>browse to upload</span></p>
              <div className={styles.acceptedTypes}>
                <span className="badge badge-accent">PDF</span>
                <span className="badge badge-accent">TXT</span>
                <span className={styles.maxSize}>Max 50MB</span>
              </div>
            </>
          )}
        </div>
      </div>

      {dragError && (
        <p className={styles.error}>{dragError}</p>
      )}
    </div>
  )
}
