import { api } from '@/api/client';
import type { PhoneStatus } from '@/api/types';
import type { Get, Set } from '.';
import { attempt } from './notices';

/** Letting iPhones read the songs over the home network. Off whenever the app starts. */
export interface PhoneSlice {
  /** Null until Settings asks for it. */
  phone: PhoneStatus | null;
  loadPhone(): Promise<void>;
  switchPhone(on: boolean): Promise<void>;
  newPhoneCode(): Promise<void>;
  removePhone(id: string): Promise<void>;
}

export const createPhone = (set: Set, get: Get): PhoneSlice => {
  const ask = (question: () => Promise<PhoneStatus>) =>
    attempt(get, async () => set({ phone: await question() }));
  return {
    phone: null,
    loadPhone: () => ask(api.phone),
    switchPhone: (on) => ask(() => api.switchPhone(on)),
    newPhoneCode: () => ask(api.newPhoneCode),
    removePhone: (id) => ask(() => api.removePhone(id)),
  };
};
