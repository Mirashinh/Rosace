import type { Get, Set } from '.';

export interface Notice {
  id: number;
  text: string;
  tone: 'info' | 'error';
}

export interface NoticeSlice {
  notices: Notice[];
  notify(text: string, tone?: Notice['tone']): void;
  dismiss(id: number): void;
}

let lastId = 0;

export const createNotices = (set: Set, get: Get): NoticeSlice => ({
  notices: [],
  notify(text, tone = 'info') {
    const id = ++lastId;
    set({ notices: [...get().notices.filter((n) => n.text !== text), { id, text, tone }] });
    window.setTimeout(() => get().dismiss(id), tone === 'error' ? 9000 : 4000);
  },
  dismiss: (id) => set({ notices: get().notices.filter((n) => n.id !== id) }),
});

export const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** Do something, and say so in plain words if it fails. */
export async function attempt(get: Get, work: () => Promise<unknown>): Promise<void> {
  try {
    await work();
  } catch (error) {
    get().notify(message(error), 'error');
  }
}

/** Run something for the open song, ignoring the answer if another opened meanwhile. */
export async function forSong<T>(
  get: Get,
  load: (id: string) => Promise<T>,
  apply: (value: T) => void,
): Promise<void> {
  const id = get().song?.id;
  if (!id) return;
  const value = await load(id);
  if (get().song?.id === id) apply(value);
}
