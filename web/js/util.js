/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// Formatting helpers and constants shared by every part of the web app.
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];
export const pct = (v, d = 0) => (v == null ? "n/a" : `${(v * 100).toFixed(d)}%`);
export const gbp = (v) => `£${Math.round(v).toLocaleString("en-GB")}`;
export const num = (v) => Math.round(v).toLocaleString("en-GB");
export const hh = (h) => `${String(h).padStart(2, "0")}:00`;
export const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
export const T = reduceMotion ? 0 : 450;

export const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
export const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export const FEATURE_NAMES = {
  on_train_forecast: "Boarding forecast", off_train_forecast: "Alighting forecast",
  on_train_bookings: "Boarding bookings", off_train_bookings: "Alighting bookings",
  location: "Station", dwell_time: "Dwell time", location_hour: "Hour of day",
  train_route_id: "Route", train_service: "Service number", day: "Day of week", month: "Month",
  origin: "Origin", dest: "Destination", origin_part_of_day: "Part of day at origin",
  dest_part_of_day: "Part of day at destination", location_part_of_day: "Part of day",
  weather_main: "Weather", rain_1h: "Rain", snow_1h: "Snow", wind_speed: "Wind speed",
  humidity: "Humidity", pressure: "Air pressure", temp: "Temperature", feels_like: "Feels-like temperature",
  clouds_all: "Cloud cover", prediction_score: "Model score",
};
export const fname = (f) => FEATURE_NAMES[f] || f;

export const partOfDay = (h) => (h >= 20 ? "Night" : h >= 16 ? "Evening" : h >= 12 ? "Noon" : h >= 8 ? "Morning" : h >= 4 ? "Early Morning" : "Late Night");
