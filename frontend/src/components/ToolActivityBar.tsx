import { CheckCircle2, Wrench, XCircle } from 'lucide-react'
import type { ToolCallRecord } from '../types'

interface ToolActivityBarProps {
  toolCalls: ToolCallRecord[]
}

export function ToolActivityBar({ toolCalls }: ToolActivityBarProps) {
  if (!toolCalls.length) return null

  return (
    <div className="mb-2 flex flex-wrap items-center gap-1.5">
      {toolCalls.map((tc, idx) => (
        <span
          key={`${tc.name}-${idx}`}
          className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${
            tc.is_error
              ? 'border-red-200 bg-red-50 text-red-700'
              : 'border-sky-200 bg-sky-50 text-sky-700'
          }`}
          title={JSON.stringify(tc.arguments)}
        >
          <Wrench className="h-2.5 w-2.5" />
          <span>{tc.name}</span>
          {tc.is_error ? (
            <XCircle className="h-3 w-3 text-red-500" />
          ) : (
            <CheckCircle2 className="h-3 w-3 text-emerald-500" />
          )}
        </span>
      ))}
    </div>
  )
}
