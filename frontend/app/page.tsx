'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/lib/auth-context'

export default function HomePage() {
  const { user, loading } = useAuth()
  const router = useRouter()

  useEffect(() => {
    if (!loading) {
      router.replace(user ? '/upload' : '/login')
    }
  }, [user, loading, router])

  return (
    <div className="full-page flex-center">
      <div className="spinner" style={{ width: 32, height: 32 }} />
    </div>
  )
}
