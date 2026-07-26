import { useEffect, useRef, useState } from 'react'

const TURNSTILE_SCRIPT_ID = 'cloudflare-turnstile-script'
const TURNSTILE_SCRIPT_URL = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
const TEST_SITE_KEY = '1x00000000000000000000AA'
const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY || TEST_SITE_KEY

let scriptPromise

function loadTurnstile() {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  if (scriptPromise) return scriptPromise
  scriptPromise = new Promise((resolve, reject) => {
    const existing = document.getElementById(TURNSTILE_SCRIPT_ID)
    const script = existing || document.createElement('script')
    const handleLoad = () => {
      if (window.turnstile) resolve(window.turnstile)
      else reject(new Error('The security check did not initialize'))
    }
    const handleError = () => reject(new Error('The security check could not load'))
    script.addEventListener('load', handleLoad, { once: true })
    script.addEventListener('error', handleError, { once: true })
    if (!existing) {
      script.id = TURNSTILE_SCRIPT_ID
      script.src = TURNSTILE_SCRIPT_URL
      script.async = true
      script.defer = true
      document.head.append(script)
    }
  })
  return scriptPromise
}

export default function TurnstileWidget({ action, resetKey, onToken, onError }) {
  const containerRef = useRef(null)
  const callbacksRef = useRef({ onToken, onError })
  const renderKey = `${action}-${resetKey}`
  const [readyKey, setReadyKey] = useState(null)
  const loading = readyKey !== renderKey

  useEffect(() => {
    callbacksRef.current = { onToken, onError }
  }, [onError, onToken])

  useEffect(() => {
    let active = true
    let widgetId
    callbacksRef.current.onToken('')

    loadTurnstile()
      .then((turnstile) => {
        if (!active || !containerRef.current) return
        widgetId = turnstile.render(containerRef.current, {
          sitekey: SITE_KEY,
          action,
          theme: 'dark',
          size: 'flexible',
          appearance: 'always',
          language: 'en',
          callback: (token) => callbacksRef.current.onToken(token),
          'expired-callback': () => {
            callbacksRef.current.onToken('')
            callbacksRef.current.onError('The security check expired, complete it again')
          },
          'error-callback': () => {
            callbacksRef.current.onToken('')
            callbacksRef.current.onError('The security check could not be completed')
            return true
          },
        })
        setReadyKey(renderKey)
      })
      .catch((error) => {
        if (!active) return
        setReadyKey(renderKey)
        callbacksRef.current.onError(error.message)
      })

    return () => {
      active = false
      if (widgetId !== undefined && window.turnstile) window.turnstile.remove(widgetId)
    }
  }, [action, renderKey, resetKey])

  return (
    <div className="captcha-field">
      <div ref={containerRef} />
      {loading && <span className="captcha-loading">Loading security check</span>}
    </div>
  )
}
