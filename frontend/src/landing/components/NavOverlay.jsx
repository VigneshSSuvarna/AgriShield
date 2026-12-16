import { useEffect, useRef } from 'react'
import { NAV_LINKS, scrollToSection } from '../data/content'
import { BrandLeafMark } from './BrandLeafMark'

export function NavOverlay({ open, onClose, onGetStarted, reducedMotion }) {
  const dialogRef = useRef(null)
  const closeBtnRef = useRef(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return undefined

    if (open) {
      if (!dialog.open) {
        dialog.showModal()
      }
      closeBtnRef.current?.focus()
    } else if (dialog.open) {
      dialog.close()
    }

    return () => {
      if (dialog.open) {
        dialog.close()
      }
    }
  }, [open])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return undefined
    const onCancel = (e) => {
      e.preventDefault()
      onClose()
    }
    dialog.addEventListener('cancel', onCancel)
    return () => dialog.removeEventListener('cancel', onCancel)
  }, [onClose])

  function handleNavClick(targetId) {
    onClose()
    scrollToSection(targetId, reducedMotion)
  }

  return (
    <dialog
      ref={dialogRef}
      aria-label="Site navigation"
      className="fixed inset-0 m-0 h-full max-h-full w-full max-w-full border-0 bg-[#0E1A12] p-0 text-paper backdrop:bg-[#0E1A12]/80"
    >
      <div className="mx-auto flex h-full max-w-6xl flex-col justify-between px-6 py-6 sm:px-10 sm:py-8">
        <div className="flex items-center justify-between border-b border-[#243B2B] pb-5">
          <button
            type="button"
            onClick={() => handleNavClick('top')}
            className="inline-flex items-center gap-2.5 text-paper transition-opacity duration-300 hover:opacity-80"
          >
            <span className="text-accent">
              <BrandLeafMark className="h-6 w-6" />
            </span>
            <span className="font-serif text-xl font-semibold tracking-tight">
              AgriShield
            </span>
          </button>

          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            className="rounded border border-[#243B2B] px-4 py-2 font-mono text-xs uppercase tracking-widest text-paper/80 transition-colors duration-300 hover:border-paper/60 hover:text-paper"
          >
            Close [Esc]
          </button>
        </div>

        <nav aria-label="Full screen navigation" className="my-auto py-8">
          <ul className="space-y-3 sm:space-y-4">
            {NAV_LINKS.map((link, index) => (
              <li
                key={link.targetId}
                style={{
                  transitionDelay: reducedMotion ? '0ms' : `${index * 60}ms`,
                }}
                className={`transition-all duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                  open
                    ? 'translate-y-0 opacity-100'
                    : 'translate-y-4 opacity-0'
                }`}
              >
                <button
                  type="button"
                  onClick={() => handleNavClick(link.targetId)}
                  className="group flex w-full items-baseline gap-4 border-b border-[#243B2B]/60 py-2.5 text-left font-serif text-3xl font-medium text-paper transition-colors duration-300 hover:text-accent sm:text-5xl"
                >
                  <span className="font-mono text-xs text-paper/45">
                    0{index + 1}
                  </span>
                  <span>{link.label}</span>
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="flex flex-col items-start justify-between gap-4 border-t border-[#243B2B] pt-6 sm:flex-row sm:items-center">
          <p className="font-mono text-xs uppercase tracking-widest text-paper/55">
            TOMATO · POTATO · CORN — 9 CLASSES
          </p>
          <button
            type="button"
            onClick={() => {
              onClose()
              onGetStarted()
            }}
            className="inline-flex items-center gap-2 rounded bg-accent px-6 py-3 text-sm font-semibold text-card transition-colors duration-300 hover:bg-accent-hover"
          >
            Get Started
          </button>
        </div>
      </div>
    </dialog>
  )
}
