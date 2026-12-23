export type DietType = 'veg' | 'jain' | 'egg' | 'nonveg'

export interface UserProfile {
  id: string
  email: string | null
  name: string
  diet: DietType | string
  allergens: string[]
  city: string
  budget: number | null
  default_address: string | null
  lat: number | null
  lng: number | null
  is_eval_user: boolean
  created_at: string
}

export interface AuthResponse {
  token: string
  user: UserProfile
}

export interface Restaurant {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  description_untrusted_warning: boolean
  lat: number
  lng: number
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
  distance_km: number | null
  estimated_travel_minutes: number | null
}

export interface RestaurantSearchResponse {
  total: number
  items: Restaurant[]
  note: string | null
}

export interface Dish {
  id: string
  restaurant_id: string
  restaurant_name: string | null
  restaurant_city: string | null
  restaurant_is_open: boolean | null
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg' | string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  prep_minutes: number
  rating: number
  eta_minutes: number | null
  distance_km: number | null
}

export interface MenuResponse {
  restaurant: Restaurant
  dishes: Dish[]
  total_dishes: number
}

export interface CartItem {
  dish_id: string
  dish_name: string
  veg_type: string
  jain_friendly: boolean
  allergens: string[]
  quantity: number
  unit_price: number
  line_total: number
  prep_minutes: number
}

export interface Cart {
  cart_id: string
  user_id: string
  restaurant_id: string | null
  restaurant_name: string | null
  restaurant_is_open: boolean | null
  items: CartItem[]
  subtotal: number
  delivery_fee: number
  total: number
  estimated_eta_minutes: number | null
  warnings: string[]
}

export interface OrderPreview {
  confirmation_id: string
  restaurant_id: string
  restaurant_name: string
  delivery_address: string
  items: CartItem[]
  subtotal: number
  delivery_fee: number
  total: number
  distance_km: number
  prep_minutes: number
  travel_minutes: number
  eta_minutes: number
  requires_high_value_confirm: boolean
  high_value_threshold: number
  expires_at: string
  message: string
}

export interface OrderItem {
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  line_total: number
}

export interface OrderStatusEvent {
  status: string
  note: string | null
  created_at: string
}

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'CANCELLED'

export interface Order {
  id: string
  user_id: string
  restaurant_id: string
  restaurant_name: string
  confirmation_id: string
  status: OrderStatus | string
  delivery_address: string
  subtotal: number
  delivery_fee: number
  total: number
  eta_minutes: number
  cancelled_reason: string | null
  created_at: string
  updated_at: string
  items: OrderItem[]
  status_events: OrderStatusEvent[]
}

export interface ToolCallRecord {
  name: string
  arguments: Record<string, unknown>
  result?: Record<string, unknown>
  is_error: boolean
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  createdAt: string
  toolCalls?: ToolCallRecord[]
  restaurants?: Restaurant[]
  menu?: MenuResponse
  preview?: OrderPreview
  order?: Order
  error?: string | null
  isStreaming?: boolean
}
