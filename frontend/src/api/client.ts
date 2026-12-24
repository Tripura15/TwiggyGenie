import axios, { AxiosError } from 'axios'
import type {
  AuthResponse,
  Cart,
  Dish,
  MenuResponse,
  Order,
  OrderPreview,
  RestaurantSearchResponse,
  ToolCallRecord,
  UserProfile,
} from '../types'

export const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, '') ||
  'http://localhost:8000'

const TOKEN_STORAGE_KEY = 'twiggy_genie_auth_token'

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token)
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY)
    }
  } catch {
    // ignore storage errors in restricted contexts
  }
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 65000,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  const token = getStoredToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export function extractApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axErr = error as AxiosError<{ detail?: string | { message?: string; code?: string } }>
    if (!axErr.response) {
      const isTimeout =
        axErr.code === 'ECONNABORTED' ||
        axErr.code === 'ETIMEDOUT' ||
        axErr.message?.toLowerCase().includes('timeout')
      if (isTimeout) {
        return 'The server took too long to respond (it may still be waking up on Render\'s free tier). Please wait a moment and try again.'
      }
      return 'Unable to reach the Twiggy Genie server. Check that FastAPI is running on ' + API_BASE_URL
    }
    const detail = axErr.response.data?.detail
    if (typeof detail === 'string') return detail
    if (detail && typeof detail === 'object' && detail.message) return detail.message
    return axErr.message || `Request failed (${axErr.response.status})`
  }
  if (error instanceof Error) return error.message
  return 'An unexpected error occurred.'
}

export const apiClient = {
  async health(): Promise<{ status: string }> {
    const { data } = await api.get<{ status: string }>('/api/health')
    return data
  },

  async signup(payload: {
    email: string
    password: string
    name: string
    diet: string
    allergens: string[]
    city: string
    budget?: number | null
    default_address?: string | null
  }): Promise<AuthResponse> {
    const { data } = await api.post<AuthResponse>('/api/auth/signup', payload)
    setStoredToken(data.token)
    return data
  },

  async login(payload: { email: string; password: string }): Promise<AuthResponse> {
    const { data } = await api.post<AuthResponse>('/api/auth/login', payload)
    setStoredToken(data.token)
    return data
  },

  async createGuestSession(payload: {
    diet: string
    allergens: string[]
    city: string
    budget?: number | null
  }): Promise<AuthResponse> {
    const { data: tokData } = await api.post<{ token: string }>('/api/eval/token', payload)
    setStoredToken(tokData.token)
    const { data: user } = await api.get<UserProfile>('/api/auth/me')
    return { token: tokData.token, user }
  },

  async getMe(): Promise<UserProfile> {
    const { data } = await api.get<UserProfile>('/api/auth/me')
    return data
  },

  async updateMe(payload: Partial<Pick<UserProfile, 'name' | 'diet' | 'allergens' | 'city' | 'budget' | 'default_address'>>): Promise<UserProfile> {
    const { data } = await api.patch<UserProfile>('/api/auth/me', payload)
    return data
  },

  async searchRestaurants(params: {
    city?: string
    cuisine?: string
    min_rating?: number
    is_open?: boolean
    q?: string
    limit?: number
  }): Promise<RestaurantSearchResponse> {
    const { data } = await api.get<RestaurantSearchResponse>('/api/restaurants', { params })
    return data
  },

  async getMenu(restaurantId: string, params?: { diet?: string; exclude_allergens?: string }): Promise<MenuResponse> {
    const { data } = await api.get<MenuResponse>(`/api/restaurants/${restaurantId}/menu`, { params })
    return data
  },

  async searchDishes(params: {
    city?: string
    cuisine?: string
    q?: string
    diet?: string
    exclude_allergens?: string
    is_open?: boolean
    limit?: number
  }): Promise<{ total: number; items: Dish[] }> {
    const { data } = await api.get<{ total: number; items: Dish[] }>('/api/dishes', { params })
    return data
  },

  async getCart(): Promise<Cart> {
    const { data } = await api.get<Cart>('/api/cart')
    return data
  },

  async addToCart(dishId: string, quantity = 1, replaceCart = false): Promise<Cart> {
    const { data } = await api.post<Cart>('/api/cart/items', {
      dish_id: dishId,
      quantity,
      replace_cart: replaceCart,
    })
    return data
  },

  async updateCartItem(dishId: string, quantity: number): Promise<Cart> {
    const { data } = await api.patch<Cart>(`/api/cart/items/${dishId}`, { quantity })
    return data
  },

  async removeCartItem(dishId: string): Promise<Cart> {
    const { data } = await api.delete<Cart>(`/api/cart/items/${dishId}`)
    return data
  },

  async clearCart(): Promise<Cart> {
    const { data } = await api.delete<Cart>('/api/cart')
    return data
  },

  async previewOrder(payload?: { delivery_address?: string }): Promise<OrderPreview> {
    const { data } = await api.post<OrderPreview>('/api/orders/preview', payload ?? {})
    return data
  },

  async placeOrder(payload: { confirmation_id: string; high_value_confirmed: boolean }): Promise<Order> {
    const { data } = await api.post<Order>('/api/orders', payload)
    return data
  },

  async listOrders(): Promise<Order[]> {
    const { data } = await api.get<Order[]>('/api/orders')
    return data
  },

  async trackOrder(orderId: string): Promise<Order> {
    const { data } = await api.get<Order>(`/api/orders/${orderId}`)
    return data
  },

  async advanceOrder(orderId: string): Promise<Order> {
    const { data } = await api.post<Order>(`/api/orders/${orderId}/advance`)
    return data
  },

  async cancelOrder(orderId: string, reason?: string): Promise<Order> {
    const { data } = await api.post<Order>(`/api/orders/${orderId}/cancel`, reason ? { reason } : {})
    return data
  },
}

export interface StreamCallbacks {
  onStatus?: (status: string) => void
  onToolCall?: (tool: ToolCallRecord) => void
  onFinal?: (payload: {
    session_id: string
    reply: string
    awaiting_confirmation: boolean
    requires_high_value_confirm: boolean
    preview: OrderPreview | null
    order: Order | null
    model: string
    error: string | null
  }) => void
  onError?: (message: string) => void
}

/** Connect to the FastAPI SSE endpoint POST /api/chat/stream with Bearer auth. */
export async function streamChatTurn(
  payload: {
    message: string
    session_id?: string | null
    explicit_confirm?: boolean
    explicit_high_value_confirm?: boolean
  },
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const token = getStoredToken()
  if (!token) {
    callbacks.onError?.('Please sign in or start a guest session first.')
    return
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(payload),
      signal,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') return
    callbacks.onError?.('Network disconnected: unable to reach the Genie chat stream.')
    return
  }

  if (!response.ok || !response.body) {
    const text = await response.text().catch(() => '')
    callbacks.onError?.(text || `Chat stream failed (${response.status}).`)
    return
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const processBlock = (block: string) => {
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }
    if (dataLines.length === 0) return
    const rawData = dataLines.join('\n')
    try {
      const parsed = JSON.parse(rawData)
      if (eventName === 'status') {
        callbacks.onStatus?.(parsed.status || 'thinking')
      } else if (eventName === 'tool_call') {
        callbacks.onToolCall?.({
          name: parsed.name,
          arguments: parsed.arguments || {},
          is_error: Boolean(parsed.is_error),
        })
      } else if (eventName === 'final') {
        callbacks.onFinal?.(parsed)
      } else if (eventName === 'error') {
        callbacks.onError?.(parsed.detail || 'Stream error.')
      }
    } catch {
      callbacks.onError?.('Malformed event received from server.')
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split(/\r?\n\r?\n/)
    buffer = parts.pop() || ''
    for (const part of parts) {
      if (part.trim()) processBlock(part)
    }
  }
  if (buffer.trim()) {
    processBlock(buffer)
  }
}
