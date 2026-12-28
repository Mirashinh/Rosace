import type {
  AnalysisKind,
  BeatAnalysis,
  ChatGPTStatus,
  ChordAnalysis,
  Correction,
  Health,
  Job,
  OriginalTab,
  PhoneStatus,
  ChordLevel,
  ReviewModel,
  ReviewState,
  Song,
  StemAnalysis,
  StemName,
  StrumAnalysis,
  TabAnalysis,
  TabReading,
  TuningChoice,
} from './types';
import { localFetch, mediaUrl } from './session';

async function call(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await localFetch(`/api${path}`, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new Error('Rosace is not running. Start it again with ./run.sh');
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    const detail = typeof body?.detail === 'string' ? body.detail : null;
    throw new Error(detail ?? `The request failed (${response.status})`);
  }
  return response;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await call(path, init);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

interface ImportResult {
  song: Song;
  already_in_library: boolean;
}

export interface SongChange {
  title?: string;
  artist?: string | null;
  tuning?: TuningChoice;
  capo?: number;
}

export interface ReviewOptions {
  model: ReviewModel;
  /** Null: everything unfinished. Numbers: exactly these, even if they are done. */
  passages: number[] | null;
  video: boolean;
  /** Start over instead of going on. */
  fresh: boolean;
}

type ImportLine = ImportResult | { stage: string; progress: number | null } | { error: string };

const send = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body ?? {}),
});

export const api = {
  health: () => request<Health>('/health'),
  songs: () => request<Song[]>('/songs'),
  open: (id: string) => request<Song>(`/songs/${id}/open`, { method: 'POST' }),
  update: (id: string, change: SongChange) =>
    request<Song>(`/songs/${id}`, send('PATCH', change)),
  remove: (id: string) => request<void>(`/songs/${id}`, { method: 'DELETE' }),
  import: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<ImportResult>('/songs', {
      method: 'POST',
      body: form,
    });
  },
  /** The server answers line by line while it works. Aborting stops the download. */
  importLink: async (
    url: string,
    onProgress: (stage: string, progress: number | null) => void,
    signal: AbortSignal,
  ): Promise<ImportResult> => {
    const response = await call('/songs/youtube', { ...send('POST', { url }), signal });
    const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
    let text = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) throw new Error('The import stopped unexpectedly. Try again.');
      text += value;
      const lines = text.split('\n');
      text = lines.pop()!; // the last line may not be complete yet
      for (const line of lines.map((l) => JSON.parse(l) as ImportLine)) {
        if ('error' in line) throw new Error(line.error);
        if ('song' in line) return line;
        onProgress(line.stage, line.progress);
      }
    }
  },
  videoUrl: (id: string) => mediaUrl(`/api/songs/${id}/video`),
  audioUrl: (id: string) => mediaUrl(`/api/songs/${id}/audio`),
  peaks: async (id: string) =>
    new Int8Array(await (await call(`/songs/${id}/peaks`)).arrayBuffer()),
  guitarPeaks: async (id: string) =>
    new Int8Array(await (await call(`/songs/${id}/stems/guitar/peaks`)).arrayBuffer()),
  tab: (id: string, steady: boolean, reading: TabReading, corrected: boolean) =>
    request<TabAnalysis | null>(
      `/songs/${id}/tab?steady=${steady}&reading=${reading}&corrected=${corrected}`,
    ),
  original: (id: string) => request<OriginalTab | null>(`/songs/${id}/original`),
  /** Replaces all corrections, and answers with the tab that follows. */
  correct: (id: string, steady: boolean, reading: TabReading, corrections: Correction[]) =>
    request<TabAnalysis | null>(
      `/songs/${id}/corrections?steady=${steady}&reading=${reading}`,
      send('PUT', { corrections }),
    ),
  strums: (id: string, steady: boolean) =>
    request<StrumAnalysis | null>(`/songs/${id}/strums?steady=${steady}`),
  stems: (id: string) => request<StemAnalysis | null>(`/songs/${id}/stems`),
  /** The run is only there to give every separation its own address. */
  stemUrl: (id: string, stem: StemName, run: string) => mediaUrl(`/api/songs/${id}/stems/${stem}/audio?run=${run}`),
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

  phone: () => request<PhoneStatus>('/phone'),
  switchPhone: (on: boolean) => request<PhoneStatus>('/phone', send('PUT', { on })),
  newPhoneCode: () => request<PhoneStatus>('/phone/code', { method: 'POST' }),
  removePhone: (id: string) => request<PhoneStatus>(`/phone/paired/${id}`, { method: 'DELETE' }),

  chatgpt: () => request<ChatGPTStatus>('/chatgpt'),
  signIn: (account: string | null) =>
    request<ChatGPTStatus>('/chatgpt/sign-in', send('POST', { account })),
  cancelSignIn: () => request<ChatGPTStatus>('/chatgpt/sign-in/cancel', { method: 'POST' }),
  signOut: () => request<ChatGPTStatus>('/chatgpt/sign-out', { method: 'POST' }),
  reviewModels: () => request<ReviewModel[]>('/chatgpt/models'),
  review: (id: string, steady: boolean) =>
    request<ReviewState | null>(`/songs/${id}/review?steady=${steady}`),
  /** Only call this after the owner was told what is sent, and said yes. */
  startReview: (id: string, steady: boolean, { model, passages, video, fresh }: ReviewOptions) =>
    request<ReviewState>(
      `/songs/${id}/review`,
      send('POST', {
        model: model.id,
        model_name: model.name,
        steady,
        passages,
        video,
        fresh,
        agreed: true,
      }),
    ),
  cancelReview: (id: string) => request<void>(`/songs/${id}/review/cancel`, { method: 'POST' }),
};
