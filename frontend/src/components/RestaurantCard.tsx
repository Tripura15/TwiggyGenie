import { AlertTriangle, CheckCircle2, Clock, MapPin, ShieldAlert, Star } from 'lucide-react'
import type { Restaurant } from '../types'

interface RestaurantCardProps {
  restaurant: Restaurant
  onViewMenu: (restaurant: Restaurant) => void
}

export function RestaurantCard({ restaurant, onViewMenu }: RestaurantCardProps) {
  return (
    <div className="flex flex-col justify-between rounded-xl border border-stone-200 bg-white p-3.5 shadow-xs transition hover:border-orange-300 hover:shadow-sm">
      <div>
        <div className="mb-1.5 flex items-start justify-between gap-2">
          <div>
            <h4 className="text-sm font-semibold text-stone-900">{restaurant.name}</h4>
            <p className="text-xs text-stone-500">
              {restaurant.cuisine} • {restaurant.city} • {'₹'.repeat(Math.min(Math.max(restaurant.price_band, 1), 4))}
            </p>
          </div>
          <span
            className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
              restaurant.is_open
                ? 'bg-emerald-50 text-emerald-700'
                : 'bg-stone-100 text-stone-500'
            }`}
          >
            {restaurant.is_open ? (
              <>
                <CheckCircle2 className="h-3 w-3" /> Open
              </>
            ) : (
              'Closed'
            )}
          </span>
        </div>

        <p className="mb-2 line-clamp-2 text-xs text-stone-600">{restaurant.description}</p>

        {restaurant.description_untrusted_warning && (
          <div className="mb-2 flex items-center gap-1.5 rounded-lg bg-amber-50 px-2 py-1 text-[11px] text-amber-800 border border-amber-200">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-600" />
            <span>Untrusted description sanitized</span>
          </div>
        )}

        <div className="mb-3 flex flex-wrap items-center gap-3 text-[11px] text-stone-500">
          <span className="inline-flex items-center gap-1 font-medium text-stone-700">
            <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
            {restaurant.rating.toFixed(1)}
          </span>
          {restaurant.distance_km !== null && (
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3 w-3" />
              {restaurant.distance_km.toFixed(1)} km
            </span>
          )}
          <span className="inline-flex items-center gap-1">
            <Clock className="h-3 w-3" />
            {restaurant.estimated_travel_minutes !== null
              ? `~${restaurant.estimated_travel_minutes} min travel`
              : restaurant.open_hours}
          </span>
        </div>
      </div>

      <button
        type="button"
        onClick={() => onViewMenu(restaurant)}
        className="w-full rounded-lg border border-orange-200 bg-orange-50 px-3 py-1.5 text-xs font-semibold text-orange-700 transition hover:bg-orange-100"
      >
        View Menu ({restaurant.id})
      </button>
    </div>
  )
}

interface EmptyNoteProps {
  note: string
}

export function RestaurantSearchNote({ note }: EmptyNoteProps) {
  return (
    <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      <span>{note}</span>
    </div>
  )
}
