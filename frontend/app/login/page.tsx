'use client'

import { useState, useEffect, Suspense } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { useAuth } from '@/lib/auth-context'
import {
  IconArrowRight,
  IconBrandGoogle,
} from '@tabler/icons-react'
import styles from './login.module.css'

/* ── Logo mark matching reference SVG ───────────────────────────────────────── */
function LogoMark() {
  return (
    <div className={styles.logoMark}>
      <svg viewBox="0 0 16 16" fill="none" width={16} height={16}>
        <rect x="2" y="2" width="5" height="5" rx="1.5" fill="#1a1a2e" />
        <rect x="9" y="2" width="5" height="5" rx="1.5" fill="#1a1a2e" opacity="0.5" />
        <rect x="2" y="9" width="5" height="5" rx="1.5" fill="#1a1a2e" opacity="0.5" />
        <rect x="9" y="9" width="5" height="5" rx="1.5" fill="#1a1a2e" />
      </svg>
    </div>
  )
}

function LoginForm() {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [username, setUsername] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(false)

  const { login, register, user } = useAuth()
  const router = useRouter()
  const params = useSearchParams()

  useEffect(() => {
    if (user) router.replace('/upload')
    if (params.get('registered')) {
      setSuccess('Account created! Check your email to confirm, then sign in.')
      setMode('login')
    }
  }, [user, params, router])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      if (mode === 'login') {
        await login(email, password)
      } else {
        await register(email, password, username)
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={styles.screen}>
      {/* Subtle grid overlay */}
      <div className={styles.bgGrid} aria-hidden="true" />

      {/* Logo */}
      <div className={styles.logo}>
        <LogoMark />
        <span className={styles.logoText}>Spaceki AI</span>
      </div>

      {/* Heading */}
      <div className={styles.title}>
        {mode === 'login' ? 'Welcome back' : 'Create account'}
      </div>
      <div className={styles.sub}>
        {mode === 'login'
          ? <>Sign in to access your BOQ<br />analysis workspace</>
          : <>Register to start analysing<br />BOQ documents with AI</>
        }
      </div>

      {/* Mode toggle pills */}
      <div className={styles.modeTabs}>
        <button
          id="tab-login"
          className={`${styles.modeTab} ${mode === 'login' ? styles.modeTabActive : ''}`}
          onClick={() => { setMode('login'); setError('') }}
        >Sign in</button>
        <button
          id="tab-register"
          className={`${styles.modeTab} ${mode === 'register' ? styles.modeTabActive : ''}`}
          onClick={() => { setMode('register'); setError('') }}
        >Register</button>
      </div>

      {/* Form */}
      <form onSubmit={handleSubmit} id="auth-form">
        {mode === 'register' && (
          <div className={styles.field}>
            <label className="label" htmlFor="username">Username</label>
            <input
              id="username" className="input" type="text"
              placeholder="john_doe" value={username}
              onChange={e => setUsername(e.target.value)}
              required autoComplete="username"
            />
          </div>
        )}

        <div className={styles.field}>
          <label className="label" htmlFor="email">Work email</label>
          <input
            id="email" className="input" type="email"
            placeholder="you@spaceki.com" value={email}
            onChange={e => setEmail(e.target.value)}
            required autoComplete="email"
          />
        </div>

        <div className={styles.field}>
          <label className="label" htmlFor="password">Password</label>
          <input
            id="password" className="input" type="password"
            placeholder="••••••••" value={password}
            onChange={e => setPassword(e.target.value)}
            required minLength={8}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          />
        </div>

        {error && <p className={styles.error}>{error}</p>}
        {success && <p className={styles.successMsg}>{success}</p>}

        <button
          id="auth-submit-btn"
          type="submit"
          className={`btn btn-lime ${styles.submitBtn}`}
          disabled={loading}
          style={{ width: '100%', marginTop: 6 }}
        >
          {loading
            ? <span className="spinner" style={{ borderTopColor: '#1a1a2e' }} />
            : <IconArrowRight size={15} />
          }
          {loading ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
        </button>
      </form>

      {/* Divider */}
      <div className={styles.divider}>
        <div className={styles.dividerLine} />
        <span className={styles.dividerText}>or</span>
        <div className={styles.dividerLine} />
      </div>

      {/* Google OAuth (visual, wired to Supabase OAuth) */}
      <button className={styles.oauthBtn} type="button" id="google-oauth-btn">
        <IconBrandGoogle size={16} />
        Continue with Google
      </button>

      {/* Footer */}
      <div className={styles.footer}>
        {mode === 'login' ? (
          <>Don't have an account?{' '}
            <button className={styles.footerLink} onClick={() => { setMode('register'); setError('') }}>
              Request access
            </button>
          </>
        ) : (
          <>Already have an account?{' '}
            <button className={styles.footerLink} onClick={() => { setMode('login'); setError('') }}>
              Sign in
            </button>
          </>
        )}
      </div>
    </div>
  )
}

export default function LoginPage() {
  return (
    <Suspense fallback={
      <div style={{ minHeight: '100vh', background: '#1a1a2e', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <span className="spinner" style={{ width: 28, height: 28, borderTopColor: '#c8f135' }} />
      </div>
    }>
      <LoginForm />
    </Suspense>
  )
}
