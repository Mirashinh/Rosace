import { Component, type ReactNode } from 'react';
import { Button } from '@/ui/controls';

/** Without this, one faulty component would leave an empty window. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  override state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  override render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div role="alert" className="grid h-full place-items-center">
        <div className="max-w-[420px] text-center">
          <h1 className="text-[18px] font-semibold">The interface stopped working</h1>
          <p className="py-3 leading-relaxed text-muted">
            Your recordings and analyses are safe. Reload to continue.
          </p>
          <p className="pb-5 text-[12px] break-words text-faint select-text">{error.message}</p>
          <Button tone="primary" onClick={() => window.location.reload()}>
            Reload
          </Button>
        </div>
      </div>
    );
  }
}
