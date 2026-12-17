import { useEffect, useRef, type ReactNode } from 'react'
import { t } from '../i18n'
import { Icon } from './Icon'

/** Panel on the right. A native dialog, so focus, Escape and the background are handled by the browser. */
export function Drawer({ label, onClose, children, wide = false }: { label: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = dialog.current!
    d.showModal()
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = ''; d.close() }
  }, [])
  return (
    <dialog ref={dialog} aria-label={label} onCancel={e => { e.preventDefault(); onClose() }} onClick={e => e.target === e.currentTarget && onClose()}
            className={`fixed inset-y-0 left-auto right-0 m-0 h-dvh max-h-none w-full ${wide ? 'max-w-6xl' : 'max-w-3xl'} animate-slide overflow-y-auto border-l border-line bg-page text-ink backdrop:bg-[#000000b8] backdrop:backdrop-blur-[2px]`}>
      <button className="absolute right-3 top-3 z-20  bg-surface-2 p-2 text-muted hover:text-ink" aria-label={t('Close')} onClick={onClose}><Icon name="close" className="size-5" /></button>
      <div className="p-5 md:p-8">{children}</div>
    </dialog>
  )
}
