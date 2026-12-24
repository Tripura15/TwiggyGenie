import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  Bot,
  Clock,
  LogOut,
  MapPin,
  MessageSquare,
  Search,
  Send,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  User as UserIcon,
  WifiOff,
  X,
} from 'lucide-react'
import { apiClient, extractApiError, getStoredToken, setStoredToken, streamChatTurn } from './api/client'
import { AuthModal } from './components/AuthModal'
import { CartPanel } from './components/CartPanel'
import { DishCard } from './components/DishCard'
import { OrderPreviewModal } from './components/OrderPreviewModal'
import { OrderTrackerPanel } from './components/OrderTrackerPanel'
import { RestaurantCard, RestaurantSearchNote } from './components/RestaurantCard'
import { ToolActivityBar } from './components/ToolActivityBar'
import type {
  Cart,
  ChatMessage,
  Dish,
  MenuResponse,
  Order,
  OrderPreview,
  Restaurant,
  ToolCallRecord,
  UserProfile,
} from './types'
import { getRestaurantImage } from './utils/foodImages'

const CITIES = ['Bengaluru', 'Hyderabad', 'Chennai', 'Mumbai', 'Delhi', 'Pune']

const CUISINES = [
  'All',
  'South Indian',
  'North Indian',
  'Biryani',
  'Chinese',
  'Street Food',
  'Healthy',
  'Desserts',
  'Seafood',
]

const SUGGESTED_PROMPTS = [
  'Order something spicy under ₹300, no peanuts, vegetarian',
  'Show me open South Indian restaurants',
  'Get me a light Jain lunch without gluten',
  'What is currently in my cart?',
]

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [authChecked, setAuthChecked] = useState(false)
  const [showAuthModal, setShowAuthModal] = useState(false)

  const [online, setOnline] = useState<boolean>(true)
  const [bannerError, setBannerError] = useState<string | null>(null)

  const [activeTab, setActiveTab] = useState<'discover' | 'chat'>('discover')

  // Discover state (real backend restaurants & selected menu)
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [restaurantsLoading, setRestaurantsLoading] = useState(false)
  const [selectedCuisine, setSelectedCuisine] = useState<string>('All')
  const [browseAllCities, setBrowseAllCities] = useState<boolean>(false)
  const [browseQuery, setBrowseQuery] = useState('')
  const [searchNote, setSearchNote] = useState<string | null>(null)
  const [matchedDishes, setMatchedDishes] = useState<Dish[]>([])
  const [selectedMenu, setSelectedMenu] = useState<MenuResponse | null>(null)
  const [menuLoading, setMenuLoading] = useState(false)
  const [switchingCity, setSwitchingCity] = useState(false)

  // Chat state
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)

  // Cart & order state
  const [cart, setCart] = useState<Cart | null>(null)
  const [cartLoading, setCartLoading] = useState(false)
  const [busyDishId, setBusyDishId] = useState<string | null>(null)

  const [preview, setPreview] = useState<OrderPreview | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [placing, setPlacing] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)

  const [orders, setOrders] = useState<Order[]>([])
  const [ordersLoading, setOrdersLoading] = useState(false)
  const [busyOrderId, setBusyOrderId] = useState<string | null>(null)

  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false)

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  useEffect(() => {
    if (activeTab === 'chat') scrollToBottom()
  }, [messages, activeTab, scrollToBottom])

  useEffect(() => {
    let active = true
    ;(async () => {
      try {
        await apiClient.health()
        if (active) setOnline(true)
      } catch {
        if (active) setOnline(false)
      }

      const existing = getStoredToken()
      if (existing) {
        try {
          const me = await apiClient.getMe()
          if (active) setUser(me)
        } catch {
          setStoredToken(null)
        }
      }
      if (active) setAuthChecked(true)
    })()

    const onOnline = () => setOnline(true)
    const onOffline = () => setOnline(false)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    return () => {
      active = false
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [])

  const loadRestaurants = useCallback(
    async (opts?: { cuisine?: string; q?: string; city?: string; allCities?: boolean }) => {
      const targetAllCities = opts?.allCities ?? browseAllCities
      const targetCity = targetAllCities ? undefined : (opts?.city ?? user?.city)
      const targetCuisine = opts?.cuisine ?? selectedCuisine
      const targetQ = (opts?.q ?? browseQuery).trim()
      setRestaurantsLoading(true)
      setSearchNote(null)
      setMatchedDishes([])
      try {
        const cuisineParam = targetCuisine && targetCuisine !== 'All' ? targetCuisine : undefined
        const res = await apiClient.searchRestaurants({
          city: targetCity,
          cuisine: cuisineParam,
          is_open: true,
          q: targetQ || undefined,
          limit: 120,
        })

        // When user types a search query, also search real dishes strictly inside targetCity (unless All Cities is active)
        if (targetQ) {
          const dishRes = await apiClient.searchDishes({
            city: targetCity,
            q: targetQ,
            cuisine: cuisineParam,
            diet: user?.diet,
            exclude_allergens: user?.allergens.join(',') || undefined,
            is_open: true,
            limit: 18,
          })
          setMatchedDishes(dishRes.items)
        }

        setRestaurants(res.items)
        setSearchNote(res.note)
        setOnline(true)
      } catch (err) {
        setBannerError(extractApiError(err))
      } finally {
        setRestaurantsLoading(false)
      }
    },
    [user?.city, user?.diet, user?.allergens, selectedCuisine, browseQuery, browseAllCities],
  )

  const refreshCart = useCallback(async () => {
    if (!user) return
    setCartLoading(true)
    try {
      const data = await apiClient.getCart()
      setCart(data)
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setCartLoading(false)
    }
  }, [user])

  const refreshOrders = useCallback(async () => {
    if (!user) return
    setOrdersLoading(true)
    try {
      const data = await apiClient.listOrders()
      setOrders(data)
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setOrdersLoading(false)
    }
  }, [user])

  useEffect(() => {
    if (!user) return
    refreshCart()
    refreshOrders()
    loadRestaurants({ city: user.city, cuisine: 'All', q: '' })
    setMessages([
      {
        id: makeId(),
        role: 'assistant',
        text: `Hi ${user.name}! I'm Twiggy Genie. I'm ready to help you discover safe ${user.diet.toUpperCase()} dishes in ${user.city}${user.allergens.length ? ` (blocking: ${user.allergens.join(', ')})` : ''}. Ask me anything or browse restaurants in the Discover tab.`,
        createdAt: new Date().toISOString(),
      },
    ])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const handleAuthenticated = (profile: UserProfile) => {
    setUser(profile)
    setShowAuthModal(false)
    setSessionId(null)
    setSelectedMenu(null)
    setActiveTab('discover')
    setBannerError(null)
  }

  const handleCityChange = async (newCity: string) => {
    if (!user || newCity === user.city) return
    setBannerError(null)
    setSwitchingCity(true)
    setSelectedMenu(null)
    setSelectedCuisine('All')
    setBrowseAllCities(false)
    setBrowseQuery('')
    setMatchedDishes([])
    try {
      const updatedUser = await apiClient.updateMe({ city: newCity })
      setUser(updatedUser)
      setActiveTab('discover')
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setSwitchingCity(false)
    }
  }

  const handleSignOut = () => {
    abortRef.current?.abort()
    setStoredToken(null)
    setUser(null)
    setCart(null)
    setOrders([])
    setMessages([])
    setRestaurants([])
    setMatchedDishes([])
    setSelectedCuisine('All')
    setBrowseAllCities(false)
    setBrowseQuery('')
    setSearchNote(null)
    setSelectedMenu(null)
    setSessionId(null)
    setPreview(null)
  }

  const handleCuisineSelect = (cuisine: string) => {
    setSelectedCuisine(cuisine)
    setSelectedMenu(null)
    loadRestaurants({ cuisine, q: browseQuery })
  }

  const handleBrowseSearch = async (e?: React.FormEvent) => {
    e?.preventDefault()
    if (!user) {
      setShowAuthModal(true)
      return
    }
    setSelectedMenu(null)
    setActiveTab('discover')
    await loadRestaurants({ cuisine: selectedCuisine, q: browseQuery })
  }

  const handleViewMenu = async (restaurant: Restaurant) => {
    if (!user) return
    setBannerError(null)
    setMenuLoading(true)
    setActiveTab('discover')
    try {
      const menu: MenuResponse = await apiClient.getMenu(restaurant.id, {
        diet: user.diet,
        exclude_allergens: user.allergens.join(',') || undefined,
      })
      setSelectedMenu(menu)
      // Also record visible MCP tool activity in chat history
      setMessages((prev) => [
        ...prev,
        {
          id: makeId(),
          role: 'assistant',
          text: `Opened menu for ${menu.restaurant.name} (${menu.total_dishes} safe ${user.diet} dishes).`,
          createdAt: new Date().toISOString(),
          toolCalls: [{ name: 'get_menu', arguments: { restaurant_id: restaurant.id }, is_error: false }],
        },
      ])
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setMenuLoading(false)
    }
  }

  const handleAddDish = async (dish: Dish) => {
    if (!user) return
    setBannerError(null)
    setBusyDishId(dish.id)
    try {
      const updated = await apiClient.addToCart(dish.id, 1, false)
      setCart(updated)
    } catch (err) {
      const msg = extractApiError(err)
      if (msg.toLowerCase().includes('already contains items from restaurant')) {
        if (window.confirm(`${msg}\n\nReplace your current cart with items from ${dish.restaurant_name || dish.restaurant_id}?`)) {
          try {
            const replaced = await apiClient.addToCart(dish.id, 1, true)
            setCart(replaced)
            return
          } catch (err2) {
            setBannerError(extractApiError(err2))
            return
          }
        }
      }
      setBannerError(msg)
    } finally {
      setBusyDishId(null)
    }
  }

  const handleUpdateQty = async (dishId: string, quantity: number) => {
    setBannerError(null)
    setBusyDishId(dishId)
    try {
      const updated = await apiClient.updateCartItem(dishId, Math.max(0, quantity))
      setCart(updated)
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setBusyDishId(null)
    }
  }

  const handleRemoveItem = async (dishId: string) => {
    setBannerError(null)
    setBusyDishId(dishId)
    try {
      const updated = await apiClient.removeCartItem(dishId)
      setCart(updated)
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setBusyDishId(null)
    }
  }

  const handleClearCart = async () => {
    setBannerError(null)
    try {
      const updated = await apiClient.clearCart()
      setCart(updated)
    } catch (err) {
      setBannerError(extractApiError(err))
    }
  }

  const handlePreviewOrder = async () => {
    setBannerError(null)
    setPreviewError(null)
    setPreviewLoading(true)
    try {
      const p = await apiClient.previewOrder()
      setPreview(p)
      setMobileDrawerOpen(false)
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setPreviewLoading(false)
    }
  }

  const handleConfirmPlaceOrder = async (highValueConfirmed: boolean) => {
    if (!preview) return
    setPreviewError(null)
    setPlacing(true)
    try {
      const placed = await apiClient.placeOrder({
        confirmation_id: preview.confirmation_id,
        high_value_confirmed: highValueConfirmed,
      })
      setPreview(null)
      await Promise.all([refreshCart(), refreshOrders()])
      setMessages((prev) => [
        ...prev,
        {
          id: makeId(),
          role: 'assistant',
          text: `Order confirmed at ${placed.restaurant_name}! Order ID: ${placed.id.slice(0, 8)} • Total: ₹${placed.total} • ETA: ~${placed.eta_minutes} min.`,
          createdAt: new Date().toISOString(),
          order: placed,
          toolCalls: [{ name: 'place_order', arguments: { confirmation_id: preview.confirmation_id }, is_error: false }],
        },
      ])
    } catch (err) {
      setPreviewError(extractApiError(err))
    } finally {
      setPlacing(false)
    }
  }

  const handleAdvanceOrder = async (orderId: string) => {
    setBusyOrderId(orderId)
    setBannerError(null)
    try {
      const updated = await apiClient.advanceOrder(orderId)
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)))
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setBusyOrderId(null)
    }
  }

  const handleCancelOrder = async (orderId: string) => {
    setBusyOrderId(orderId)
    setBannerError(null)
    try {
      const updated = await apiClient.cancelOrder(orderId, 'Cancelled by user')
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)))
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setBusyOrderId(null)
    }
  }

  const sendMessage = async (textOverride?: string) => {
    const messageText = (textOverride ?? input).trim()
    if (!messageText || sending) return
    if (!user) {
      setShowAuthModal(true)
      return
    }

    setActiveTab('chat')
    setBannerError(null)
    setInput('')
    setSending(true)

    const userMsg: ChatMessage = {
      id: makeId(),
      role: 'user',
      text: messageText,
      createdAt: new Date().toISOString(),
    }
    const assistantMsgId = makeId()
    const placeholder: ChatMessage = {
      id: assistantMsgId,
      role: 'assistant',
      text: 'Thinking...',
      createdAt: new Date().toISOString(),
      toolCalls: [],
      isStreaming: true,
    }
    setMessages((prev) => [...prev, userMsg, placeholder])

    const controller = new AbortController()
    abortRef.current = controller
    const streamedTools: ToolCallRecord[] = []

    await streamChatTurn(
      { message: messageText, session_id: sessionId },
      {
        onStatus: (status) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId && m.isStreaming ? { ...m, text: `${status}...` } : m,
            ),
          )
        },
        onToolCall: (tool) => {
          streamedTools.push(tool)
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, toolCalls: [...streamedTools] } : m,
            ),
          )
        },
        onFinal: (finalPayload) => {
          setSessionId(finalPayload.session_id)
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    text: finalPayload.reply,
                    isStreaming: false,
                    toolCalls: [...streamedTools],
                    preview: finalPayload.preview ?? undefined,
                    order: finalPayload.order ?? undefined,
                    error: finalPayload.error,
                  }
                : m,
            ),
          )
          if (finalPayload.preview) {
            setPreview(finalPayload.preview)
          }
          if (finalPayload.order) {
            refreshOrders()
          }
          if (streamedTools.some((t) => ['add_to_cart', 'view_cart', 'place_order'].includes(t.name))) {
            refreshCart()
          }
        },
        onError: (errMsg) => {
          setOnline(false)
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? { ...m, text: errMsg, isStreaming: false, error: errMsg }
                : m,
            ),
          )
        },
      },
      controller.signal,
    )

    setSending(false)
  }

  const cartItemCount = cart?.items.reduce((sum, i) => sum + i.quantity, 0) ?? 0

  // Show dedicated Login / Sign Up screen when unauthenticated (never bypass auth)
  if (!authChecked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-stone-50 text-sm font-medium text-stone-500">
        Loading Twiggy Genie...
      </div>
    )
  }

  if (!user) {
    return <AuthModal onAuthenticated={handleAuthenticated} canClose={false} />
  }

  const restaurantsHeading = browseAllCities
    ? selectedCuisine === 'All'
      ? 'Open Restaurants Across All Cities'
      : `${selectedCuisine} Restaurants Across All Cities`
    : selectedCuisine === 'All'
      ? `Open Restaurants in ${user.city}`
      : `${selectedCuisine} Restaurants in ${user.city}`

  return (
    <div className="flex h-screen flex-col bg-stone-50 text-stone-900">
      {/* Top Navigation Bar */}
      <header className="z-20 flex shrink-0 items-center justify-between border-b border-stone-200 bg-white px-4 py-2.5 shadow-xs lg:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => {
              setActiveTab('discover')
              setSelectedMenu(null)
            }}
            className="flex items-center gap-2.5 text-left"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-orange-500 to-amber-500 text-white shadow-sm">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-extrabold leading-tight tracking-tight text-stone-900">
                Twiggy Genie
              </h1>
              <p className="text-[10px] font-medium text-stone-500">
                Order food from any AI assistant
              </p>
            </div>
          </button>
        </div>

        {/* Center View Switcher */}
        {user && (
          <div className="hidden items-center gap-1 rounded-xl bg-stone-100 p-1 md:flex">
            <button
              type="button"
              onClick={() => setActiveTab('discover')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                activeTab === 'discover'
                  ? 'bg-white text-orange-600 shadow-xs'
                  : 'text-stone-600 hover:text-stone-900'
              }`}
            >
              <Store className="h-3.5 w-3.5" />
              Discover Food
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('chat')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                activeTab === 'chat'
                  ? 'bg-white text-orange-600 shadow-xs'
                  : 'text-stone-600 hover:text-stone-900'
              }`}
            >
              <MessageSquare className="h-3.5 w-3.5" />
              Genie AI Chat
            </button>
          </div>
        )}

        <div className="flex items-center gap-2">
          {!online && (
            <span className="inline-flex items-center gap-1 rounded-full border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-700">
              <WifiOff className="h-3.5 w-3.5" /> Offline
            </span>
          )}

          {user ? (
            <>
              <div className="flex items-center gap-2 rounded-full border border-stone-200 bg-stone-50 px-2.5 py-1 text-xs">
                <MapPin className="h-3.5 w-3.5 shrink-0 text-orange-500" />
                <select
                  aria-label="Select city"
                  disabled={switchingCity}
                  value={user.city}
                  onChange={(e) => handleCityChange(e.target.value)}
                  className="cursor-pointer bg-transparent font-semibold text-stone-800 focus:outline-none disabled:opacity-50"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <span className="hidden text-stone-300 xl:inline">|</span>
                <span className="hidden font-bold uppercase text-emerald-700 xl:inline">{user.diet}</span>
                {user.allergens.length > 0 && (
                  <>
                    <span className="hidden text-stone-300 xl:inline">|</span>
                    <span className="hidden font-medium text-rose-600 xl:inline">
                      No {user.allergens.join(', ')}
                    </span>
                  </>
                )}
              </div>

              <button
                type="button"
                onClick={() => setMobileDrawerOpen(true)}
                className="relative inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-50 lg:hidden"
              >
                <ShoppingBag className="h-4 w-4 text-orange-600" />
                Cart
                {cartItemCount > 0 && (
                  <span className="rounded-full bg-orange-600 px-1.5 text-[10px] text-white">
                    {cartItemCount}
                  </span>
                )}
              </button>

              <button
                type="button"
                onClick={handleSignOut}
                className="inline-flex items-center gap-1 rounded-xl border border-stone-200 px-2.5 py-1.5 text-xs font-medium text-stone-600 hover:bg-stone-100"
                title="Sign out"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Sign out</span>
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => setShowAuthModal(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-700"
            >
              <UserIcon className="h-3.5 w-3.5" /> Start Session
            </button>
          )}
        </div>
      </header>

      {/* Mobile View Switcher */}
      {user && (
        <div className="flex shrink-0 gap-1 border-b border-stone-200 bg-white px-4 py-2 md:hidden">
          <button
            type="button"
            onClick={() => setActiveTab('discover')}
            className={`flex-1 rounded-lg py-1.5 text-xs font-semibold transition ${
              activeTab === 'discover' ? 'bg-orange-600 text-white' : 'bg-stone-100 text-stone-600'
            }`}
          >
            Discover Food
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('chat')}
            className={`flex-1 rounded-lg py-1.5 text-xs font-semibold transition ${
              activeTab === 'chat' ? 'bg-orange-600 text-white' : 'bg-stone-100 text-stone-600'
            }`}
          >
            Genie AI Chat
          </button>
        </div>
      )}

      {/* Error banner */}
      {bannerError && (
        <div className="flex items-center justify-between gap-2 border-b border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{bannerError}</span>
          </div>
          <button
            type="button"
            onClick={() => setBannerError(null)}
            className="rounded p-0.5 hover:bg-red-100"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Main Dashboard Layout */}
      <div className="mx-auto flex w-full max-w-[1440px] flex-1 gap-4 overflow-hidden p-3 lg:p-4">
        {/* Main Content Pane: Discover OR AI Chat */}
        <main className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-xs">
          {activeTab === 'discover' ? (
            <div className="flex-1 overflow-y-auto">
              {/* Hero Banner (shown on restaurant list view) */}
              {!selectedMenu && (
                <div className="bg-gradient-to-r from-orange-600 via-orange-500 to-amber-500 px-5 py-5 text-white">
                  <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                    <div>
                      <h2 className="text-xl font-extrabold tracking-tight">
                        Craving something great{user ? ` in ${user.city}` : ''}?
                      </h2>
                      <p className="mt-1 text-xs text-orange-50">
                        {user
                          ? `Showing open restaurants with ${user.diet.toUpperCase()} options${user.allergens.length ? ` • blocking ${user.allergens.join(', ')}` : ''} • enforced by our MCP backend.`
                          : 'Discover real restaurants, browse safe menus, and order effortlessly with Twiggy Genie AI.'}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActiveTab('chat')}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 text-xs font-bold text-orange-600 shadow-sm transition hover:bg-orange-50"
                    >
                      <Bot className="h-4 w-4" />
                      Ask Genie AI
                    </button>
                  </div>

                  {/* Search bar inside hero */}
                  <form onSubmit={handleBrowseSearch} className="mt-4 flex gap-2">
                    <div className="relative flex-1">
                      <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-400" />
                      <input
                        type="text"
                        value={browseQuery}
                        onChange={(e) => setBrowseQuery(e.target.value)}
                        placeholder="Search restaurants by name (e.g. Chaat Hub, Dosa, Biryani)..."
                        className="w-full rounded-xl border-0 bg-white py-2.5 pl-10 pr-3 text-sm text-stone-900 shadow-sm placeholder:text-stone-400 focus:outline-none focus:ring-2 focus:ring-amber-300"
                      />
                    </div>
                    <button
                      type="submit"
                      className="shrink-0 rounded-xl bg-stone-900 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-stone-800"
                    >
                      Search
                    </button>
                  </form>
                </div>
              )}

              {/* Cuisine filter pills + All Cities toggle */}
              {!selectedMenu && (
                <div className="flex flex-wrap items-center gap-2 border-b border-stone-100 bg-white px-5 py-3">
                  {CUISINES.map((cuisine) => (
                    <button
                      key={cuisine}
                      type="button"
                      onClick={() => handleCuisineSelect(cuisine)}
                      className={`shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                        selectedCuisine === cuisine
                          ? 'border-orange-600 bg-orange-600 text-white shadow-xs'
                          : 'border-stone-200 bg-stone-50 text-stone-700 hover:border-orange-300 hover:bg-orange-50'
                      }`}
                    >
                      {cuisine}
                    </button>
                  ))}
                  <span className="mx-1 h-5 w-px shrink-0 bg-stone-200" />
                  <button
                    type="button"
                    onClick={() => {
                      const next = !browseAllCities
                      setBrowseAllCities(next)
                      loadRestaurants({ allCities: next, cuisine: selectedCuisine, q: browseQuery })
                    }}
                    className={`shrink-0 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                      browseAllCities
                        ? 'border-stone-900 bg-stone-900 text-white'
                        : 'border-stone-200 bg-white text-stone-600 hover:bg-stone-50'
                    }`}
                  >
                    {browseAllCities ? 'All Cities ✓' : 'All Cities'}
                  </button>
                </div>
              )}

              {/* Selected Restaurant Menu View */}
              {selectedMenu ? (
                <div>
                  <div className="relative h-44 w-full overflow-hidden bg-stone-900">
                    <img
                      src={getRestaurantImage(selectedMenu.restaurant.cuisine, selectedMenu.restaurant.id)}
                      alt={selectedMenu.restaurant.name}
                      className="h-full w-full object-cover opacity-75"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/30 to-transparent" />
                    <button
                      type="button"
                      onClick={() => setSelectedMenu(null)}
                      className="absolute left-4 top-4 inline-flex items-center gap-1.5 rounded-xl bg-white/95 px-3 py-1.5 text-xs font-semibold text-stone-900 shadow-sm hover:bg-white"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" /> Back to Restaurants
                    </button>
                    <div className="absolute bottom-4 left-5 right-5 text-white">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-2xl font-extrabold">{selectedMenu.restaurant.name}</h2>
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500 px-2 py-0.5 text-[11px] font-bold">
                          <Star className="h-3 w-3 fill-white" />
                          {selectedMenu.restaurant.rating.toFixed(1)}
                        </span>
                      </div>
                      <p className="mt-1 flex flex-wrap items-center gap-3 text-xs text-stone-200">
                        <span>{selectedMenu.restaurant.cuisine} • {selectedMenu.restaurant.city}</span>
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5" /> {selectedMenu.restaurant.open_hours}
                        </span>
                        <span className="font-semibold text-emerald-300">
                          {selectedMenu.total_dishes} safe {user?.diet} dishes
                        </span>
                      </p>
                    </div>
                  </div>

                  <div className="p-5">
                    {menuLoading ? (
                      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                        {[1, 2, 3, 4].map((i) => (
                          <div key={i} className="h-32 animate-pulse rounded-2xl bg-stone-100" />
                        ))}
                      </div>
                    ) : selectedMenu.dishes.length === 0 ? (
                      <div className="rounded-2xl border border-stone-200 bg-stone-50 p-10 text-center">
                        <p className="text-sm font-semibold text-stone-700">
                          No dishes match your dietary & allergen profile here.
                        </p>
                        <button
                          type="button"
                          onClick={() => setSelectedMenu(null)}
                          className="mt-3 rounded-xl bg-orange-600 px-4 py-2 text-xs font-semibold text-white hover:bg-orange-700"
                        >
                          Browse Other Restaurants
                        </button>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
                        {selectedMenu.dishes.map((dish) => (
                          <DishCard
                            key={dish.id}
                            dish={dish}
                            cuisineHint={selectedMenu.restaurant.cuisine}
                            adding={busyDishId === dish.id}
                            disabled={!selectedMenu.restaurant.is_open}
                            onAdd={handleAddDish}
                          />
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                /* Restaurant Card Grid + Matching Dish Results */
                <div className="p-5">
                  {matchedDishes.length > 0 && (
                    <div className="mb-6">
                      <h3 className="mb-3 text-sm font-bold text-stone-900">
                        Matching Dishes for &ldquo;{browseQuery.trim()}&rdquo;
                        <span className="ml-2 text-xs font-medium text-stone-400">
                          ({matchedDishes.length} safe {user?.diet} results)
                        </span>
                      </h3>
                      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
                        {matchedDishes.map((dish) => (
                          <DishCard
                            key={dish.id}
                            dish={dish}
                            cuisineHint={selectedCuisine !== 'All' ? selectedCuisine : undefined}
                            adding={busyDishId === dish.id}
                            disabled={dish.restaurant_is_open === false}
                            onAdd={handleAddDish}
                          />
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="mb-4 flex items-center justify-between">
                    <h3 className="text-sm font-bold text-stone-900">
                      {restaurantsHeading}
                      {!restaurantsLoading && (
                        <span className="ml-2 text-xs font-medium text-stone-400">
                          ({restaurants.length})
                        </span>
                      )}
                    </h3>
                  </div>

                  {searchNote && (
                    <div className="mb-4">
                      <RestaurantSearchNote note={searchNote} />
                    </div>
                  )}

                  {restaurantsLoading || menuLoading ? (
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
                      {[1, 2, 3, 4, 5, 6].map((i) => (
                        <div key={i} className="h-64 animate-pulse rounded-2xl bg-stone-100" />
                      ))}
                    </div>
                  ) : restaurants.length === 0 && matchedDishes.length === 0 ? (
                    <div className="rounded-2xl border border-stone-200 bg-stone-50 p-10 text-center">
                      <Store className="mx-auto mb-2 h-8 w-8 text-stone-300" />
                      <p className="text-sm font-semibold text-stone-700">
                        {selectedCuisine !== 'All' && !browseAllCities
                          ? `No open ${selectedCuisine} restaurants in ${user.city}.`
                          : 'No open restaurants found.'}
                      </p>
                      <div className="mt-3 flex flex-wrap justify-center gap-2">
                        {!browseAllCities && (
                          <button
                            type="button"
                            onClick={() => {
                              setBrowseAllCities(true)
                              loadRestaurants({ allCities: true, cuisine: selectedCuisine, q: browseQuery })
                            }}
                            className="rounded-xl bg-orange-600 px-4 py-2 text-xs font-semibold text-white hover:bg-orange-700"
                          >
                            Show {selectedCuisine !== 'All' ? selectedCuisine : 'Restaurants'} Across All Cities
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedCuisine('All')
                            setBrowseQuery('')
                            setBrowseAllCities(false)
                            loadRestaurants({ cuisine: 'All', q: '', allCities: false })
                          }}
                          className="rounded-xl border border-stone-300 bg-white px-4 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-100"
                        >
                          Reset Filters
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
                      {restaurants.map((r) => (
                        <RestaurantCard key={r.id} restaurant={r} onViewMenu={handleViewMenu} />
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            /* Genie AI Chat Tab */
            <div className="flex flex-1 flex-col overflow-hidden">
              <div className="flex items-center justify-between border-b border-stone-100 bg-stone-50/70 px-4 py-2.5">
                <div className="flex items-center gap-2">
                  <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-orange-100 text-orange-600">
                    <Bot className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-stone-900">Twiggy Genie AI Assistant</p>
                    <p className="text-[10px] text-stone-500">
                      Connected via MCP Streamable HTTP • live tool activity shown below
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveTab('discover')}
                  className="rounded-lg border border-stone-200 bg-white px-2.5 py-1 text-[11px] font-medium text-stone-600 hover:bg-stone-50"
                >
                  Back to Menu Grid
                </button>
              </div>

              <div className="flex-1 space-y-4 overflow-y-auto p-4">
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`flex gap-2.5 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                  >
                    {msg.role === 'assistant' && (
                      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-orange-100 text-orange-600">
                        <Bot className="h-4 w-4" />
                      </div>
                    )}

                    <div
                      className={`max-w-[88%] rounded-2xl px-4 py-2.5 text-sm shadow-xs sm:max-w-[80%] ${
                        msg.role === 'user'
                          ? 'bg-orange-600 text-white'
                          : 'border border-stone-200 bg-stone-50/70 text-stone-800'
                      }`}
                    >
                      {msg.toolCalls && msg.toolCalls.length > 0 && (
                        <ToolActivityBar toolCalls={msg.toolCalls} />
                      )}

                      <p
                        className={`whitespace-pre-wrap text-[13px] leading-relaxed ${
                          msg.isStreaming ? 'italic text-stone-500' : ''
                        }`}
                      >
                        {msg.text}
                      </p>

                      {msg.error && !msg.isStreaming && (
                        <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800">
                          Note: {msg.error}
                        </div>
                      )}

                      {msg.preview && (
                        <button
                          type="button"
                          onClick={() => setPreview(msg.preview!)}
                          className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                          Review & Confirm Order (₹{msg.preview.total})
                        </button>
                      )}
                    </div>

                    {msg.role === 'user' && (
                      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-stone-200 text-stone-600">
                        <UserIcon className="h-4 w-4" />
                      </div>
                    )}
                  </div>
                ))}
                <div ref={messagesEndRef} />
              </div>

              <div className="flex shrink-0 flex-wrap gap-1.5 border-t border-stone-100 bg-stone-50/50 px-4 py-2">
                {SUGGESTED_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={sending}
                    onClick={() => sendMessage(prompt)}
                    className="rounded-full border border-stone-200 bg-white px-3 py-1 text-[11px] font-medium text-stone-600 transition hover:border-orange-300 hover:bg-orange-50 hover:text-orange-700 disabled:opacity-50"
                  >
                    {prompt}
                  </button>
                ))}
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  sendMessage()
                }}
                className="flex shrink-0 items-center gap-2 border-t border-stone-200 bg-white p-3"
              >
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  disabled={sending}
                  placeholder="Ask Genie to find dishes, check allergies, build a cart, or track orders..."
                  className="flex-1 rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100 disabled:bg-stone-50"
                />
                <button
                  type="submit"
                  disabled={sending || !input.trim()}
                  className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-orange-600 text-white shadow-xs transition hover:bg-orange-700 disabled:bg-stone-300"
                  aria-label="Send message"
                >
                  <Send className="h-4 w-4" />
                </button>
              </form>
            </div>
          )}
        </main>

        {/* Desktop Sidebar: Live Cart & Order Tracking */}
        <aside className="hidden w-80 shrink-0 flex-col gap-4 overflow-y-auto lg:flex xl:w-96">
          <CartPanel
            cart={cart}
            loading={cartLoading}
            busyDishId={busyDishId}
            previewLoading={previewLoading}
            onUpdateQty={handleUpdateQty}
            onRemoveItem={handleRemoveItem}
            onClearCart={handleClearCart}
            onPreviewOrder={handlePreviewOrder}
          />
          <OrderTrackerPanel
            orders={orders}
            loading={ordersLoading}
            busyOrderId={busyOrderId}
            onRefresh={refreshOrders}
            onAdvance={handleAdvanceOrder}
            onCancel={handleCancelOrder}
          />
        </aside>
      </div>

      {/* Mobile Cart & Order Tracking Drawer */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-40 flex justify-end bg-stone-900/40 lg:hidden">
          <div className="flex h-full w-full max-w-sm flex-col gap-4 overflow-y-auto bg-stone-50 p-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-stone-900">Cart & Orders</h2>
              <button
                type="button"
                onClick={() => setMobileDrawerOpen(false)}
                className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-200"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <CartPanel
              cart={cart}
              loading={cartLoading}
              busyDishId={busyDishId}
              previewLoading={previewLoading}
              onUpdateQty={handleUpdateQty}
              onRemoveItem={handleRemoveItem}
              onClearCart={handleClearCart}
              onPreviewOrder={handlePreviewOrder}
            />
            <OrderTrackerPanel
              orders={orders}
              loading={ordersLoading}
              busyOrderId={busyOrderId}
              onRefresh={refreshOrders}
              onAdvance={handleAdvanceOrder}
              onCancel={handleCancelOrder}
            />
          </div>
        </div>
      )}

      {/* Optional Auth Modal when already signed in */}
      {showAuthModal && (
        <AuthModal
          onAuthenticated={handleAuthenticated}
          canClose={true}
          onClose={() => setShowAuthModal(false)}
        />
      )}

      {/* Order Preview Modal */}
      {preview && (
        <OrderPreviewModal
          preview={preview}
          placing={placing}
          error={previewError}
          onConfirm={handleConfirmPlaceOrder}
          onClose={() => {
            setPreview(null)
            setPreviewError(null)
          }}
        />
      )}
    </div>
  )
}
