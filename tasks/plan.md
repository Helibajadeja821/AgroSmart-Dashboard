# AgroSmart Vercel container migration

Run the FastAPI API and static dashboard from one Vercel container, preserve local SQLite/Docker development, and add durable PostgreSQL support for hosted state.

1. Add environment configuration and SQLite/PostgreSQL DB compatibility.
2. Preserve API routes and make database initialization portable.
3. Update Docker/Vercel files and environment examples.
4. Refresh documentation and run syntax, API smoke, and Docker checks.

Guardrails: no frontend redesign, no real secrets in source, no push or deployment.
