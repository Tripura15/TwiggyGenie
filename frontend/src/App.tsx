import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Bot,
  LogOut,
  MapPin,
  Search,
  Send,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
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

const SUGGESTED_PROMPTS = [
  'Order something spicy under ₹300, no peanuts, vegetarian',
  'Show me open South Indian restaurants in Bengaluru',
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

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)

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

  const [browseQuery, setBrowseQuery] = useState('')
  const [browsing, setBrowsing] = useState(false)
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false)

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [messages, scrollToBottom])

  // Check backend health & restore auth session on load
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
    setMessages([
      {
        id: makeId(),
        role: 'assistant',
        text: `Hi ${user.name}! I'm Twiggy Genie. I'm ready to help you discover safe ${user.diet.toUpperCase()} dishes in ${user.city}${user.allergens.length ? ` (blocking: ${user.allergens.join(', ')})` : ''}. Ask me anything or search restaurants above.`,
        createdAt: new Date().toISOString(),
      },
    ])
  }, [user, refreshCart, refreshOrders])

  const handleAuthenticated = (profile: UserProfile) => {
    setUser(profile)
    setShowAuthModal(false)
    setSessionId(null)
    setBannerError(null)
  }

  const handleSignOut = () => {
    abortRef.current?.abort()
    setStoredToken(null)
    setUser(null)
    setCart(null)
    setOrders([])
    setMessages([])
    setSessionId(null)
    setPreview(null)
  }

  const handleBrowseSearch = async (e?: React.FormEvent) => {
    e?.preventDefault()
    if (!user) {
      setShowAuthModal(true)
      return
    }
    setBannerError(null)
    setBrowsing(true)
    try {
      const query = browseQuery.trim()
      const res = await apiClient.searchRestaurants({
        city: query ? undefined : user.city,
        is_open: true,
        q: query || undefined,
        limit: 8,
      })
      setMessages((prev) => [
        ...prev,
        {
          id: makeId(),
          role: 'assistant',
          text:
            res.note ||
            (res.total > 0
              ? `Found ${res.total} open restaurant${res.total === 1 ? '' : 's'}${query ? ` matching "${query}"` : ` in ${user.city}`}.`
              : `No open restaurants found${query ? ` matching "${query}"` : ` in ${user.city}`}.`),
          createdAt: new Date().toISOString(),
          restaurants: res.items,
          toolCalls: [{ name: 'search_restaurants', arguments: { q: query || undefined, city: user.city }, is_error: false }],
        },
      ])
    } catch (err) {
      setBannerError(extractApiError(err))
    } finally {
      setBrowsing(false)
    }
  }

  const handleViewMenu = async (restaurant: Restaurant) => {
    if (!user) return
    setBannerError(null)
    try {
      const menu: MenuResponse = await apiClient.getMenu(restaurant.id, {
        diet: user.diet,
        exclude_allergens: user.allergens.join(',') || undefined,
      })
      setMessages((prev) => [
        ...prev,
        {
          id: makeId(),
          role: 'assistant',
          text: `Menu for ${menu.restaurant.name} (${menu.total_dishes} dishes matching your ${user.diet} profile${user.allergens.length ? `, excluding ${user.allergens.join(', ')}` : ''}).`,
          createdAt: new Date().toISOString(),
          menu,
          toolCalls: [{ name: 'get_menu', arguments: { restaurant_id: restaurant.id }, is_error: false }],
        },
      ])
    } catch (err) {
      setBannerError(extractApiError(err))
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
      // Offer quick switch if cart has another restaurant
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

  return (
    <div className="flex h-screen flex-col bg-stone-50 text-stone-900">
      {/* Top Navbar */}
      <header className="z-20 flex shrink-0 items-center justify-between border-b border-stone-200 bg-white px-4 py-3 shadow-xs lg:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-orange-500 to-amber-500 text-white shadow-xs">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-bold leading-tight text-stone-900">Twiggy Genie</h1>
            <p className="text-[11px] text-stone-500">Order food from any AI assistant</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {!online && (
            <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-700 border border-red-200">
              <WifiOff className="h-3.5 w-3.5" /> Offline
            </span>
          )}

          {user ? (
            <>
              <div className="hidden items-center gap-2 rounded-full border border-stone-200 bg-stone-50 px-3 py-1 text-xs sm:flex">
                <MapPin className="h-3.5 w-3.5 text-orange-500" />
                <span className="font-medium text-stone-800">{user.city}</span>
                <span className="text-stone-300">|</span>
                <span className="font-semibold uppercase text-emerald-700">{user.diet}</span>
                {user.allergens.length > 0 && (
                  <>
                    <span className="text-stone-300">|</span>
                    <span className="text-rose-600">No {user.allergens.join(', ')}</span>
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
      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-4 overflow-hidden p-4">
        {/* Chat & Discovery Column */}
        <main className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-xs">
          {/* Quick Restaurant Browse Bar */}
          <form
            onSubmit={handleBrowseSearch}
            className="flex shrink-0 items-center gap-2 border-b border-stone-100 bg-stone-50/70 px-4 py-2.5"
          >
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-stone-400" />
              <input
                type="text"
                value={browseQuery}
                onChange={(e) => setBrowseQuery(e.target.value)}
                placeholder={`Browse open restaurants${user ? ` in ${user.city}` : ''} (or leave empty for all)...`}
                className="w-full rounded-xl border border-stone-200 bg-white py-1.5 pl-9 pr-3 text-xs focus:border-orange-400 focus:outline-none focus:ring-2 focus:ring-orange-100"
              />
            </div>
            <button
              type="submit"
              disabled={browsing}
              className="shrink-0 rounded-xl border border-orange-200 bg-orange-50 px-3 py-1.5 text-xs font-semibold text-orange-700 hover:bg-orange-100 disabled:opacity-60"
            >
              {browsing ? 'Searching...' : 'Browse'}
            </button>
          </form>

          {/* Messages Area */}
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center py-12 text-center">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-100 text-orange-600">
                  <Bot className="h-6 w-6" />
                </div>
                <h2 className="text-base font-bold text-stone-900">What are you craving today?</h2>
                <p className="mt-1 max-w-sm text-xs text-stone-500">
                  Chat naturally with Twiggy Genie or browse open restaurants. Every order is checked against your diet, allergens, and confirmation rules.
                </p>
              </div>
            )}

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

                  <p className={`whitespace-pre-wrap text-[13px] leading-relaxed ${msg.isStreaming ? 'italic text-stone-500' : ''}`}>
                    {msg.text}
                  </p>

                  {msg.error && !msg.isStreaming && (
                    <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800">
                      Note: {msg.error}
                    </div>
                  )}

                  {msg.restaurants && msg.restaurants.length > 0 && (
                    <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                      {msg.restaurants.map((r) => (
                        <RestaurantCard key={r.id} restaurant={r} onViewMenu={handleViewMenu} />
                      ))}
                    </div>
                  )}

                  {msg.restaurants && msg.restaurants.length === 0 && (
                    <div className="mt-2">
                      <RestaurantSearchNote note="No restaurants matched. Try clearing your filter or searching another city." />
                    </div>
                  )}

                  {msg.menu && (
                    <div className="mt-3 space-y-2">
                      <div className="flex items-center justify-between text-xs text-stone-500">
                        <span className="font-semibold text-stone-800">{msg.menu.restaurant.name}</span>
                        <span>{msg.menu.total_dishes} safe items</span>
                      </div>
                      <div className="grid grid-cols-1 gap-2">
                        {msg.menu.dishes.slice(0, 12).map((dish) => (
                          <DishCard
                            key={dish.id}
                            dish={dish}
                            adding={busyDishId === dish.id}
                            disabled={!msg.menu?.restaurant.is_open}
                            onAdd={handleAddDish}
                          />
                        ))}
                      </div>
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

          {/* Suggested Prompts */}
          <div className="flex shrink-0 gap-1.5 overflow-x-auto border-t border-stone-100 bg-stone-50/50 px-4 py-2">
            {SUGGESTED_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                disabled={sending}
                onClick={() => sendMessage(prompt)}
                className="shrink-0 rounded-full border border-stone-200 bg-white px-3 py-1 text-[11px] font-medium text-stone-600 transition hover:border-orange-300 hover:bg-orange-50 hover:text-orange-700 disabled:opacity-50"
              >
                {prompt}
              </button>
            ))}
          </div>

          {/* Chat Input */}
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

      {/* Auth Modal on first visit or manual open */}
      {authChecked && (!user || showAuthModal) && (
        <AuthModal
          onAuthenticated={handleAuthenticated}
          canClose={Boolean(user)}
          onClose={() => setShowAuthModal(false)}
        />
      )}

      {/* Order Preview & Explicit Confirmation Modal */}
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
