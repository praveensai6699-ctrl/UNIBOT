# API documentation

All responses use `{ "success": true, "data": ... }` or `{ "success": false, "error": "..." }`. State-changing requests require `X-CSRF-Token`, obtained from `GET /api/v1/csrf` after a session is established.

| Area | Endpoints |
| --- | --- |
| Authentication | `POST /auth/register`, `/auth/login`, `/auth/logout`; `GET /auth/me` |
| Public support | `GET /support/faqs`; `POST /support/contact` (CSRF protected; validates and stores a demo support request) |
| Student | `GET /student/dashboard`, `/student/announcements`, `/student/profile` |
| Chat | `GET /chatbot/suggestions`, `/chatbot/categories`; `POST /chatbot/message` with `content`, optional `conversation_id` |
| Conversations | `GET,POST /conversations`; `GET,DELETE /conversations/<id>` |
| Admin | `GET /admin/analytics/overview`, `/admin/support/requests`; `GET,POST /admin/categories`; `GET,POST /admin/knowledge-base`; `GET,PUT,DELETE /admin/knowledge-base/<id>`; `GET,POST /admin/announcements` |

All routes are prefixed `/api/v1`. Admin endpoints require the server-side `admin` role; conversation operations enforce ownership.

The public FAQ content and chatbot responses come from the same editable knowledge base. The contact form stores requests in the local database for administrator review; it does not send email. Seeded guidance for all ten support categories is demonstration data and must be replaced with approved campus information before real use.
