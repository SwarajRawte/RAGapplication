import type { ReactNode } from 'react';

export type IconName = 'code' | 'file' | 'upload' | 'events' | 'incidents' | 'chat' | 'search' | 'check' | 'close' | 'empty' | 'arrow';

export function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  const paths: Record<IconName, ReactNode> = {
    code: <><path d="m8.5 9-3 3 3 3"/><path d="m15.5 9 3 3-3 3"/><path d="m13.5 6-3 12"/></>,
    file: <><path d="M7 3h7l4 4v14H7z"/><path d="M14 3v5h5"/><path d="M9.5 13h5M9.5 17h5"/></>,
    upload: <><path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M5 14v6h14v-6"/></>,
    events: <><path d="M5 5h14v14H5z"/><path d="M8 9h8M8 12h8M8 15h5"/></>,
    incidents: <><path d="M12 3 2.8 19h18.4z"/><path d="M12 9v4M12 17h.01"/></>,
    chat: <><path d="M4 5h16v11H8l-4 4z"/><path d="M8 9h8M8 12h5"/></>,
    search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    close: <><path d="m7 7 10 10M17 7 7 17"/></>,
    empty: <><path d="M6 4h12v16H6z"/><path d="M9 9h6M9 13h6"/><circle cx="16.5" cy="17" r="3.5" fill="white"/><path d="m15 17 1 1 2-2"/></>,
    arrow: <><path d="M5 12h14"/><path d="m14 7 5 5-5 5"/></>,
  };
  return <svg {...common}>{paths[name]}</svg>;
}
