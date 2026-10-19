"use client"

import { signIn } from "next-auth/react"
import { motion } from "framer-motion"
import { Lock } from "lucide-react"

export default function LoginClient({ error, userId, errorDetails }: { error?: string, userId?: string, errorDetails?: string }) {
  let errorMessage: string | null = null
  if (error) {
    if (error === 'unauthorized' || error === 'no-admin-guilds') {
      errorMessage = "You don't have Permission to this Site"
    } else if (error === 'no-campaigns') {
      errorMessage = "No active campaigns found in database. Make sure the bot is configured via /setup."
    } else if (error === 'OAuthCallback') {
      errorMessage = errorDetails 
        ? `Authentication callback failed: ${errorDetails}` 
        : "Authentication callback failed. Please click below to try again."
    } else if (error === 'Configuration') {
      errorMessage = "Server configuration error. Check NEXTAUTH_SECRET and NEXTAUTH_URL in Vercel."
    } else if (error === 'AccessDenied') {
      errorMessage = "Access denied by Discord OAuth."
    } else {
      errorMessage = `Access error: ${error}${errorDetails ? ` (${errorDetails})` : ''}`
    }
  }

  const handleSignIn = () => {
    const origin = typeof window !== 'undefined' ? window.location.origin : '/'
    signIn('discord', { callbackUrl: origin })
  }

  return (
    <div className="min-h-screen bg-[#09090b] flex items-center justify-center p-4">
      <motion.div 
        initial={{ opacity: 0, y: 20 }} 
        animate={{ opacity: 1, y: 0 }} 
        className="glass-panel p-10 max-w-md w-full text-center"
      >
        <div className="w-16 h-16 rounded-2xl bg-[#27272a] border border-[#3f3f46] flex items-center justify-center mx-auto mb-6">
          <Lock size={28} className="text-[#a1a1aa]" />
        </div>
        
        <h1 className="text-2xl font-semibold text-[#fafafa] tracking-tight mb-2">Admin Access Required</h1>
        <p className="text-[#a1a1aa] text-sm mb-8">
          Please sign in with Discord to verify your administrator privileges.
        </p>

        {errorMessage && (
          <div className="mb-6 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-center">
            <p className="text-red-400 text-sm font-medium">{errorMessage}</p>
            {userId && <p className="text-xs text-[#71717a] mt-1 font-mono">User ID / Ref: {userId}</p>}
          </div>
        )}

        <button 
          onClick={handleSignIn}
          className="w-full py-3.5 px-4 bg-[#fafafa] hover:bg-white text-[#09090b] font-medium rounded-xl transition-all duration-300 flex items-center justify-center space-x-2 cursor-pointer shadow-lg hover:shadow-xl active:scale-[0.98]"
        >
          <svg width="20" height="20" viewBox="0 0 127.14 96.36" fill="currentColor">
            <path d="M107.7,8.07A105.15,105.15,0,0,0,81.47,0a72.06,72.06,0,0,0-3.36,6.83A97.68,97.68,0,0,0,49,6.83,72.37,72.37,0,0,0,45.64,0,105.89,105.89,0,0,0,19.39,8.09C2.79,32.65-1.71,56.6.54,80.21h0A105.73,105.73,0,0,0,32.71,96.36,77.7,77.7,0,0,0,39.6,85.25a68.42,68.42,0,0,1-10.85-5.18c.91-.66,1.8-1.34,2.66-2a75.57,75.57,0,0,0,64.32,0c.87.71,1.76,1.39,2.66,2a68.68,68.68,0,0,1-10.87,5.19,77,77,0,0,0,6.89,11.1,105.25,105.25,0,0,0,32.19-16.14c2.64-27.38-4.51-51.11-19.32-72.15ZM42.68,65.36c-5.36,0-9.81-4.9-9.81-10.93s4.35-10.95,9.81-10.95,9.91,4.9,9.81,10.95c0,6.03-4.45,10.93-9.81,10.93Zm41.73,0c-5.36,0-9.81-4.9-9.81-10.93s4.35-10.95,9.81-10.95,9.91,4.9,9.81,10.95c0,6.03-4.45,10.93-9.81,10.93Z"/>
          </svg>
          <span>Sign In with Discord</span>
        </button>
      </motion.div>
    </div>
  )
}
