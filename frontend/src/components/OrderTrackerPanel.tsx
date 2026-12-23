import { CheckCircle2, FastForward, Package, RefreshCw, XCircle } from 'lucide-react'
import type { Order } from '../types'

const LIFECYCLE = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const

interface OrderTrackerPanelProps {
  orders: Order[]
  loading: boolean
  busyOrderId: string | null
  onRefresh: () => void
  onAdvance: (orderId: string) => void
  onCancel: (orderId: string) => void
}

export function OrderTrackerPanel({
  orders,
  loading,
  busyOrderId,
  onRefresh,
  onAdvance,
  onCancel,
}: OrderTrackerPanelProps) {
  return (
    <div className="rounded-2xl border border-stone-200 bg-white shadow-xs">
      <div className="flex items-center justify-between border-b border-stone-100 px-4 py-3">
        <div className="flex items-center gap-2">
          <Package className="h-4 w-4 text-orange-600" />
          <h3 className="text-sm font-bold text-stone-900">Order Tracking</h3>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-stone-500 hover:bg-stone-100 hover:text-stone-800"
          aria-label="Refresh orders"
        >
          <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="p-4">
        {loading && orders.length === 0 ? (
          <div className="h-20 animate-pulse rounded-xl bg-stone-100" />
        ) : orders.length === 0 ? (
          <p className="py-4 text-center text-xs text-stone-400">
            No orders placed yet. Confirmed orders appear here with live status updates.
          </p>
        ) : (
          <div className="space-y-3">
            {orders.slice(0, 5).map((order) => {
              const isCancelled = order.status === 'CANCELLED'
              const isDelivered = order.status === 'DELIVERED'
              const canCancel = order.status === 'PLACED' || order.status === 'ACCEPTED'
              const stepIdx = LIFECYCLE.indexOf(order.status as (typeof LIFECYCLE)[number])
              const busy = busyOrderId === order.id

              return (
                <div key={order.id} className="rounded-xl border border-stone-200 bg-stone-50/50 p-3">
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-bold text-stone-900">
                        {order.restaurant_name}
                      </p>
                      <p className="font-mono text-[10px] text-stone-400">
                        {order.id.slice(0, 8)} • ₹{order.total} • ~{order.eta_minutes}m ETA
                      </p>
                    </div>
                    <span
                      className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        isCancelled
                          ? 'bg-red-50 text-red-700'
                          : isDelivered
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-orange-100 text-orange-700'
                      }`}
                    >
                      {isCancelled ? (
                        <XCircle className="h-3 w-3" />
                      ) : isDelivered ? (
                        <CheckCircle2 className="h-3 w-3" />
                      ) : null}
                      {order.status.replace(/_/g, ' ')}
                    </span>
                  </div>

                  {!isCancelled && (
                    <div className="mb-2.5 flex items-center gap-1">
                      {LIFECYCLE.map((step, i) => (
                        <div
                          key={step}
                          title={step.replace(/_/g, ' ')}
                          className={`h-1.5 flex-1 rounded-full transition ${
                            i <= stepIdx ? 'bg-orange-500' : 'bg-stone-200'
                          }`}
                        />
                      ))}
                    </div>
                  )}

                  {isCancelled && order.cancelled_reason && (
                    <p className="mb-2 text-[11px] text-red-600">{order.cancelled_reason}</p>
                  )}

                  {!isCancelled && !isDelivered && (
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onAdvance(order.id)}
                        className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-orange-200 bg-white px-2 py-1 text-[11px] font-medium text-orange-700 hover:bg-orange-50 disabled:opacity-50"
                      >
                        <FastForward className="h-3 w-3" /> Advance Status
                      </button>
                      {canCancel && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => onCancel(order.id)}
                          className="inline-flex items-center justify-center gap-1 rounded-lg border border-stone-200 bg-white px-2 py-1 text-[11px] font-medium text-stone-600 hover:border-red-200 hover:bg-red-50 hover:text-red-700 disabled:opacity-50"
                        >
                          Cancel
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
