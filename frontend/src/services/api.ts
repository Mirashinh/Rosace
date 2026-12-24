import type {
  AnalysisKind,
  BeatAnalysis,
  ChordAnalysis,
  Health,
  Job,
  ChordLevel,
  Song,
} from '../types/music';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new Error('GuitarAI is not running. Start it again with ./run.sh');
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    const detail = typeof body?.detail === 'string' ? body.detail : null;
    throw new Error(detail ?? `The request failed (${response.status})`);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const send = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body ?? {}),
});

export const api = {
  health: () => request<Health>('/health'),
  songs: () => request<Song[]>('/songs'),
  open: (id: string) => request<Song>(`/songs/${id}/open`, { method: 'POST' }),
  update: (id: string, change: { title?: string; artist?: string | null }) =>
    request<Song>(`/songs/${id}`, send('PATCH', change)),
  remove: (id: string) => request<void>(`/songs/${id}`, { method: 'DELETE' }),
  import: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<{ song: Song; already_in_library: boolean }>('/songs', {
      method: 'POST',
      body: form,
    });
  },
  audioUrl: (id: string) => `/api/songs/${id}/audio`,
  peaks: async (id: string) => {
    const response = await fetch(`/api/songs/${id}/peaks`);
    if (!response.ok) throw new Error('The waveform could not be read');
    return new Int8Array(await response.arrayBuffer());
  },
  beats: (id: string, steady: boolean) =>
    request<BeatAnalysis | null>(`/songs/${id}/beats?steady=${steady}`),
  chords: (id: string, level: ChordLevel) =>
    request<ChordAnalysis | null>(`/songs/${id}/chords?level=${level}`),
  jobs: (id: string) => request<Job[]>(`/songs/${id}/jobs`),
  /** Without a model, the song keeps the one it uses. */
  analyze: (
    id: string,
    kinds: AnalysisKind[],
    options: { force?: boolean; models?: Partial<Record<AnalysisKind, string>> } = {},
  ) => request<Job[]>(`/songs/${id}/analyze`, send('POST', { kinds, ...options })),
  cancel: (jobId: string) => request<Job>(`/jobs/${jobId}/cancel`, { method: 'POST' }),
};
