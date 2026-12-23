import { useState } from 'react'
import { AlertTriangle, Clock, MapPin, ShieldAlert, Star, UtensilsCrossed } from 'lucide-react'
import type { Restaurant } from '../types'
import { getRestaurantImage } from '../utils/foodImages'

interface RestaurantCardProps {
  restaurant: Restaurant
  onViewMenu: (restaurant: Restaurant) => void
}

export function RestaurantCard({ restaurant, onViewMenu }: RestaurantCardProps) {
  const [imgFailed, setImgFailed] = useState(false)
  const imageUrl = getRestaurantImage(restaurant.cuisine, restaurant.id)

  return (
    <div className="group flex flex-col overflow-hidden rounded-2xl border border-stone-200/90 bg-white shadow-xs transition duration-200 hover:-translate-y-0.5 hover:border-orange-300 hover:shadow-md">
      {/* Hero image */}
      <div className="relative aspect-[16/10] w-full overflow-hidden bg-gradient-to-br from-orange-100 to-amber-50">
        {!imgFailed ? (
          <img
            src={imageUrl}
            alt={`${restaurant.name} — ${restaurant.cuisine}`}
            loading="lazy"
            onError={() => setImgFailed(true)}
            className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-orange-400">
            <UtensilsCrossed className="h-10 w-10" />
          </div>
        )}
        <div className="absolute inset-0 bg-gradient-to-t from-black/55 via-black/10 to-transparent" />

        {/* Status badge */}
        <span
          className={`absolute left-2.5 top-2.5 rounded-full px-2 py-0.5 text-[10px] font-semibold shadow-xs ${
            restaurant.is_open
              ? 'bg-emerald-500 text-white'
              : 'bg-stone-800/85 text-stone-200'
          }`}
        >
          {restaurant.is_open ? 'OPEN NOW' : 'CLOSED'}
        </span>

        {/* Rating pill */}
        <span className="absolute right-2.5 top-2.5 inline-flex items-center gap-1 rounded-full bg-white/95 px-2 py-0.5 text-[11px] font-bold text-stone-900 shadow-xs">
          <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
          {restaurant.rating.toFixed(1)}
        </span>

        {/* ETA pill */}
        <div className="absolute bottom-2 left-2.5 right-2.5 flex items-center justify-between text-[11px] font-medium text-white">
          <span className="inline-flex items-center gap-1 rounded-full bg-black/45 px-2 py-0.5 backdrop-blur-xs">
            <Clock className="h-3 w-3" />
            {restaurant.estimated_travel_minutes !== null
              ? `~${restaurant.estimated_travel_minutes + 15}–${restaurant.estimated_travel_minutes + 25} min`
              : restaurant.open_hours}
          </span>
          {restaurant.distance_km !== null && (
            <span className="inline-flex items-center gap-1 rounded-full bg-black/45 px-2 py-0.5 backdrop-blur-xs">
              <MapPin className="h-3 w-3" />
              {restaurant.distance_km.toFixed(1)} km
            </span>
          )}
        </div>
      </div>

      {/* Content */}
      <div className="flex flex-1 flex-col justify-between p-3.5">
        <div>
          <div className="mb-0.5 flex items-start justify-between gap-2">
            <h4 className="truncate text-sm font-bold text-stone-900">{restaurant.name}</h4>
            <span className="shrink-0 text-[11px] font-semibold text-stone-500">
              {'₹'.repeat(Math.min(Math.max(restaurant.price_band, 1), 4))}
            </span>
          </div>
          <p className="mb-1.5 text-xs font-medium text-orange-600">
            {restaurant.cuisine} <span className="text-stone-300">•</span>{' '}
            <span className="text-stone-500">{restaurant.city}</span>
          </p>
          <p className="mb-2.5 line-clamp-2 text-[11px] leading-relaxed text-stone-500">
            {restaurant.description}
          </p>

          {restaurant.description_untrusted_warning && (
            <div className="mb-2.5 flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2 py-1 text-[10px] font-medium text-amber-800">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-600" />
              <span>Untrusted description sanitized</span>
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={() => onViewMenu(restaurant)}
          className="w-full rounded-xl bg-orange-600 px-3 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-orange-700"
        >
          View Menu
        </button>
      </div>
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
