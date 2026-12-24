import { useState } from 'react'
import { AlertTriangle, CheckCircle2, Clock, MapPin, ShieldCheck, X } from 'lucide-react'
import type { OrderPreview } from '../types'

interface OrderPreviewModalProps {
  preview: OrderPreview
  placing: boolean
  error: string | null
  onConfirm: (highValueConfirmed: boolean) => void
  onClose: () => void
}

export function OrderPreviewModal({
  preview,
  placing,
  error,
  onConfirm,
  onClose,
}: OrderPreviewModalProps) {
  const [highValueChecked, setHighValueChecked] = useState(false)

  const canPlace = !placing && (!preview.requires_high_value_confirm || highValueChecked)

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4 backdrop-blur-xs">
      <div className="relative w-full max-w-md rounded-2xl border border-stone-200 bg-white p-6 shadow-2xl">
        <button
          type="button"
          onClick={onClose}
          disabled={placing}
          className="absolute right-4 top-4 rounded-lg p-1.5 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
          aria-label="Close preview"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="mb-4 flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-100 text-orange-600">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-stone-900">Confirm Your Order</h3>
            <p className="text-xs text-stone-500">{preview.restaurant_name}</p>
          </div>
        </div>

        <div className="mb-3 space-y-1.5 rounded-xl bg-stone-50 p-3 text-xs text-stone-700">
          <div className="flex items-start gap-2">
            <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-orange-500" />
            <span>{preview.delivery_address}</span>
          </div>
          <div className="flex items-center gap-2">
            <Clock className="h-3.5 w-3.5 shrink-0 text-orange-500" />
            <span>
              ETA ~<strong>{preview.eta_minutes} min</strong> ({preview.prep_minutes}m prep +{' '}
              {preview.travel_minutes}m travel +{' '}
              {Math.max(0, preview.eta_minutes - preview.prep_minutes - preview.travel_minutes)}m
              {' '}handoff, {preview.distance_km.toFixed(1)} km)
            </span>
          </div>
        </div>

        <div className="mb-3 max-h-40 space-y-1.5 overflow-y-auto pr-1">
          {preview.items.map((item) => (
            <div key={item.dish_id} className="flex justify-between text-xs text-stone-700">
              <span>
                {item.quantity}× {item.dish_name}
              </span>
              <span className="font-medium">₹{item.line_total}</span>
            </div>
          ))}
        </div>

        <div className="mb-3 space-y-1 border-t border-stone-100 pt-2.5 text-xs">
          <div className="flex justify-between text-stone-600">
            <span>Subtotal</span>
            <span>₹{preview.subtotal}</span>
          </div>
          <div className="flex justify-between text-stone-600">
            <span>Delivery fee</span>
            <span>{preview.delivery_fee === 0 ? 'FREE' : `₹${preview.delivery_fee}`}</span>
          </div>
          <div className="flex justify-between border-t border-stone-100 pt-2 text-sm font-bold text-stone-900">
            <span>Total</span>
            <span>₹{preview.total}</span>
          </div>
        </div>

        <p className="mb-3 rounded-lg bg-stone-50 px-2.5 py-1.5 font-mono text-[10px] text-stone-500">
          Confirmation ID: {preview.confirmation_id}
        </p>

        {preview.requires_high_value_confirm && (
          <div className="mb-3 rounded-xl border border-amber-300 bg-amber-50 p-3">
            <div className="mb-2 flex items-start gap-2 text-xs text-amber-900">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <span>
                <strong>High-value order:</strong> Total ₹{preview.total} exceeds ₹
                {preview.high_value_threshold}. Additional explicit confirmation is required.
              </span>
            </div>
            <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-amber-950">
              <input
                type="checkbox"
                checked={highValueChecked}
                onChange={(e) => setHighValueChecked(e.target.checked)}
                className="h-4 w-4 rounded border-amber-400 accent-orange-600"
              />
              Yes, I confirm placing this order for ₹{preview.total}.
            </label>
          </div>
        )}

        {error && (
          <div className="mb-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <div className="flex gap-2">
          <button
            type="button"
            disabled={placing}
            onClick={onClose}
            className="flex-1 rounded-xl border border-stone-200 px-4 py-2.5 text-xs font-semibold text-stone-700 transition hover:bg-stone-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={!canPlace}
            onClick={() => onConfirm(highValueChecked)}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-stone-300"
          >
            <CheckCircle2 className="h-4 w-4" />
            {placing ? 'Placing...' : `Place Order (₹${preview.total})`}
          </button>
        </div>
      </div>
    </div>
  )
}
