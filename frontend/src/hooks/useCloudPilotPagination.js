import {
  useTable,
  tableFeatures,
  rowPaginationFeature,
  createPaginatedRowModel,
} from '@tanstack/react-table'

const paginationFeatures = tableFeatures({
  rowPaginationFeature,
  paginatedRowModel: createPaginatedRowModel(),
})

const recordColumns = [
  {
    id: 'record',
    accessorFn: (row) => row,
  },
]

const EMPTY_DATA = []

export default function useCloudPilotPagination(data, initialPageSize = 10) {
  const safeData = Array.isArray(data) ? data : EMPTY_DATA

  const table = useTable({
    features: paginationFeatures,
    columns: recordColumns,
    data: safeData,
    initialState: {
      pagination: {
        pageIndex: 0,
        pageSize: initialPageSize,
      },
    },
  })

  const items = table.getRowModel().rows.map((row) => row.original)

  return {
    items,
    table,
    pageIndex: table.state.pagination.pageIndex,
    pageSize: table.state.pagination.pageSize,
    pageCount: Math.max(1, table.getPageCount()),
  }
}
