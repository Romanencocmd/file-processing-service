import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from './api/client.js'
import AuthScreen from './components/AuthScreen.jsx'
import Brand from './components/Brand.jsx'
import FileInspector from './components/FileInspector.jsx'
import FilesTable from './components/FilesTable.jsx'
import { ConfirmDialog, Toasts } from './components/Feedback.jsx'
import NotificationsPanel from './components/NotificationsPanel.jsx'
import OverviewStats from './components/OverviewStats.jsx'
import Sidebar from './components/Sidebar.jsx'
import Topbar from './components/Topbar.jsx'
import UploadPanel from './components/UploadPanel.jsx'
import { withoutTrailingDots } from './utils/format.js'

const SESSION_KEY = 'fileflow.access-token'

function tokenExpiresAt(token) {
  try {
    const segment = token.split('.')[1]
    const normalized = segment.replaceAll('-', '+').replaceAll('_', '/')
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, '=')
    const payload = JSON.parse(window.atob(padded))
    return Number.isFinite(payload.exp) ? payload.exp * 1000 : null
  } catch {
    return null
  }
}

function LoadingScreen() {
  return (
    <main className="loading-screen">
      <Brand />
      <span className="loading-line"><i /></span>
      <p>Securing your workspace</p>
    </main>
  )
}

export default function App() {
  const [session, setSession] = useState(null)
  const [booting, setBooting] = useState(() => Boolean(sessionStorage.getItem(SESSION_KEY)))
  const [authBusy, setAuthBusy] = useState(false)
  const [authError, setAuthError] = useState('')
  const [authNotice, setAuthNotice] = useState('')
  const [verificationEmail, setVerificationEmail] = useState('')
  const [verifyingEmail, setVerifyingEmail] = useState(
    () => Boolean(new URLSearchParams(window.location.search).get('verify')),
  )
  const [files, setFiles] = useState([])
  const [notifications, setNotifications] = useState([])
  const [view, setView] = useState('workspace')
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [selectedFile, setSelectedFile] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [toasts, setToasts] = useState([])
  const toastTimers = useRef(new Map())
  const refreshGeneration = useRef(0)
  const deleteInFlight = useRef(false)

  const dismissToast = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id))
    clearTimeout(toastTimers.current.get(id))
    toastTimers.current.delete(id)
  }, [])

  const pushToast = useCallback((message, type = 'info') => {
    const id = crypto.randomUUID()
    setToasts((current) => [
      ...current.slice(-2),
      { id, message: withoutTrailingDots(message), type },
    ])
    const timer = setTimeout(() => dismissToast(id), 4500)
    toastTimers.current.set(id, timer)
  }, [dismissToast])

  useEffect(() => () => {
    toastTimers.current.forEach((timer) => clearTimeout(timer))
  }, [])

  useEffect(() => {
    const search = new URLSearchParams(window.location.search)
    const token = search.get('verify')
    if (!token) return
    window.history.replaceState({}, '', `${window.location.pathname}${window.location.hash}`)
    api.verifyEmail(token)
      .then((response) => {
        setAuthNotice(response.message)
        setAuthError('')
        setVerificationEmail('')
        pushToast('Email verified', 'success')
      })
      .catch((error) => {
        setAuthError(withoutTrailingDots(
          error instanceof ApiError ? error.message : 'The email could not be verified',
        ))
      })
      .finally(() => setVerifyingEmail(false))
  }, [pushToast])

  const logout = useCallback((showMessage = true) => {
    refreshGeneration.current += 1
    sessionStorage.removeItem(SESSION_KEY)
    setSession(null)
    setFiles([])
    setNotifications([])
    setSelectedFile(null)
    setDeleteTarget(null)
    setAuthError('')
    if (showMessage) pushToast('You have been signed out', 'info')
  }, [pushToast])

  useEffect(() => {
    let active = true
    const token = sessionStorage.getItem(SESSION_KEY)
    if (!token) return undefined
    api.me(token)
      .then((user) => {
        if (active) setSession({ token, user })
      })
      .catch(() => sessionStorage.removeItem(SESSION_KEY))
      .finally(() => { if (active) setBooting(false) })
    return () => { active = false }
  }, [])

  const authenticate = useCallback(async (mode, credentials) => {
    setAuthBusy(true)
    setAuthError('')
    setAuthNotice('')
    try {
      const response = mode === 'register'
        ? await api.register(credentials)
        : await api.login(credentials)
      if (mode === 'register') {
        setVerificationEmail(response.email)
        pushToast('Verification email sent', 'success')
        return { ok: true, next: 'verification' }
      }
      sessionStorage.setItem(SESSION_KEY, response.access_token)
      setSession({ token: response.access_token, user: response.user })
      pushToast('Welcome back', 'success')
      return { ok: true, next: 'workspace' }
    } catch (error) {
      if (error instanceof ApiError && error.code === 'email_verification_required') {
        setVerificationEmail(credentials.email)
      }
      setAuthError(withoutTrailingDots(
        error instanceof ApiError ? error.message : 'The service could not be reached, try again',
      ))
      return {
        ok: false,
        next: error instanceof ApiError && error.code === 'email_verification_required'
          ? 'verification'
          : 'auth',
      }
    } finally {
      setAuthBusy(false)
    }
  }, [pushToast])

  const resendVerification = useCallback(async (email, captchaToken) => {
    setAuthBusy(true)
    setAuthError('')
    try {
      const response = await api.resendVerification({
        email,
        captcha_token: captchaToken,
      })
      setAuthNotice(response.message)
      pushToast('A new verification link was requested', 'success')
      return true
    } catch (error) {
      setAuthError(withoutTrailingDots(
        error instanceof ApiError ? error.message : 'The email could not be sent, try again',
      ))
      return false
    } finally {
      setAuthBusy(false)
    }
  }, [pushToast])

  const refreshData = useCallback(async (silent = false) => {
    if (!session?.token) return
    const generation = ++refreshGeneration.current
    if (!silent) setRefreshing(true)
    try {
      const [fileResponse, notificationResponse] = await Promise.all([
        api.listFiles(session.token),
        api.listNotifications(session.token),
      ])
      if (generation === refreshGeneration.current) {
        setFiles(fileResponse.items)
        setNotifications(notificationResponse)
        setSelectedFile((current) => current
          ? fileResponse.items.find((file) => file.id === current.id) || null
          : null)
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        logout(false)
        setAuthError('Your session expired, sign in again')
      } else if (!silent && generation === refreshGeneration.current) {
        pushToast(error instanceof ApiError ? error.message : 'Could not refresh the workspace', 'error')
      }
    } finally {
      if (!silent) setRefreshing(false)
    }
  }, [logout, pushToast, session])

  useEffect(() => {
    if (!session) return undefined
    const initialRefresh = window.setTimeout(() => refreshData(true), 0)
    return () => window.clearTimeout(initialRefresh)
  }, [refreshData, session])

  useEffect(() => {
    if (!session?.token) return undefined
    const expiresAt = tokenExpiresAt(session.token)
    if (!expiresAt) return undefined
    const remaining = expiresAt - Date.now()
    const timeout = window.setTimeout(() => {
      logout(false)
      setAuthError('Your session expired, sign in again')
    }, Math.max(0, Math.min(remaining, 2_147_000_000)))
    return () => window.clearTimeout(timeout)
  }, [logout, session])

  const hasActiveJobs = files.some((file) => ['queued', 'processing'].includes(file.status))
  useEffect(() => {
    if (!session) return undefined
    const interval = window.setInterval(() => {
      if (document.visibilityState === 'visible') refreshData(true)
    }, hasActiveJobs ? 3000 : 15000)
    return () => window.clearInterval(interval)
  }, [hasActiveJobs, refreshData, session])

  useEffect(() => {
    function closeDialog(event) {
      if (event.key === 'Escape' && !deleting) {
        setSelectedFile(null)
        setDeleteTarget(null)
      }
    }
    window.addEventListener('keydown', closeDialog)
    return () => window.removeEventListener('keydown', closeDialog)
  }, [deleting])

  const uploadFile = useCallback(async (file, targetFormat) => {
    setUploading(true)
    try {
      refreshGeneration.current += 1
      const createdFile = await api.upload(session.token, file, targetFormat)
      setFiles((current) => [
        createdFile,
        ...current.filter((item) => item.id !== createdFile.id),
      ])
      pushToast(`${file.name} is queued for ${targetFormat.toUpperCase()} conversion`, 'success')
      await refreshData(true)
      return true
    } catch (error) {
      pushToast(error instanceof ApiError ? error.message : 'The upload could not be completed', 'error')
      return false
    } finally {
      setUploading(false)
    }
  }, [pushToast, refreshData, session])

  const downloadFile = useCallback(async (file, variant) => {
    try {
      const download = await api.getDownload(session.token, file.id, variant)
      window.location.assign(download.url)
      pushToast(`Your ${variant} download is ready`, 'success')
    } catch (error) {
      pushToast(error instanceof ApiError ? error.message : 'The download link could not be created', 'error')
    }
  }, [pushToast, session])

  const retryFile = useCallback(async (file) => {
    try {
      refreshGeneration.current += 1
      const retriedFile = await api.retryFile(session.token, file.id)
      setFiles((current) => current.map((item) => (
        item.id === retriedFile.id ? retriedFile : item
      )))
      setSelectedFile(null)
      pushToast(`${file.original_name} was queued again`, 'success')
      await refreshData(true)
    } catch (error) {
      pushToast(error instanceof ApiError ? error.message : 'The file could not be retried', 'error')
    }
  }, [pushToast, refreshData, session])

  const deleteFile = useCallback(async () => {
    if (!deleteTarget || deleteInFlight.current) return
    deleteInFlight.current = true
    setDeleting(true)
    try {
      refreshGeneration.current += 1
      await api.deleteFile(session.token, deleteTarget.id)
      setFiles((current) => current.filter((item) => item.id !== deleteTarget.id))
      setNotifications((current) => current.filter((item) => item.file_id !== deleteTarget.id))
      pushToast(`${deleteTarget.original_name} was deleted`, 'success')
      setSelectedFile(null)
      setDeleteTarget(null)
      await refreshData(true)
    } catch (error) {
      pushToast(error instanceof ApiError ? error.message : 'The file could not be deleted', 'error')
    } finally {
      deleteInFlight.current = false
      setDeleting(false)
    }
  }, [deleteTarget, pushToast, refreshData, session])

  const markRead = useCallback(async (notification) => {
    try {
      refreshGeneration.current += 1
      const updated = await api.markNotificationRead(session.token, notification.id)
      setNotifications((current) => current.map((item) => item.id === updated.id ? updated : item))
    } catch (error) {
      pushToast(error instanceof ApiError ? error.message : 'The notification could not be updated', 'error')
    }
  }, [pushToast, session])

  const unreadCount = useMemo(() => notifications.filter((item) => !item.read_at).length, [notifications])

  if (booting || verifyingEmail) return <LoadingScreen />
  if (!session) return (
    <>
      <AuthScreen
        onAuthenticate={authenticate}
        onResendVerification={resendVerification}
        onClearError={() => setAuthError('')}
        onClearVerification={() => {
          setVerificationEmail('')
          setAuthError('')
        }}
        verificationEmail={verificationEmail}
        notice={authNotice}
        busy={authBusy}
        error={authError}
      />
      <Toasts items={toasts} onDismiss={dismissToast} />
    </>
  )

  const fileProps = {
    files,
    filter,
    onFilterChange: setFilter,
    search,
    onSearchChange: setSearch,
    onInspect: setSelectedFile,
    onDownload: downloadFile,
    onRetry: retryFile,
    onDelete: setDeleteTarget,
  }

  return (
    <div className="app-shell">
      <Sidebar
        view={view}
        onViewChange={setView}
        user={session.user}
        unreadCount={unreadCount}
        onLogout={logout}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />
      <div className="app-main">
        <Topbar
          view={view}
          unreadCount={unreadCount}
          refreshing={refreshing}
          onRefresh={() => refreshData()}
          onMenu={() => setSidebarOpen(true)}
          onNotifications={() => setView('notifications')}
        />
        <div className="page-content">
          {view === 'workspace' && (
            <>
              <OverviewStats files={files} />
              <div className="workspace-grid">
                <UploadPanel onUpload={uploadFile} uploading={uploading} />
                <NotificationsPanel notifications={notifications} onRead={markRead} compact />
              </div>
              <FilesTable {...fileProps} compact onViewAll={() => setView('files')} />
            </>
          )}
          {view === 'files' && <FilesTable {...fileProps} />}
          {view === 'notifications' && <NotificationsPanel notifications={notifications} onRead={markRead} />}
        </div>
      </div>

      <FileInspector
        file={selectedFile}
        onClose={() => setSelectedFile(null)}
        onDownload={downloadFile}
        onRetry={retryFile}
        onDelete={setDeleteTarget}
      />
      <ConfirmDialog item={deleteTarget} onCancel={() => setDeleteTarget(null)} onConfirm={deleteFile} busy={deleting} />
      <Toasts items={toasts} onDismiss={dismissToast} />
    </div>
  )
}
