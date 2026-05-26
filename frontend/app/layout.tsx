import type { Metadata } from 'next'
import './globals.css'
import { AuthProvider } from '@/lib/auth-context'

export const metadata: Metadata = {
  title: 'Spaceki AI — BOQ Intelligence',
  description: 'AI-powered Bill of Quantities analysis for Spaceki. Upload BOQ PDFs and get instant insights on aluminium, glass, costs, and risks.',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>
          {children}
        </AuthProvider>
      </body>
    </html>
  )
}
