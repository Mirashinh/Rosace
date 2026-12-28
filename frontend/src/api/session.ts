const SESSION_KEY = 'rosace-session';
const MEDIA_KEY = 'rosace-media';
const PROFILE_KEY = 'rosace-profile';

if (typeof window !== 'undefined' && location.hash.startsWith('#session=')) {
  const launch = new URLSearchParams(location.hash.slice(1));
  const token = launch.get('session');
  const media = launch.get('media');
  const profile = launch.get('profile');
  if (token && media && profile) {
    sessionStorage.setItem(SESSION_KEY, token);
    sessionStorage.setItem(MEDIA_KEY, media);
    sessionStorage.setItem(PROFILE_KEY, profile);
  }
  history.replaceState(null, '', location.pathname + location.search);
}

export function localFetch(path: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  const token = sessionStorage.getItem(SESSION_KEY);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  return fetch(path, { ...init, headers });
}

/** Native audio and video requests cannot attach the API authorization header. */
export function mediaUrl(path: string): string {
  const media = sessionStorage.getItem(MEDIA_KEY);
  return media ? `${path}${path.includes('?') ? '&' : '?'}media=${encodeURIComponent(media)}` : path;
}

export const hasLocalSession = () => Boolean(sessionStorage.getItem(SESSION_KEY));

export function profileKey(key: string): string {
  const profile = typeof window === 'undefined' ? null : sessionStorage.getItem(PROFILE_KEY);
  return `${profile ?? 'unconnected'}:${key}`;
}
