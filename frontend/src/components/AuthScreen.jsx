import { useMemo, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  FileCheck2,
  LockKeyhole,
  MailCheck,
  RotateCcw,
  ScanSearch,
} from 'lucide-react'
import Brand from './Brand.jsx'
import TurnstileWidget from './TurnstileWidget.jsx'

const PASSWORD_RULES = [
  ['length', '8+ characters', (value) => value.length >= 8],
  ['lower', 'Lowercase', (value) => /[a-z]/.test(value)],
  ['upper', 'Uppercase', (value) => /[A-Z]/.test(value)],
  ['number', 'Number', (value) => /\d/.test(value)],
  ['special', 'Special character', (value) => /[^A-Za-z0-9]/.test(value)],
]

export default function AuthScreen({
  onAuthenticate,
  onResendVerification,
  onClearError,
  onClearVerification,
  verificationEmail,
  notice,
  busy,
  error,
}) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [captchaToken, setCaptchaToken] = useState('')
  const [captchaError, setCaptchaError] = useState('')
  const [captchaResetKey, setCaptchaResetKey] = useState(0)
  const isRegister = mode === 'register'
  const isVerification = Boolean(verificationEmail)
  const passwordChecks = useMemo(
    () => PASSWORD_RULES.map(([key, label, test]) => ({ key, label, passed: test(password) })),
    [password],
  )

  function changeMode(nextMode) {
    setMode(nextMode)
    setPassword('')
    setCaptchaToken('')
    setCaptchaError('')
    setCaptchaResetKey((current) => current + 1)
    onClearError()
  }

  function resetCaptcha() {
    setCaptchaToken('')
    setCaptchaResetKey((current) => current + 1)
  }

  async function submit(event) {
    event.preventDefault()
    if (!captchaToken) {
      setCaptchaError('Complete the security check')
      return
    }
    setCaptchaError('')
    await onAuthenticate(mode, {
      email: email.trim(),
      password,
      captcha_token: captchaToken,
    })
    resetCaptcha()
  }

  async function resend(event) {
    event.preventDefault()
    if (!captchaToken) {
      setCaptchaError('Complete the security check')
      return
    }
    setCaptchaError('')
    await onResendVerification(verificationEmail, captchaToken)
    resetCaptcha()
  }

  function backToSignIn() {
    setMode('login')
    setPassword('')
    setCaptchaError('')
    resetCaptcha()
    onClearVerification()
  }

  return (
    <main className="auth-layout">
      <section className="auth-story">
        <Brand />
        <div className="auth-story__content">
          <p className="eyebrow">Secure cloud processing</p>
          <h1>Files move fast<br />Your data stays controlled</h1>
          <p className="auth-story__lead">
            Upload, validate, transform, and retrieve files through one observable asynchronous pipeline
          </p>
          <div className="auth-features" aria-label="Platform capabilities">
            <div>
              <ScanSearch size={19} />
              <span><strong>Scanned first</strong>Every upload passes through malware detection</span>
            </div>
            <div>
              <FileCheck2 size={19} />
              <span><strong>Processed safely</strong>Images, documents, and data files run outside the web request</span>
            </div>
            <div>
              <LockKeyhole size={19} />
              <span><strong>Private by default</strong>Downloads use short-lived, signed links</span>
            </div>
          </div>
        </div>
      </section>

      <section className="auth-panel">
        <div className="auth-card">
          <div className="auth-mobile-brand"><Brand compact /></div>
          {isVerification ? (
            <>
              <div className="verification-icon" aria-hidden="true"><MailCheck size={24} /></div>
              <p className="eyebrow">Email verification</p>
              <h2>Check your inbox</h2>
              <p className="auth-card__intro">
                We sent a secure verification link to <strong>{verificationEmail}</strong>
              </p>
              <form className="auth-form verification-form" onSubmit={resend}>
                <TurnstileWidget
                  action="resend"
                  resetKey={captchaResetKey}
                  onToken={(token) => {
                    setCaptchaToken(token)
                    if (token) setCaptchaError('')
                  }}
                  onError={setCaptchaError}
                />
                {notice && <p className="form-success" role="status">{notice}</p>}
                {(captchaError || error) && (
                  <p className="form-error" role="alert">{captchaError || error}</p>
                )}
                <button
                  className="primary-button auth-submit"
                  type="submit"
                  disabled={busy || !captchaToken}
                >
                  <span>{busy ? 'Sending' : 'Resend verification email'}</span>
                  {!busy && <RotateCcw size={16} />}
                </button>
                <button className="auth-back" type="button" onClick={backToSignIn}>
                  <ArrowLeft size={15} /> Back to sign in
                </button>
              </form>
              <p className="auth-security-note">
                The link expires automatically and can only be used once
              </p>
            </>
          ) : (
            <>
              <p className="eyebrow">{isRegister ? 'Create workspace' : 'Welcome back'}</p>
              <h2>{isRegister ? 'Start processing files' : 'Sign in to FileFlow'}</h2>
              <p className="auth-card__intro">
                {isRegister
                  ? 'Create a private account for your files and processing history'
                  : 'Access your private processing workspace'}
              </p>

              <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
                <button
                  type="button"
                  className={mode === 'login' ? 'is-active' : ''}
                  onClick={() => changeMode('login')}
                  role="tab"
                  aria-selected={mode === 'login'}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  className={mode === 'register' ? 'is-active' : ''}
                  onClick={() => changeMode('register')}
                  role="tab"
                  aria-selected={mode === 'register'}
                >
                  Create account
                </button>
              </div>

              <form className="auth-form" onSubmit={submit}>
                <label>
                  <span>Email address</span>
                  <input
                    type="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    autoComplete="email"
                    placeholder="name@company.com"
                    maxLength={320}
                    required
                    autoFocus
                  />
                </label>
                <label>
                  <span>Password</span>
                  <span className="password-field">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      autoComplete={isRegister ? 'new-password' : 'current-password'}
                      placeholder={isRegister ? 'Create a strong password' : 'Enter your password'}
                      minLength={isRegister ? 8 : 1}
                      maxLength={128}
                      required
                    />
                    <button
                      type="button"
                      className="password-toggle"
                      onClick={() => setShowPassword((current) => !current)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                    </button>
                  </span>
                </label>

                {isRegister && (
                  <div className="password-rules" aria-label="Password requirements">
                    {passwordChecks.map((rule) => (
                      <span className={rule.passed ? 'is-passed' : ''} key={rule.key}>
                        <Check size={12} /> {rule.label}
                      </span>
                    ))}
                  </div>
                )}

                <TurnstileWidget
                  action={mode}
                  resetKey={captchaResetKey}
                  onToken={(token) => {
                    setCaptchaToken(token)
                    if (token) setCaptchaError('')
                  }}
                  onError={setCaptchaError}
                />

                {notice && <p className="form-success" role="status">{notice}</p>}
                {(captchaError || error) && (
                  <p className="form-error" role="alert">{captchaError || error}</p>
                )}
                <button
                  className="primary-button auth-submit"
                  type="submit"
                  disabled={busy || !captchaToken}
                >
                  <span>{busy ? 'Please wait' : isRegister ? 'Create account' : 'Sign in'}</span>
                  {!busy && <ArrowRight size={17} />}
                </button>
              </form>

              <p className="auth-security-note">
                Email verification and CAPTCHA protection are required before access
              </p>
            </>
          )}
        </div>
      </section>
    </main>
  )
}
