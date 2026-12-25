import { LoaderCircle } from 'lucide-react';
import { useEffect } from 'react';
import { Button } from '../../lib/ui';
import { useApp } from '../../services/store';

export const USAGE_PAGE = 'https://chatgpt.com/settings/usage';

export function ManageUsage() {
  return (
    <a href={USAGE_PAGE} target="_blank" rel="noreferrer" className="text-muted underline">
      Manage usage
    </a>
  );
}

/** Signing in and out. The browser does the signing in; tokens never reach this page. */
export function Account() {
  const status = useApp((s) => s.chatgpt);
  const { loadAccount, signIn, cancelSignIn, signOut } = useApp.getState();
  useEffect(() => void loadAccount(), [loadAccount]);

  if (!status) return <p className="text-[12px] text-faint">Looking for your account</p>;
  if (!status.available) return <p className="text-[12px] text-muted">{status.message}</p>;
  const message = status.message && (
    <p role="status" className="text-[12px] leading-snug text-alert">
      {status.message}
    </p>
  );

  if (status.signing_in) {
    return (
      <div className="flex items-center justify-between gap-3">
        <p role="status" className="flex items-center gap-1.5 text-muted">
          <LoaderCircle size={13} className="animate-spin" /> Finish signing in in your browser
        </p>
        <Button onClick={() => void cancelSignIn()}>Cancel</Button>
      </div>
    );
  }

  if (status.signed_in) {
    const current = status.accounts[0]?.id ?? null; // the one in use comes first
    return (
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-3">
          <p className="min-w-0 truncate">
            {status.plan_allowed ? 'Using ChatGPT plan' : 'Signed in, without your ChatGPT plan'}
            <span className="block truncate text-[12px] text-faint">
              {status.email} · <ManageUsage />
            </span>
          </p>
          <Button onClick={() => void signOut()}>Sign out</Button>
        </div>
        {!status.plan_allowed && (
          <Button onClick={() => void signIn(current)}>Allow GuitarAI to use the plan</Button>
        )}
        {message}
      </div>
    );
  }

  const [known, ...others] = status.accounts;
  return (
    <div className="flex flex-col items-start gap-2">
      <p className="text-[12px] leading-snug text-muted">
        Optional. A review uses the limits of your own ChatGPT plan; GuitarAI itself costs nothing.
        Your browser opens OpenAI’s page, and the sign-in is kept in the macOS Keychain.
      </p>
      <Button tone="primary" onClick={() => void signIn(known?.id ?? null)}>
        Continue with ChatGPT
      </Button>
      {known && (
        <p className="text-[12px] text-faint">
          As {known.email ?? 'the last account'}.{' '}
          {others.map((account) => (
            <button
              key={account.id}
              type="button"
              className="mr-2 text-muted underline"
              onClick={() => void signIn(account.id)}
            >
              {account.email ?? 'Earlier account'}
            </button>
          ))}
          <button type="button" className="text-muted underline" onClick={() => void signIn(null)}>
            Another account
          </button>
        </p>
      )}
      {message}
    </div>
  );
}
