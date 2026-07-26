import { useEffect, useId, useRef, useState } from 'react'
import { Check, ChevronDown } from 'lucide-react'

export default function FormatSelect({ options, value, onChange, disabled = false }) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef(null)
  const triggerRef = useRef(null)
  const menuId = useId()
  const selected = options.find((option) => option.value === value) || options[0]
  const menuOpen = open && !disabled

  useEffect(() => {
    function closeFromOutside(event) {
      if (!rootRef.current?.contains(event.target)) setOpen(false)
    }

    function closeFromKeyboard(event) {
      if (event.key === 'Escape') {
        setOpen(false)
        triggerRef.current?.focus()
      }
    }

    document.addEventListener('pointerdown', closeFromOutside)
    window.addEventListener('keydown', closeFromKeyboard)
    return () => {
      document.removeEventListener('pointerdown', closeFromOutside)
      window.removeEventListener('keydown', closeFromKeyboard)
    }
  }, [])

  function choose(option) {
    onChange(option.value)
    setOpen(false)
    triggerRef.current?.focus()
  }

  return (
    <div className={`format-select${menuOpen ? ' is-open' : ''}`} ref={rootRef}>
      <button
        ref={triggerRef}
        className="format-select__trigger"
        type="button"
        aria-haspopup="listbox"
        aria-expanded={menuOpen}
        aria-controls={menuId}
        onClick={() => setOpen((current) => !current)}
        disabled={disabled}
      >
        <span>
          <strong>{selected?.label}</strong>
          <small>{selected?.detail}</small>
        </span>
        <ChevronDown size={16} aria-hidden="true" />
      </button>

      {menuOpen && (
        <div className="format-select__menu" id={menuId} role="listbox" aria-label="Conversion format">
          {options.map((option) => (
            <button
              className="format-select__option"
              type="button"
              role="option"
              aria-selected={option.value === value}
              key={option.value}
              onClick={() => choose(option)}
            >
              <span className="format-select__check">
                {option.value === value && <Check size={14} aria-hidden="true" />}
              </span>
              <span>
                <strong>{option.label}</strong>
                <small>{option.detail}</small>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
