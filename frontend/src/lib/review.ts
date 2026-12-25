import type { ReviewModel, ReviewPassage, ReviewState } from '../types/music';

/** The passage that sounds now, or the next one with notes. */
export function passageAt(passages: ReviewPassage[], time: number): ReviewPassage | undefined {
  return passages.find((p) => p.end > time) ?? passages.at(-1);
}

export const unfinished = (review: ReviewState) =>
  review.passages.filter((p) => p.status !== 'done');

/** GPT-6.3 Astra is what the owner asked for. Without it, OpenAI's own order decides. */
export function preferredModel(models: ReviewModel[]): ReviewModel | undefined {
  return models.find((m) => /6\.3.*astra/i.test(`${m.id} ${m.name}`)) ?? models[0];
}

/** "2 moved, 1 added", or null if nothing was changed. */
export function summary(passages: ReviewPassage[]): string | null {
  const total = (count: (p: ReviewPassage) => number) =>
    passages.reduce((sum, p) => sum + count(p), 0);
  const parts = [
    [total((p) => p.moved), 'moved'],
    [total((p) => p.changed), 'corrected'],
    [total((p) => p.added), 'added'],
    [total((p) => p.removed.length), 'removed'],
  ] as const;
  return (
    parts
      .filter(([count]) => count > 0)
      .map(([count, what]) => `${count} ${what}`)
      .join(', ') || null
  );
}
