import { AlertCircle, Bell, Check, CheckCircle2, Info } from 'lucide-react'
import { relativeTime, withoutTrailingDots } from '../utils/format.js'

function LevelIcon({ level }) {
  if (level === 'error') return <AlertCircle size={17} />
  if (level === 'success') return <CheckCircle2 size={17} />
  return <Info size={17} />
}

export default function NotificationsPanel({ notifications, onRead, compact = false }) {
  const items = compact ? notifications.slice(0, 5) : notifications
  return (
    <section className={`notifications-panel${compact ? ' notifications-panel--compact' : ''}`}>
      <div className="section-heading">
        <div><p className="eyebrow">Activity stream</p><h2>{compact ? 'Latest updates' : 'All notifications'}</h2></div>
        <span className="unread-summary">{notifications.filter((item) => !item.read_at).length} unread</span>
      </div>
      {items.length === 0 ? (
        <div className="empty-notifications">
          <Bell size={22} />
          <strong>No notifications</strong>
          <span>Processing updates will appear here</span>
        </div>
      ) : (
        <div className="notification-list">
          {items.map((item) => (
            <article className={item.read_at ? 'is-read' : ''} key={item.id}>
              <span className={`notification-icon notification-icon--${item.level}`}><LevelIcon level={item.level} /></span>
              <div>
                <p>{withoutTrailingDots(item.message)}</p>
                <small>{relativeTime(item.created_at)}</small>
              </div>
              {!item.read_at && (
                <button type="button" onClick={() => onRead(item)} title="Mark as read" aria-label="Mark notification as read">
                  <Check size={15} />
                </button>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
