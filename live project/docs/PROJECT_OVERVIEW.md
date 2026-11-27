# Project overview

CampusCompass is a two-server student-support application: a responsive HTML/CSS/JavaScript frontend and a Flask REST API backend. Students register as students only, sign in through Flask-Login sessions, ask questions, and retain private conversation history. They can browse and search public FAQs and submit support requests for administrator review. Administrators are created only through the CLI and can manage categories, knowledge-base content, announcements, support requests, and user account status.

The local chatbot uses active knowledge-base examples with normalized TF-IDF bi-grams and cosine similarity; no external AI service is configured. Content shipped with the project covers ten support categories but is demonstration guidance and intentionally avoids fabricated institutional dates, amounts, policies, or contacts.
