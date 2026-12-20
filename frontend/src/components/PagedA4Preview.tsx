import React, { useEffect, useRef, useState } from 'react'
import { Previewer } from 'pagedjs'
import { Loader2 } from 'lucide-react'

interface PagedA4PreviewProps {
  sourceRef: React.RefObject<HTMLDivElement | null>
  triggerKey: string
}

/**
 * Post-stream Paged.js A4 paginator (runs strictly when streaming is idle so
 * live streaming stays instantaneous in continuous-scroll mode).
 */
export const PagedA4Preview: React.FC<PagedA4PreviewProps> = ({ sourceRef, triggerKey }) => {
  const outRef = useRef<HTMLDivElement | null>(null)
  const [busy, setBusy] = useState(false)
  const [pageCount, setPageCount] = useState<number>(0)

  useEffect(() => {
    const src = sourceRef.current
    const dest = outRef.current
    if (!src || !dest) return
    let cancelled = false
    setBusy(true)
    dest.innerHTML = ''
    const timer = window.setTimeout(async () => {
      try {
        const cloned = src.innerHTML
        const previewer = new Previewer()
        const flow = await previewer.preview(cloned, [], dest)
        if (!cancelled) {
          setPageCount(flow?.total ?? dest.querySelectorAll('.pagedjs_page').length)
        }
      } catch {
        if (!cancelled && dest) {
          dest.innerHTML = src.innerHTML
        }
      } finally {
        if (!cancelled) setBusy(false)
      }
    }, 180)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [sourceRef, triggerKey])

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-[10.5px] text-slate-400 px-2">
        <span>
          {busy ? (
            <span className="inline-flex items-center gap-1.5">
              <Loader2 className="w-3 h-3 animate-spin" /> Paginating A4 via Paged.js…
            </span>
          ) : (
            `Paged.js Preview · ${pageCount} A4 page(s) (Export PDF uses pypdf as exact count)`
          )}
        </span>
      </div>
      <div ref={outRef} className="nf-paged-host" />
    </div>
  )
}
