export interface SuburbRef {
  code: string;
  name: string;
}

export interface WindScore {
  mean_wind_speed_100m: number | null;
  windiness_score: number | null;
  dominant_direction_deg: number | null;
  peak_wind_month: string | null;
  windy_months: string[] | null;
  source: string | null;
}

export interface WeatherRecord {
  recorded_at: string;
  temp_max_c: number | null;
  temp_min_c: number | null;
  temp_mean_c: number | null;
  wind_speed_max_kmh: number | null;
  wind_gust_max_kmh: number | null;
  wind_direction_deg: number | null;
  precipitation_mm: number | null;
  weather_code: number | null;
  source: string | null;
}

export interface SuburbWeather {
  suburb: SuburbRef;
  wind_score: WindScore | null;
  current: WeatherRecord | null;
}

export interface WeatherOverview {
  suburbs: SuburbWeather[];
}

export interface MonthlyWeather {
  month: string;
  avg_temp_c: number | null;
  avg_wind_kmh: number | null;
  total_precip_mm: number | null;
}

export interface SuburbWeatherDetail {
  suburb: SuburbRef;
  wind_score: WindScore | null;
  current: WeatherRecord | null;
  history: WeatherRecord[];
  monthly: MonthlyWeather[];
}

export function windDirectionLabel(deg: number | null | undefined): string {
  if (deg == null) return "-";
  const dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
  return dirs[Math.round(((deg % 360) + 360) % 360 / 22.5) % 16];
}
