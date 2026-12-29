import { useEffect, useRef } from 'react';

// A panel that slides up from the bottom on a phone and sits centered on a
// wider screen. Built on <dialog>, so Escape, focus trapping and the
// backdrop come from the browser.
export default function Sheet({ open, onClose, title, children, footer }) {
  const ref = useRef(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);

  return (
    <dialog ref={ref} onClose={onClose} onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => { if (e.target === ref.current) onClose(); }}
      className="m-0 mt-auto sm:m-auto w-full max-w-full sm:max-w-lg max-h-[92dvh] rounded-t-2xl sm:rounded-2xl p-0 bg-white text-ink backdrop:bg-black/40">
      {open && (
        <div className="flex flex-col max-h-[92dvh]">
          <div className="flex items-center justify-between px-5 pt-4 pb-3 border-b border-line">
            <h2 className="text-lg font-bold">{title}</h2>
            <button type="button" onClick={onClose} className="text-2xl leading-none text-muted px-2" aria-label="Close">×</button>
          </div>
          <div className="overflow-y-auto px-5 py-4 space-y-4">{children}</div>
          {footer && <div className="px-5 py-3 border-t border-line flex gap-2 pb-[max(0.75rem,env(safe-area-inset-bottom))]">{footer}</div>}
        </div>
      )}
    </dialog>
  );
}
