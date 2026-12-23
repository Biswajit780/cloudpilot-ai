import { useId } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
} from 'lucide-react'

export default function CloudPilotPagination({
  table,
  totalItems,
  className = '',
}) {
  const pageSizeId = useId()

  if (!table || totalItems <= table.state.pagination.pageSize) {
    return null
  }

  const { pageIndex, pageSize } = table.state.pagination
  const pageCount = Math.max(1, table.getPageCount())
  const start = pageIndex * pageSize + 1
  const end = Math.min(start + pageSize - 1, totalItems)

  const buttonClass =
    'rounded-lg border border-slate-700 p-2 text-slate-300 transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-30'

  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 px-4 py-3 ${className}`}
    >
      <div className="text-xs text-slate-400">
        Showing <span className="font-medium text-slate-200">{start}-{end}</span>
        {' '}of <span className="font-medium text-slate-200">{totalItems}</span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-xs text-slate-400" htmlFor={pageSizeId}>
          Rows:
        </label>

        <select
          id={pageSizeId}
          value={pageSize}
          onChange={(event) => table.setPageSize(Number(event.target.value))}
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-slate-200 outline-none focus:border-cyan-500"
        >
          {[10, 20, 50, 100].map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>

        <button
          type="button"
          className={buttonClass}
          onClick={() => table.firstPage()}
          disabled={!table.getCanPreviousPage()}
          aria-label="First page"
        >
          <ChevronsLeft size={15} />
        </button>

        <button
          type="button"
          className={buttonClass}
          onClick={() => table.previousPage()}
          disabled={!table.getCanPreviousPage()}
          aria-label="Previous page"
        >
          <ChevronLeft size={15} />
        </button>

        <span className="min-w-20 text-center text-xs text-slate-400">
          Page {pageIndex + 1} of {pageCount}
        </span>

        <button
          type="button"
          className={buttonClass}
          onClick={() => table.nextPage()}
          disabled={!table.getCanNextPage()}
          aria-label="Next page"
        >
          <ChevronRight size={15} />
        </button>

        <button
          type="button"
          className={buttonClass}
          onClick={() => table.lastPage()}
          disabled={!table.getCanLastPage()}
          aria-label="Last page"
        >
          <ChevronsRight size={15} />
        </button>
      </div>
    </div>
  )
}
