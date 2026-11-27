# CampusCompass — University Student Support

CampusCompass is a Flask + SQLite backend with a responsive, framework-free HTML/CSS/JavaScript frontend. It now provides 16 department-focused assistants, a searchable demo knowledge base, student/admin workflows, and independently saved conversations. It does **not** call an external AI service. Answers come from editable sample content and, when available, relevant text extracted from administrator-uploaded PDFs.

## Run locally (Windows PowerShell)

From the project directory, open two terminals.

**Terminal 1 — Flask API**

```powershell
cd backend
py -3.9 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

If `.venv` already exists, skip the `venv` creation command. The API starts at `http://127.0.0.1:5000`, initializes the SQLite database, safely adds the conversation assistant field to an older database, and seeds clearly identified sample content.

**Terminal 2 — static frontend**

```powershell
cd frontend
..\backend\.venv\Scripts\python.exe -m http.server 5500
```

Open `http://127.0.0.1:5500`. Keep both servers running. Register a student account on the site.

**Create an administrator** (run once from another terminal):

```powershell
cd backend
.\.venv\Scripts\python.exe -m flask --app run create-admin
```

Use the prompted credentials to sign in as an admin. There are no hard-coded demo credentials.

## Implemented features

- 16 assistant profiles: Attendance, Examination, Academic, Fees, Library, Hostel, Transport, Placement, Student Grievance, Student Services, Events & Activities, Campus Health, Sports, IT Support, Admission, and Academic Guidance.
- Separate saved conversations for each assistant; assistant-specific suggested prompts and clear/delete controls.
- Knowledge-base intent matching using TF-IDF and cosine similarity. The Student Services assistant can route a question to a relevant department; specialist assistants explain when a question belongs elsewhere.
- English, Hindi, and Telugu query detection with translated fallback responses. Successful knowledge-base answers remain in their curated language; Hindi/Telugu translation is not claimed.
- Browser speech recognition when the browser supports it.
- Global search across assistant knowledge and uploaded-document text.
- An attendance calculator using the configurable `DEMO_MIN_ATTENDANCE_PERCENT` (75 by default); its output is explicitly sample policy, not an official requirement.
- Administrator-only PDF text extraction and document management. Relevant extracted text is returned with its filename as a source.
- Student answer ratings/comments, student concern submission, administrator review and grievance status management.
- Editable assistant knowledge entries, categories, and announcements; an extractive local notice summarizer.
- Administrator account activation/role controls with a last-active-admin safeguard, feedback and grievance review, and aggregate usage charts by assistant.
- Searchable FAQs, published campus notices, recent chat activity, responsive mobile layout, and persistent light/dark theme.
- Session authentication, role checks for admin endpoints, CSRF protection on mutations, and ownership checks on student conversations.

## Data and limitations

- Seeded policies, service details, and knowledge-base answers are sample content, not verified information from a particular university. An administrator should replace or confirm them before institutional use.
- Personal attendance, official schedules, individual fees, library account availability, and payment processing are not connected. Do not enter payment details or sensitive personal records.
- PDF support extracts selectable text only; scanned/image-only documents require OCR, which is not included. Uploads are limited to 8 MB, 500 pages, and 300,000 extracted characters.
- The summarizer is a local extractive helper, not a generative AI model. Review its output before publishing.
- Speech recognition is browser-dependent and may use the browser's speech service.
- The dashboard displays published announcements; verified timed examination/assignment reminders require those real dates to be entered and maintained by an administrator.
- Feedback is collected for review; there is no automated model training or external AI API.

## Tests and production checks

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app run.py tests
```

The frontend is static and has no separate bundler/build step. Before deployment, run the tests, set a strong `SECRET_KEY`, set `FRONTEND_ORIGIN` to the exact HTTPS origin, use HTTPS/secure cookies, and serve Flask behind a production WSGI server. Do not expose the Flask development server publicly. Never commit `.env`, uploaded documents containing private information, or the SQLite database.

## College demonstration guide

1. Register/sign in as a student and show the 16 assistant cards, dark mode, and mobile-sized layout.
2. Open Attendance Assistant, ask about the minimum requirement, and run the calculator with (for example) 20 total / 15 attended classes. Point out the demo-policy disclaimer.
3. Use Student Services with “How do I get a bus pass?” to demonstrate routing, then ask a library question in Fees Assistant to demonstrate department boundaries.
4. Ask a question, revisit its assistant, and show separate saved history. Rate an answer and submit a sample student concern.
5. Sign in as an administrator. Add/edit a knowledge entry, publish an announcement, upload a non-sensitive text PDF, and review feedback/concerns. Ask the relevant assistant a question answered from the PDF and show its source filename.
6. Explain that all dates/policies shown are sample content and there is no external AI or payment service.

## Viva questions and short answers

**How does the chatbot select an answer?**  
It normalizes stored example questions, represents them with TF-IDF vectors, compares the student's query with cosine similarity, applies a confidence threshold, and searches only the selected assistant's category.

**How are the 16 assistants kept separate?**  
Each assistant has a stable slug. That slug is saved on each conversation and used to scope its knowledge and history; the assistant category is mapped separately so administrators can edit category labels.

**How does PDF question answering work?**  
An administrator uploads a PDF. The backend validates and extracts selectable text, ranks text paragraphs against the query, returns a relevant passage, and cites the document filename. It does not invent an answer when no relevant passage is found.

**How is administrator access protected?**  
Users authenticate through Flask-Login sessions. Admin endpoints check the user's role, mutating requests require a session CSRF token, and student conversation/document feedback access is scoped to the signed-in user.

**What would be needed for production use?**  
Approved university policies and schedules, secure deployment and backups, a managed identity/data policy, operational monitoring, OCR if required, and a reviewed AI integration only if the institution chooses to add one.
