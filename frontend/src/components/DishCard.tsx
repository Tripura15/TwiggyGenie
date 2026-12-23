import { useState } from 'react'
import { Clock, Flame, Plus, Star, Utensils } from 'lucide-react'
import type { Dish } from '../types'
import { getDishImage } from '../utils/foodImages'

interface DishCardProps {
  dish: Dish
  cuisineHint?: string | null
  adding?: boolean
  disabled?: boolean
  onAdd: (dish: Dish) => void
}

export function DishCard({ dish, cuisineHint, adding = false, disabled = false, onAdd }: DishCardProps) {
  const [imgFailed, setImgFailed] = useState(false)
  const imageUrl = getDishImage(dish.name, cuisineHint, dish.id)

  const vegDot =
    dish.veg_type === 'veg'
      ? 'bg-emerald-600'
      : dish.veg_type === 'egg'
        ? 'bg-amber-500'
        : 'bg-red-600'

  const vegBorder =
    dish.veg_type === 'veg'
      ? 'border-emerald-600'
      : dish.veg_type === 'egg'
        ? 'border-amber-500'
        : 'border-red-600'

  const vegLabel =
    dish.veg_type === 'veg' ? 'Veg' : dish.veg_type === 'egg' ? 'Egg' : 'Non-Veg'

  return (
    <div className="flex gap-3 rounded-2xl border border-stone-200/90 bg-white p-3 shadow-xs transition hover:border-orange-300 hover:shadow-sm">
      {/* Food image */}
      <div className="relative h-24 w-24 shrink-0 overflow-hidden rounded-xl bg-gradient-to-br from-orange-50 to-amber-50">
        {!imgFailed ? (
          <img
            src={imageUrl}
            alt={dish.name}
            loading="lazy"
            onError={() => setImgFailed(true)}
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-orange-300">
            <Utensils className="h-7 w-7" />
          </div>
        )}
        {dish.jain_friendly && (
          <span className="absolute left-1.5 top-1.5 rounded-full bg-emerald-600 px-1.5 py-0.5 text-[9px] font-bold text-white shadow-xs">
            JAIN
          </span>
        )}
      </div>

      {/* Details */}
      <div className="flex min-w-0 flex-1 flex-col justify-between">
        <div>
          <div className="mb-1 flex items-center gap-1.5">
            <span
              title={vegLabel}
              className={`inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-xs border ${vegBorder}`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${vegDot}`} />
            </span>
            <h4 className="truncate text-sm font-bold text-stone-900">{dish.name}</h4>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] text-stone-500">
            <span className="inline-flex items-center gap-0.5 font-semibold text-stone-700">
              <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
              {dish.rating.toFixed(1)}
            </span>
            <span className="inline-flex items-center gap-0.5">
              <Clock className="h-3 w-3" />
              {dish.eta_minutes ? `${dish.eta_minutes}m` : `${dish.prep_minutes}m`}
            </span>
            {dish.spice_level > 0 && (
              <span className="inline-flex items-center gap-0.5 text-orange-600">
                <Flame className="h-3 w-3" />
                {dish.spice_level}/5
              </span>
            )}
          </div>

          {dish.allergens.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap gap-1">
              {dish.allergens.map((a) => (
                <span
                  key={a}
                  className="rounded-md border border-rose-100 bg-rose-50 px-1.5 py-0.5 text-[10px] font-medium text-rose-700"
                >
                  {a.replace('_', ' ')}
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-1.5 text-[10px] font-medium text-emerald-700">No listed allergens</p>
          )}
        </div>

        <div className="mt-2 flex items-center justify-between gap-2">
          <span className="text-sm font-extrabold text-stone-900">₹{dish.price}</span>
          <button
            type="button"
            disabled={adding || disabled}
            onClick={() => onAdd(dish)}
            className="inline-flex shrink-0 items-center gap-1 rounded-xl bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-orange-700 disabled:cursor-not-allowed disabled:bg-stone-300"
          >
            <Plus className="h-3.5 w-3.5" />
            {adding ? 'Adding...' : 'Add to Cart'}
          </button>
        </div>
      </div>
    </div>
  )
}
