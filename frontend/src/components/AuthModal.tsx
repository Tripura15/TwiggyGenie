import { useState } from 'react'
import { ShieldCheck, Sparkles, UserPlus, LogIn, X } from 'lucide-react'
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
  const [mode, setMode] = useState<'guest' | 'login' | 'signup'>('guest')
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
    setLoading(true)
    try {
      const parsedBudget = budget.trim() ? Number(budget) : null
      if (mode === 'guest') {
        const res = await apiClient.createGuestSession({
          diet,
          allergens,
          city,
          budget: parsedBudget && parsedBudget > 0 ? parsedBudget : null,
        })
        onAuthenticated(res.user)
      } else if (mode === 'login') {
        const res = await apiClient.login({ email, password })
        onAuthenticated(res.user)
      } else {
        const res = await apiClient.signup({
          email,
          password,
          name: name.trim() || 'Foodie',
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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4 backdrop-blur-xs">
      <div className="relative w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl border border-stone-200">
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
            <h2 className="text-lg font-bold text-stone-900">Twiggy Genie</h2>
            <p className="text-xs text-stone-500">Order food from any AI assistant</p>
          </div>
        </div>

        <div className="mb-4 grid grid-cols-3 gap-1 rounded-xl bg-stone-100 p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => {
              setMode('guest')
              setError(null)
            }}
            className={`rounded-lg py-1.5 transition ${mode === 'guest' ? 'bg-white text-orange-600 shadow-xs' : 'text-stone-600 hover:text-stone-900'}`}
          >
            Quick Start
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('login')
              setError(null)
            }}
            className={`flex items-center justify-center gap-1 rounded-lg py-1.5 transition ${mode === 'login' ? 'bg-white text-orange-600 shadow-xs' : 'text-stone-600 hover:text-stone-900'}`}
          >
            <LogIn className="h-3.5 w-3.5" /> Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('signup')
              setError(null)
            }}
            className={`flex items-center justify-center gap-1 rounded-lg py-1.5 transition ${mode === 'signup' ? 'bg-white text-orange-600 shadow-xs' : 'text-stone-600 hover:text-stone-900'}`}
          >
            <UserPlus className="h-3.5 w-3.5" /> Sign Up
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3">
          {mode === 'signup' && (
            <div>
              <label className="mb-1 block text-xs font-medium text-stone-700">Name</label>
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
                  placeholder={mode === 'signup' ? 'Min 6 characters' : 'Your password'}
                  className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
                />
              </div>
            </>
          )}

          {(mode === 'guest' || mode === 'signup') && (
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
              ? 'Connecting...'
              : mode === 'guest'
                ? 'Start Ordering with Genie'
                : mode === 'login'
                  ? 'Sign In'
                  : 'Create Account'}
          </button>
        </form>

        <div className="mt-4 flex items-center gap-2 rounded-xl bg-emerald-50 px-3 py-2 text-[11px] text-emerald-800">
          <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
          <span>Isolated per-user session with server-side diet, allergen & confirmation guards.</span>
        </div>
      </div>
    </div>
  )
}
