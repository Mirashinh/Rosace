import { useEffect, useMemo } from 'react';
import type { Phone, PhoneStatus } from '@/api/types';
import { useApp } from '@/store';
import { Button, Switch } from '@/ui/controls';
import { qrCode } from '@/ui/qr';

const LOOK_AGAIN = 2000; // ms; a phone may connect, or the code expire, while this is open

/** Turning on access for iPhones, connecting one, and removing it again. */
export function PhoneAccess() {
  const status = useApp((s) => s.phone);
  const { loadPhone, switchPhone } = useApp.getState();
  const on = status?.on ?? false;
  useEffect(() => void loadPhone(), [loadPhone]);
  useEffect(() => {
    if (!on) return;
    const timer = window.setInterval(() => void loadPhone(), LOOK_AGAIN);
    return () => window.clearInterval(timer);
  }, [on, loadPhone]);

  if (!status) return <p className="text-[12px] text-faint">Looking for iPhones</p>;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-6">
        <p className="text-[12px] leading-relaxed text-pretty text-muted">
          The Rosace app on your iPhone can read your songs and chords while both are on the same
          Wi-Fi. It can change nothing here. What is sent is not encrypted, so turn this on only on a
          network you trust, such as at home. It turns itself off when Rosace restarts.
        </p>
        <Switch label="iPhone access" on={on} onChange={(next) => void switchPhone(next)} />
      </div>
      {status.message && (
        <p role="status" className="text-[12px] text-alert">
          {status.message}
        </p>
      )}
      {on && <Connect status={status} />}
      {status.phones.length > 0 && <Paired phones={status.phones} />}
    </div>
  );
}

function Connect({ status }: { status: PhoneStatus }) {
  const newCode = useApp((s) => s.newPhoneCode);
  if (!status.code || !status.link) {
    return (
      <div className="flex items-center justify-between gap-4 rounded-card bg-raised px-4 py-3">
        <p className="text-muted">To connect another iPhone, make a new code.</p>
        <Button className="bg-card" onClick={() => void newCode()}>
          New code
        </Button>
      </div>
    );
  }
  const minutes = Math.max(Math.ceil((status.code_seconds ?? 0) / 60), 1);
  return (
    <div className="flex items-center gap-5 rounded-card bg-raised p-4">
      <QrCode text={status.link} />
      <div className="min-w-0">
        <p className="leading-relaxed">Open Rosace on your iPhone and scan this, or type:</p>
        <dl className="pt-2.5">
          <dt className="text-[12px] text-faint">Address</dt>
          <dd className="tabular text-[15px] font-medium select-text">
            {status.address}:{status.port}
          </dd>
          <dt className="pt-2 text-[12px] text-faint">Code</dt>
          <dd className="tabular text-[22px] leading-tight font-semibold tracking-[0.04em] text-rose select-text">
            {status.code.slice(0, 4)} {status.code.slice(4)}
          </dd>
        </dl>
        <p className="pt-2 text-[12px] text-faint">
          Works once, for {minutes} more {minutes === 1 ? 'minute' : 'minutes'}
        </p>
      </div>
    </div>
  );
}

/** Always dark on white: cameras do not read it the other way round. */
function QrCode({ text }: { text: string }) {
  const rows = useMemo(() => qrCode(text), [text]);
  const border = 4;
  const size = rows.length + 2 * border;
  const path = rows
    .flatMap((row, y) => row.flatMap((dark, x) => (dark ? [`M${x + border} ${y + border}h1v1h-1z`] : [])))
    .join('');
  return (
    <svg
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label="QR code to connect an iPhone"
      shapeRendering="crispEdges"
      className="size-[164px] shrink-0 rounded-[10px]"
    >
      <rect width={size} height={size} fill="#fff" />
      <path d={path} fill="#23151a" />
    </svg>
  );
}

const day = new Intl.DateTimeFormat('en', { day: 'numeric', month: 'long' });

function Paired({ phones }: { phones: Phone[] }) {
  const removePhone = useApp((s) => s.removePhone);
  return (
    <ul aria-label="Connected iPhones" className="flex flex-col gap-1.5">
      {phones.map((phone) => (
        <li key={phone.id} className="flex items-center justify-between gap-4">
          <p className="min-w-0 truncate">
            <span className="font-medium">{phone.name}</span>
            <span className="block text-[12px] text-faint">
              Connected {day.format(phone.paired_at * 1000)}
              {phone.last_seen_at && `, last used ${day.format(phone.last_seen_at * 1000)}`}
            </span>
          </p>
          <Button size="small" onClick={() => void removePhone(phone.id)}>
            Remove
          </Button>
        </li>
      ))}
    </ul>
  );
}
