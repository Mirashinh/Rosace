import { api, type ReviewOptions } from '@/api/client';
import type { ChatGPTStatus, ReviewState } from '@/api/types';
import type { Get, Set } from '.';
import { attempt, forSong } from './notices';

/** The optional AI review of a tab, and the ChatGPT account it needs. */
export interface ReviewSlice {
  /** What a review of this tab would send, or has done. Null without a tab. */
  review: ReviewState | null;
  /** Null until somebody opens the review: before that, not even the Keychain is read. */
  chatgpt: ChatGPTStatus | null;
  receiveReview(review: ReviewState): void;
  loadAccount(): Promise<void>;
  /** Opens the browser. Without an account, another one is added. */
  signIn(account: string | null): Promise<void>;
  cancelSignIn(): Promise<void>;
  signOut(): Promise<void>;
  startReview(options: ReviewOptions): Promise<void>;
  cancelReview(): Promise<void>;
}

export const createReview = (set: Set, get: Get): ReviewSlice => {
  /** Everything about the account answers with the new state, or with what went wrong. */
  const account = (ask: () => Promise<ChatGPTStatus>) =>
    attempt(get, async () => set({ chatgpt: await ask() }));

  return {
    review: null,
    chatgpt: null,
    receiveReview(review) {
      const { song, steadyBeats } = get();
      if (review.song_id !== song?.id || review.steady !== steadyBeats) return;
      const count = (state: ReviewState | null) =>
        state?.passages.filter((p) => p.status === 'done').length;
      const more = count(review) !== count(get().review);
      set({ review });
      if (more) void attempt(get, get().loadTab);
    },
    loadAccount: () => account(api.chatgpt),
    signIn: (id) => account(() => api.signIn(id)),
    cancelSignIn: () => account(api.cancelSignIn),
    signOut: () => account(api.signOut),
    startReview: (options) =>
      attempt(get, () =>
        forSong(get, (id) => api.startReview(id, get().steadyBeats, options), (review) => {
          // Whoever asks for a review wants to see it.
          set({ review, tabReading: 'reviewed' });
        }),
      ),
    cancelReview: () => attempt(get, () => forSong(get, api.cancelReview, () => undefined)),
  };
};
