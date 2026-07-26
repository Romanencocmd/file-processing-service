import { Bell, Files, LayoutDashboard, LogOut, ShieldCheck } from 'lucide-react'
import { displayName } from '../utils/format.js'
import Brand from './Brand.jsx'

const NAV_ITEMS = [
  { id: 'workspace', label: 'Workspace', icon: LayoutDashboard },
  { id: 'files', label: 'All files', icon: Files },
  { id: 'notifications', label: 'Notifications', icon: Bell },
]

export default function Sidebar({ view, onViewChange, user, unreadCount, onLogout, open, onClose }) {
  return (
    <>
      {open && <button className="sidebar-scrim" type="button" aria-label="Close navigation" onClick={onClose} />}
      <aside className={`sidebar${open ? ' is-open' : ''}`}>
        <div className="sidebar__brand"><Brand /></div>
        <nav className="sidebar__nav" aria-label="Main navigation">
          <p>Workspace</p>
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              type="button"
              key={id}
              className={view === id ? 'is-active' : ''}
              onClick={() => {
                onViewChange(id)
                onClose()
              }}
            >
              <Icon size={18} />
              <span>{label}</span>
              {id === 'notifications' && unreadCount > 0 && (
                <span className="nav-count" aria-label={`${unreadCount} unread`}>{unreadCount}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar__security">
          <ShieldCheck size={17} />
          <div><strong>Protected pipeline</strong><span>Scanning is active</span></div>
        </div>

        <div className="sidebar__account">
          <span className="account-avatar" aria-hidden="true">{displayName(user.email).charAt(0)}</span>
          <span className="account-copy">
            <strong>{displayName(user.email)}</strong>
            <small>{user.email}</small>
          </span>
          <button type="button" aria-label="Sign out" title="Sign out" onClick={onLogout}>
            <LogOut size={17} />
          </button>
        </div>
      </aside>
    </>
  )
}
