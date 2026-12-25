import { X } from 'lucide-react';
import { useEffect, useRef, type ReactNode } from 'react';
import { IconButton } from './controls';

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
      className={`max-h-[84vh] max-w-[calc(100vw-32px)] rounded-[20px] bg-card p-0 shadow-(--shadow-float) ${className}`}
    >
      <div className="p-6">
        <div className="flex items-start justify-between gap-4 pb-4">
          <h2 className="pt-1 text-[17px] leading-snug font-semibold tracking-[-0.015em]">{title}</h2>
          <IconButton label="Close" onClick={onClose} className="-mt-0.5 -mr-1 bg-raised">
            <X size={15} />
          </IconButton>
        </div>
        {children}
      </div>
    </dialog>
  );
}
