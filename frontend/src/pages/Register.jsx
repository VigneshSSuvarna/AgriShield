import { useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { validateEmail } from '../auth/authStore'
import { BrandLeafMark } from '../components/BotanicalIcons'

export default function Register({ onSwitchToLogin, onBackToHome }) {
  const { register } = useAuth()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function validate() {
    const errors = {}
    const trimmedName = name.trim()
    if (trimmedName.length < 2) {
      errors.name = 'Name must be at least 2 characters.'
    } else if (trimmedName.length > 120) {
      errors.name = 'Name must be 120 characters or fewer.'
    }
    if (!validateEmail(email)) {
      errors.email = 'Please enter a valid email address.'
    }
    if (password.length < 8) {
      errors.password = 'Password must be at least 8 characters.'
    } else if (password.length > 128) {
      errors.password = 'Password must be 128 characters or fewer.'
    }
    if (confirmPassword !== password) {
      errors.confirmPassword = 'Passwords do not match.'
    }
    setFieldErrors(errors)
    return Object.keys(errors).length === 0
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (submitting) return
    setFormError('')

    if (!validate()) return

    setSubmitting(true)
    try {
      await register({
        name: name.trim(),
        email: email.trim(),
        password,
      })
    } catch (err) {
      setFormError(err.message || 'Unable to create account.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-paper text-ink lg:grid lg:grid-cols-12">
      {/* Left deep-forest brand panel (bottom on mobile, left on desktop) */}
      <aside className="order-2 flex flex-col justify-between bg-[#0E1A12] px-6 py-10 text-paper sm:px-10 lg:order-1 lg:col-span-5 lg:px-12 lg:py-14">
        <div className="flex items-center gap-2.5">
          <span className="text-accent">
            <BrandLeafMark className="h-6 w-6" />
          </span>
          <span className="font-serif text-xl font-semibold tracking-tight">
            AgriShield
          </span>
        </div>

        <div className="my-10 lg:my-0">
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-paper/65">
            AI-POWERED CROP HEALTH
          </p>
          <h2 className="mt-4 font-serif text-3xl font-semibold leading-tight text-paper sm:text-4xl lg:text-5xl">
            Healthy crops.
            <br />
            Smarter decisions.
          </h2>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-paper/75">
            Create an AgriShield account to start scanning Tomato, Potato, and
            Corn leaves with explainable diagnosis reports.
          </p>
        </div>

        <p className="font-mono text-[11px] uppercase tracking-widest text-paper/50">
          TOMATO · POTATO · CORN — 9 CLASSES
        </p>
      </aside>

      {/* Right cream form column (first on mobile) */}
      <main className="animate-page-enter order-1 flex flex-col justify-center px-4 py-10 sm:px-8 lg:order-2 lg:col-span-7 lg:px-16">
        <div className="mx-auto w-full max-w-md">
          <button
            type="button"
            onClick={onBackToHome}
            className="inline-flex items-center gap-1.5 font-mono text-xs uppercase tracking-wider text-ink-muted transition-colors duration-200 hover:text-accent"
          >
            <span aria-hidden="true">←</span>
            <span>Back to home</span>
          </button>

          <div className="mt-6 rounded-lg border border-rule bg-card p-6 sm:p-8">
            <p className="font-mono text-xs font-medium uppercase tracking-widest text-accent">
              AGRISHIELD / CREATE ACCOUNT
            </p>
            <h1 className="mt-2 font-serif text-3xl font-semibold text-ink">
              Register
            </h1>

            <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
              <div>
                <label
                  htmlFor="register-name"
                  className="block font-mono text-xs font-medium uppercase tracking-wider text-ink-muted"
                >
                  Full Name
                </label>
                <input
                  id="register-name"
                  type="text"
                  autoComplete="name"
                  maxLength={120}
                  value={name}
                  onChange={(e) => {
                    setName(e.target.value)
                    if (fieldErrors.name) {
                      setFieldErrors((prev) => ({ ...prev, name: '' }))
                    }
                  }}
                  disabled={submitting}
                  className="mt-1.5 w-full rounded border border-rule-strong bg-paper px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/25 disabled:opacity-50"
                  placeholder="Asha Patil"
                />
                {fieldErrors.name && (
                  <p role="alert" className="mt-1.5 text-xs font-medium text-disease">
                    {fieldErrors.name}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="register-email"
                  className="block font-mono text-xs font-medium uppercase tracking-wider text-ink-muted"
                >
                  Email
                </label>
                <input
                  id="register-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value)
                    if (fieldErrors.email) {
                      setFieldErrors((prev) => ({ ...prev, email: '' }))
                    }
                  }}
                  disabled={submitting}
                  className="mt-1.5 w-full rounded border border-rule-strong bg-paper px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/25 disabled:opacity-50"
                  placeholder="you@example.com"
                />
                {fieldErrors.email && (
                  <p role="alert" className="mt-1.5 text-xs font-medium text-disease">
                    {fieldErrors.email}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="register-password"
                  className="block font-mono text-xs font-medium uppercase tracking-wider text-ink-muted"
                >
                  Password
                </label>
                <div className="relative mt-1.5">
                  <input
                    id="register-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    maxLength={128}
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value)
                      if (fieldErrors.password) {
                        setFieldErrors((prev) => ({ ...prev, password: '' }))
                      }
                    }}
                    disabled={submitting}
                    className="w-full rounded border border-rule-strong bg-paper px-3.5 py-2.5 pr-16 text-sm text-ink placeholder:text-ink-faint focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/25 disabled:opacity-50"
                    placeholder="At least 8 characters"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 py-1 font-mono text-[11px] uppercase tracking-wider text-ink-muted hover:text-ink"
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                {fieldErrors.password && (
                  <p role="alert" className="mt-1.5 text-xs font-medium text-disease">
                    {fieldErrors.password}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="register-confirm"
                  className="block font-mono text-xs font-medium uppercase tracking-wider text-ink-muted"
                >
                  Confirm Password
                </label>
                <input
                  id="register-confirm"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  maxLength={128}
                  value={confirmPassword}
                  onChange={(e) => {
                    setConfirmPassword(e.target.value)
                    if (fieldErrors.confirmPassword) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        confirmPassword: '',
                      }))
                    }
                  }}
                  disabled={submitting}
                  className="mt-1.5 w-full rounded border border-rule-strong bg-paper px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/25 disabled:opacity-50"
                  placeholder="Repeat your password"
                />
                {fieldErrors.confirmPassword && (
                  <p role="alert" className="mt-1.5 text-xs font-medium text-disease">
                    {fieldErrors.confirmPassword}
                  </p>
                )}
              </div>

              {formError && (
                <p
                  role="alert"
                  className="rounded border border-disease/30 border-l-4 border-l-disease bg-disease-soft px-3.5 py-2.5 text-xs font-medium text-disease"
                >
                  {formError}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="mt-2 flex w-full items-center justify-center gap-2 rounded-md bg-accent px-6 py-3.5 text-sm font-semibold text-card transition-colors duration-200 hover:bg-accent-hover disabled:cursor-not-allowed disabled:bg-rule disabled:text-ink-faint"
              >
                {submitting && (
                  <svg
                    className="h-4 w-4 animate-spin"
                    viewBox="0 0 24 24"
                    fill="none"
                    aria-hidden="true"
                  >
                    <circle
                      className="opacity-25"
                      cx="12"
                      cy="12"
                      r="10"
                      stroke="currentColor"
                      strokeWidth="3"
                    />
                    <path
                      className="opacity-75"
                      fill="currentColor"
                      d="M4 12a8 8 0 018-8v3a5 5 0 00-5 5H4z"
                    />
                  </svg>
                )}
                <span>{submitting ? 'Creating account...' : 'Create account'}</span>
              </button>
            </form>

            <p className="mt-6 border-t border-rule pt-5 text-center text-sm text-ink-muted">
              Already have an account?{' '}
              <button
                type="button"
                onClick={onSwitchToLogin}
                className="font-semibold text-accent underline-offset-2 hover:underline"
              >
                Log in
              </button>
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
