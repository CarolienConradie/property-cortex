import { create } from "zustand";
import { persist } from "zustand/middleware";

interface PortfolioState {
  propertyIds: string[];
  add: (id: string) => void;
  remove: (id: string) => void;
  toggle: (id: string) => void;
  has: (id: string) => boolean;
  clear: () => void;
}

export const usePortfolioStore = create<PortfolioState>()(
  persist(
    (set, get) => ({
      propertyIds: [],
      add: (id) =>
        set((s) => (s.propertyIds.includes(id) ? s : { propertyIds: [...s.propertyIds, id] })),
      remove: (id) => set((s) => ({ propertyIds: s.propertyIds.filter((p) => p !== id) })),
      toggle: (id) =>
        set((s) =>
          s.propertyIds.includes(id)
            ? { propertyIds: s.propertyIds.filter((p) => p !== id) }
            : { propertyIds: [...s.propertyIds, id] },
        ),
      has: (id) => get().propertyIds.includes(id),
      clear: () => set({ propertyIds: [] }),
    }),
    { name: "property-cortex-portfolio" },
  ),
);
