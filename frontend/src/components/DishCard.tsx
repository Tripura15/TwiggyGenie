import { Clock, Flame, Plus, Star } from 'lucide-react'
import type { Dish } from '../types'

interface DishCardProps {
  dish: Dish
  adding?: boolean
  disabled?: boolean
  onAdd: (dish: Dish) => void
}

export function DishCard({ dish, adding = false, disabled = false, onAdd }: DishCardProps) {
  const vegColor =
    dish.veg_type === 'veg'
      ? 'border-emerald-600 bg-emerald-600'
      : dish.veg_type === 'egg'
        ? 'border-amber-500 bg-amber-500'
        : 'border-red-600 bg-red-600'

  const vegBorder =
    dish.veg_type === 'veg'
      ? 'border-emerald-600'
      : dish.veg_type === 'egg'
        ? 'border-amber-500'
        : 'border-red-600'

  return (
    <div className="flex items-start justify-between gap-3 rounded-xl border border-stone-200 bg-white p-3 transition hover:border-orange-200">
      <div className="min-w-0 flex-1">
        <div className="mb-1 flex items-center gap-2">
          <span className={`inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-xs border ${vegBorder}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${vegColor}`} />
          </span>
          <h4 className="truncate text-sm font-semibold text-stone-900">{dish.name}</h4>
          {dish.jain_friendly && (
            <span className="shrink-0 rounded-full bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700 border border-emerald-200">
              Jain
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-[11px] text-stone-500">
          <span className="font-semibold text-stone-800">₹{dish.price}</span>
          <span className="inline-flex items-center gap-0.5">
            <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
            {dish.rating.toFixed(1)}
          </span>
          <span className="inline-flex items-center gap-0.5">
            <Clock className="h-3 w-3" />
            {dish.eta_minutes ? `${dish.eta_minutes}m ETA` : `${dish.prep_minutes}m prep`}
          </span>
          {dish.spice_level > 0 && (
            <span className="inline-flex items-center gap-0.5 text-orange-600">
              <Flame className="h-3 w-3" />
              {dish.spice_level}/5
            </span>
          )}
        </div>

        {dish.allergens.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {dish.allergens.map((a) => (
              <span
                key={a}
                className="rounded-md bg-rose-50 px-1.5 py-0.5 text-[10px] font-medium text-rose-700 border border-rose-100"
              >
                {a.replace('_', ' ')}
              </span>
            ))}
          </div>
        )}
      </div>

      <button
        type="button"
        disabled={adding || disabled}
        onClick={() => onAdd(dish)}
        className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-orange-700 disabled:cursor-not-allowed disabled:bg-stone-300"
      >
        <Plus className="h-3.5 w-3.5" />
        {adding ? 'Adding' : 'Add'}
      </button>
    </div>
  )
}
