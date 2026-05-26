'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useAuth } from '@/lib/auth-context'
import styles from './Navbar.module.css'

export default function Navbar() {
  const { user, logout } = useAuth()
  const pathname = usePathname()

  const links = [
    { href: '/upload', label: 'Documents', icon: '📂' },
    { href: '/chat', label: 'Chat', icon: '💬' },
  ]

  return (
    <nav className={styles.nav} role="navigation" aria-label="Main navigation">
      <div className={styles.inner}>
        {/* Logo */}
        <Link href="/upload" className={styles.logo}>
          <div className={styles.logoIcon}>
            <svg width="22" height="22" viewBox="0 0 32 32" fill="none">
              <rect width="32" height="32" rx="10" fill="url(#navGrad)" />
              <path d="M8 22 L16 10 L24 22" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />
              <path d="M11 18 L21 18" stroke="white" strokeWidth="2" strokeLinecap="round" />
              <defs>
                <linearGradient id="navGrad" x1="0" y1="0" x2="32" y2="32">
                  <stop offset="0%" stopColor="#7c6fff" />
                  <stop offset="100%" stopColor="#00d4aa" />
                </linearGradient>
              </defs>
            </svg>
          </div>
          <span className={styles.logoText}>Spaceki <span className={styles.logoAi}>AI</span></span>
        </Link>

        {/* Nav links */}
        <div className={styles.links}>
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={`${styles.link} ${pathname === link.href ? styles.linkActive : ''}`}
              id={`nav-${link.label.toLowerCase()}`}
            >
              <span>{link.icon}</span>
              {link.label}
            </Link>
          ))}
        </div>

        {/* User info + logout */}
        <div className={styles.userSection}>
          {user && (
            <span className={styles.userEmail} title={user.email}>
              {user.email.split('@')[0]}
            </span>
          )}
          <button
            id="nav-logout-btn"
            onClick={logout}
            className="btn btn-ghost btn-sm"
          >
            Sign out
          </button>
        </div>
      </div>
    </nav>
  )
}
