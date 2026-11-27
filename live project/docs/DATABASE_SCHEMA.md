# Database schema

`users` holds hashed credentials and role/status. `conversations` belongs to one user; `messages` cascade with their conversation. `categories` own `knowledge_base_entries`, which own example questions. `announcements` are independently publishable. `support_requests` stores name, email, topic, message, status, and submission time for the contact form; the administrator support inbox is restricted by role. Foreign keys and unique indexes protect emails, category names/slugs, and knowledge-base intents. SQLite lives in `backend/instance/` and is intentionally gitignored.
