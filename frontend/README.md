# SentinelAI frontend

This React/Vite interface sends all analysis requests to the Spring Boot API layer, not directly to FastAPI.

```bash
npm ci
npm run dev
```

By default it uses `http://127.0.0.1:8081/api`. Set `VITE_API_BASE_URL` in `.env.local` for another backend address. See the repository [README](../README.md) for full setup, API, Docker, testing, database, and limitation details.
