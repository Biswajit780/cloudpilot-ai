import { forwardRef } from 'react'

const VirtualizedScroller = forwardRef(function VirtualizedScroller(
  props,
  ref,
) {
  return (
    <div
      {...props}
      ref={ref}
      data-lenis-prevent
    />
  )
})

export default VirtualizedScroller
