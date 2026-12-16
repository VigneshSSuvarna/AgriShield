export function BrandLeafMark({ className = 'h-6 w-6' }) {
  return (
    <svg
      viewBox="0 0 28 28"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M14 3.5C8.5 5.5 5 10.5 5 16.5C5 20.5 7.5 23.5 14 24.5C20.5 23.5 23 20.5 23 16.5C23 10.5 19.5 5.5 14 3.5Z" />
      <path d="M14 24.5V9.5" />
      <path d="M14 15.5L18.5 12" />
      <path d="M14 18.5L9.5 15" />
    </svg>
  )
}
