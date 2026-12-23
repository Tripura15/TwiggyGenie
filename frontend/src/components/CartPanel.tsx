import { AlertTriangle, CheckCircle2, Clock, Minus, Plus, ShoppingBag, Trash2 } from 'lucide-react'
import type { Cart } from '../types'

interface CartPanelProps {
  cart: Cart | null
  loading: boolean
  busyDishId: string | null
  previewLoading: boolean
  onUpdateQty: (dishId: string, quantity: number) => void
  onRemoveItem: (dishId: string) => void
  onClearCart: () => void
  onPreviewOrder: () => void
}

export function CartPanel({
  cart,
  loading,
  busyDishId,
  previewLoading,
  onUpdateQty,
  onRemoveItem,
  onClearCart,
  onPreviewOrder,
}: CartPanelProps) {
  const isEmpty = !cart || cart.items.length === 0

  return (
    <div className="flex flex-col rounded-2xl border border-stone-200 bg-white shadow-xs">
      <div className="flex items-center justify-between border-b border-stone-100 px-4 py-3">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-orange-600" />
          <h3 className="text-sm font-bold text-stone-900">Your Cart</h3>
          {cart && cart.items.length > 0 && (
            <span className="rounded-full bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-700">
              {cart.items.reduce((acc, i) => acc + i.quantity, 0)}
            </span>
          )}
        </div>
        {!isEmpty && (
          <button
            type="button"
            onClick={onClearCart}
            className="text-[11px] font-medium text-stone-400 hover:text-red-600"
          >
            Clear
          </button>
        )}
      </div>

      <div className="flex-1 p-4">
        {loading ? (
          <div className="space-y-2 py-4">
            <div className="h-12 animate-pulse rounded-xl bg-stone-100" />
            <div className="h-12 animate-pulse rounded-xl bg-stone-100" />
          </div>
        ) : isEmpty ? (
          <div className="py-8 text-center">
            <ShoppingBag className="mx-auto mb-2 h-8 w-8 text-stone-300" />
            <p className="text-xs font-medium text-stone-500">Your cart is empty</p>
            <p className="mt-1 text-[11px] text-stone-400">
              Ask Genie or browse a restaurant menu to add dishes.
            </p>
          </div>
        ) : (
          <>
            {cart.restaurant_name && (
              <div className="mb-3 flex items-center justify-between rounded-xl bg-stone-50 px-3 py-2 text-xs">
                <span className="font-semibold text-stone-800">{cart.restaurant_name}</span>
                {cart.estimated_eta_minutes !== null && (
                  <span className="inline-flex items-center gap-1 text-stone-500">
                    <Clock className="h-3 w-3" /> {cart.estimated_eta_minutes} min
                  </span>
                )}
              </div>
            )}

            <div className="space-y-2.5">
              {cart.items.map((item) => {
                const busy = busyDishId === item.dish_id
                return (
                  <div
                    key={item.dish_id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-stone-100 bg-stone-50/60 p-2.5"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-semibold text-stone-800">{item.dish_name}</p>
                      <p className="text-[11px] text-stone-500">
                        ₹{item.unit_price} × {item.quantity} ={' '}
                        <span className="font-semibold text-stone-800">₹{item.line_total}</span>
                      </p>
                    </div>

                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                        className="flex h-6 w-6 items-center justify-center rounded-md border border-stone-200 bg-white text-stone-600 hover:bg-stone-100 disabled:opacity-50"
                        aria-label={`Decrease ${item.dish_name}`}
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="w-5 text-center text-xs font-semibold text-stone-800">
                        {item.quantity}
                      </span>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                        className="flex h-6 w-6 items-center justify-center rounded-md border border-stone-200 bg-white text-stone-600 hover:bg-stone-100 disabled:opacity-50"
                        aria-label={`Increase ${item.dish_name}`}
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onRemoveItem(item.dish_id)}
                        className="ml-0.5 rounded-md p-1 text-stone-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                        aria-label={`Remove ${item.dish_name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>

            {cart.warnings.length > 0 && (
              <div className="mt-3 space-y-1.5">
                {cart.warnings.map((w, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-2.5 py-2 text-[11px] text-amber-800"
                  >
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="mt-4 space-y-1.5 border-t border-stone-100 pt-3 text-xs">
              <div className="flex justify-between text-stone-600">
                <span>Subtotal</span>
                <span>₹{cart.subtotal}</span>
              </div>
              <div className="flex justify-between text-stone-600">
                <span>Delivery fee</span>
                <span>{cart.delivery_fee === 0 ? 'FREE' : `₹${cart.delivery_fee}`}</span>
              </div>
              <div className="flex justify-between border-t border-stone-100 pt-2 text-sm font-bold text-stone-900">
                <span>Total</span>
                <span>₹{cart.total}</span>
              </div>
            </div>

            <button
              type="button"
              disabled={previewLoading}
              onClick={onPreviewOrder}
              className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl bg-orange-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-orange-700 disabled:opacity-60"
            >
              <CheckCircle2 className="h-4 w-4" />
              {previewLoading ? 'Generating Preview...' : 'Preview Order'}
            </button>
          </>
        )}
      </div>
    </div>
  )
}
