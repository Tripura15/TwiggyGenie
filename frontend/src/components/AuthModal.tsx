import { useState } from 'react'
import { ShieldCheck, Sparkles, UserPlus, LogIn, Zap, X } from 'lucide-react'
import { apiClient, extractApiError } from '../api/client'
import type { UserProfile } from '../types'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish']
const DIETS = ['veg', 'jain', 'egg', 'nonveg'] as const

interface AuthModalProps {
  onAuthenticated: (user: UserProfile) => void
  onClose?: () => void
  canClose?: boolean
}

export function AuthModal({ onAuthenticated, onClose, canClose = false }: AuthModalProps) {
  const [mode, setMode] = useState<'login' | 'signup' | 'demo'>('login')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [city, setCity] = useState('Bengaluru')
  const [diet, setDiet] = useState<(typeof DIETS)[number]>('veg')
  const [allergens, setAllergens] = useState<string[]>(['peanut'])
  const [budget, setBudget] = useState<string>('500')
  const [address, setAddress] = useState('')

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if ((mode === 'login' || mode === 'signup') && !email.trim()) {
      setError('Please enter your email address.')
      return
    }
    if (mode === 'signup' && password.length < 6) {
      setError('Password must be at least 6 characters long.')
      return
    }
    if (mode === 'signup' && !name.trim()) {
      setError('Please enter your full name.')
      return
    }

    setLoading(true)
    try {
      const parsedBudget = budget.trim() ? Number(budget) : null
      if (mode === 'demo') {
        const res = await apiClient.createGuestSession({
          diet,
          allergens,
          city,
          budget: parsedBudget && parsedBudget > 0 ? parsedBudget : null,
        })
        onAuthenticated(res.user)
      } else if (mode === 'login') {
        const res = await apiClient.login({ email: email.trim(), password })
        onAuthenticated(res.user)
      } else {
        const res = await apiClient.signup({
          email: email.trim(),
          password,
          name: name.trim(),
          diet,
          allergens,
          city,
          budget: parsedBudget && parsedBudget > 0 ? parsedBudget : null,
          default_address: address.trim() || null,
        })
        onAuthenticated(res.user)
      }
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }

  const card = (
    <div className="relative w-full max-w-md rounded-2xl border border-stone-200 bg-white p-6 shadow-2xl sm:p-7">
      {canClose && onClose && (
        <button
          type="button"
          onClick={onClose}
          className="absolute right-4 top-4 rounded-lg p-1.5 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
          aria-label="Close"
        >
          <X className="h-4 w-4" />
        </button>
      )}

      <div className="mb-5 flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-orange-500 to-amber-500 text-white shadow-sm">
          <Sparkles className="h-6 w-6" />
        </div>
        <div>
          <h2 className="text-xl font-extrabold tracking-tight text-stone-900">Twiggy Genie</h2>
          <p className="text-xs text-stone-500">Order food from any AI assistant</p>
        </div>
      </div>

      {/* Primary Login / Sign Up switch */}
      <div className="mb-4 grid grid-cols-2 gap-1 rounded-xl bg-stone-100 p-1 text-xs font-semibold">
        <button
          type="button"
          onClick={() => {
            setMode('login')
            setError(null)
          }}
          className={`flex items-center justify-center gap-1.5 rounded-lg py-2 transition ${
            mode === 'login' ? 'bg-white text-orange-600 shadow-xs' : 'text-stone-600 hover:text-stone-900'
          }`}
        >
          <LogIn className="h-3.5 w-3.5" /> Sign In
        </button>
        <button
          type="button"
          onClick={() => {
            setMode('signup')
            setError(null)
          }}
          className={`flex items-center justify-center gap-1.5 rounded-lg py-2 transition ${
            mode === 'signup' ? 'bg-white text-orange-600 shadow-xs' : 'text-stone-600 hover:text-stone-900'
          }`}
        >
          <UserPlus className="h-3.5 w-3.5" /> Sign Up
        </button>
      </div>

      {mode === 'demo' && (
        <div className="mb-4 flex items-center justify-between rounded-xl border border-orange-200 bg-orange-50 px-3 py-2 text-xs text-orange-800">
          <span className="inline-flex items-center gap-1.5 font-semibold">
            <Zap className="h-3.5 w-3.5" /> Quick Start / Demo Session
          </span>
          <button
            type="button"
            onClick={() => {
              setMode('login')
              setError(null)
            }}
            className="font-semibold underline hover:text-orange-950"
          >
            Back to Sign In
          </button>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-3" noValidate>
        {mode === 'signup' && (
          <div>
            <label className="mb-1 block text-xs font-medium text-stone-700">Full Name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Your name"
              className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
            />
          </div>
        )}

        {(mode === 'login' || mode === 'signup') && (
          <>
            <div>
              <label className="mb-1 block text-xs font-medium text-stone-700">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-stone-700">Password</label>
              <input
                type="password"
                required
                minLength={mode === 'signup' ? 6 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === 'signup' ? 'Min 6 characters' : 'Enter your password'}
                className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
              />
            </div>
          </>
        )}

        {(mode === 'demo' || mode === 'signup') && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-stone-700">City</label>
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-stone-700">Budget (₹)</label>
                <input
                  type="number"
                  min={50}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="500"
                  className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-stone-700">Diet Preference</label>
              <div className="grid grid-cols-4 gap-1.5">
                {DIETS.map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => setDiet(d)}
                    className={`rounded-lg border px-2 py-1.5 text-xs font-medium capitalize transition ${
                      diet === d
                        ? 'border-orange-500 bg-orange-50 text-orange-700'
                        : 'border-stone-200 text-stone-600 hover:bg-stone-50'
                    }`}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-stone-700">
                Allergens to block (enforced on backend)
              </label>
              <div className="flex flex-wrap gap-1.5">
                {ALLERGENS.map((a) => {
                  const active = allergens.includes(a)
                  return (
                    <button
                      key={a}
                      type="button"
                      onClick={() => toggleAllergen(a)}
                      className={`rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                        active
                          ? 'border-red-300 bg-red-50 text-red-700'
                          : 'border-stone-200 bg-white text-stone-600 hover:bg-stone-50'
                      }`}
                    >
                      {active ? `✕ ${a.replace('_', ' ')}` : a.replace('_', ' ')}
                    </button>
                  )
                })}
              </div>
            </div>
          </>
        )}

        {mode === 'signup' && (
          <div>
            <label className="mb-1 block text-xs font-medium text-stone-700">
              Delivery Address (optional)
            </label>
            <input
              type="text"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder="e.g. Indiranagar, Bengaluru"
              className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
            />
          </div>
        )}

        <button
          type="submit"
          disabled={loading}
          className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-orange-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-orange-700 disabled:opacity-60"
        >
          {loading
            ? 'Authenticating...'
            : mode === 'login'
              ? 'Sign In'
              : mode === 'signup'
                ? 'Create Account'
                : 'Start Demo Session'}
        </button>
      </form>

      {/* Separate Quick Start / Demo option */}
      {mode !== 'demo' && (
        <div className="mt-4 border-t border-stone-100 pt-4">
          <button
            type="button"
            onClick={() => {
              setMode('demo')
              setError(null)
            }}
            className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-orange-200 bg-orange-50 px-4 py-2 text-xs font-semibold text-orange-700 transition hover:bg-orange-100"
          >
            <Zap className="h-3.5 w-3.5" />
            Quick Start / Demo Access
          </button>
        </div>
      )}

      <div className="mt-4 flex items-center gap-2 rounded-xl bg-emerald-50 px-3 py-2 text-[11px] text-emerald-800">
        <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
        <span>Real JWT authentication with per-user cart, order, allergen & diet isolation.</span>
      </div>
    </div>
  )

  if (canClose) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4 backdrop-blur-xs">
        {card}
      </div>
    )
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gradient-to-br from-orange-50 via-stone-50 to-amber-50 p-4">
      {card}
    </div>
  )
}
