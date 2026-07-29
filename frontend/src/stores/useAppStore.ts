import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AppState {
  sidebarOpen: boolean;
  selectedSuburb: string | null;
  selectedProperty: string | null;
  mapViewport: {
    latitude: number;
    longitude: number;
    zoom: number;
  };
  theme: "dark" | "light";
  setSidebarOpen: (open: boolean) => void;
  setSelectedSuburb: (code: string | null) => void;
  setSelectedProperty: (id: string | null) => void;
  setMapViewport: (viewport: { latitude: number; longitude: number; zoom: number }) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      sidebarOpen: true,
      selectedSuburb: null,
      selectedProperty: null,
      mapViewport: {
        latitude: -33.9249,
        longitude: 18.4241,
        zoom: 10,
      },
      theme: "dark",
      setSidebarOpen: (open) => set({ sidebarOpen: open }),
      setSelectedSuburb: (code) => set({ selectedSuburb: code }),
      setSelectedProperty: (id) => set({ selectedProperty: id }),
      setMapViewport: (viewport) => set({ mapViewport: viewport }),
    }),
    {
      name: "property-cortex-store",
      partialize: (state) => ({
        mapViewport: state.mapViewport,
        theme: state.theme,
      }),
    },
  ),
);
