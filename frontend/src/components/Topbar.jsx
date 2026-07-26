import { Bell, Menu, RefreshCw } from 'lucide-react'

const TITLES = {
  workspace: ['Processing workspace', 'Monitor every file from upload to delivery'],
  files: ['File library', 'Search and manage your complete processing history'],
  notifications: ['Notifications', 'Processing updates and security events'],
}

export default function Topbar({ view, unreadCount, refreshing, onRefresh, onMenu, onNotifications }) {
  const [title, subtitle] = TITLES[view]
  return (
    <header className="topbar">
      <button className="topbar__menu icon-button" type="button" onClick={onMenu} aria-label="Open navigation">
        <Menu size={20} />
      </button>
      <div className="topbar__title">
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      <div className="topbar__actions">
        <span className="service-state"><i /> API online</span>
        <button
          className="icon-button"
          type="button"
          onClick={onRefresh}
          aria-label="Refresh workspace"
          title="Refresh workspace"
          disabled={refreshing}
        >
          <RefreshCw size={18} className={refreshing ? 'is-spinning' : ''} />
        </button>
        <button
          className="icon-button notification-button"
          type="button"
          onClick={onNotifications}
          aria-label="Open notifications"
          title="Notifications"
        >
          <Bell size={18} />
          {unreadCount > 0 && <span>{unreadCount > 9 ? '9+' : unreadCount}</span>}
        </button>
      </div>
    </header>
  )
}
