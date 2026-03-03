/** Base URL for the backend API. Configurable via env var at build time. */
export const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';
