import { useEffect, useRef, type ReactNode } from 'react';

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
  className?: string;
}

/** The native element handles focus trapping, Escape and stacking for us. */
export function Dialog({ title, onClose, children, className = 'w-[400px]' }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => event.target === ref.current && onClose()}
      className={`max-h-[80vh] rounded-lg border border-line bg-surface p-0 ${className}`}
    >
      <div className="p-5">
        <h2 className="pb-3 text-[15px] font-semibold">{title}</h2>
        {children}
      </div>
    </dialog>
  );
}
