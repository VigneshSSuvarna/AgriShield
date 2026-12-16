export function MotionToggle({ paused, onToggle }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-pressed={paused}
      className="fixed bottom-4 right-4 z-40 inline-flex items-center gap-2 rounded-full border border-rule-strong bg-card/95 px-3.5 py-2 font-mono text-[11px] font-medium uppercase tracking-wider text-ink shadow-sm backdrop-blur-sm transition-colors duration-300 hover:border-accent hover:text-accent"
      title={paused ? 'Resume page motion' : 'Pause page motion'}
    >
      <span
        className={`h-2 w-2 rounded-full ${paused ? 'bg-caution' : 'bg-healthy'}`}
        aria-hidden="true"
      />
      <span>{paused ? 'Motion Paused' : 'Pause Motion'}</span>
    </button>
  )
}
