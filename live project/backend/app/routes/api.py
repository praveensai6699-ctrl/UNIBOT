from io import BytesIO
import math
import re
from flask import Blueprint, current_app, jsonify, request, session
from flask_login import current_user, login_required, login_user, logout_user
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from werkzeug.utils import secure_filename
from app.models import AnswerFeedback, Announcement, Category, Conversation, KnowledgeBaseEntry, Message, QuestionExample, StudentGrievance, SupportRequest, UploadedDocument, User
from app.services.assistant_catalog import ASSISTANTS
from app.services.assistant_service import ASSISTANT_BY_SLUG, detect_language, route_question, summarize_notice
from app.services.chatbot_service import answer
from app.services.nlp_service import nlp_service
from extensions import db

api = Blueprint("api", __name__, url_prefix="/api/v1")

def ok(data=None, status=200): return jsonify(success=True, data=data if data is not None else {}), status
def fail(error, status=400): return jsonify(success=False, error=error), status
def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}
def csrf(): return session.setdefault("csrf_token", __import__("secrets").token_urlsafe(32))
def protect_csrf():
    if request.method in {"POST", "PUT", "DELETE"} and request.headers.get("X-CSRF-Token") != session.get("csrf_token"): return fail("Missing or invalid CSRF token.")
def admin_only():
    if not current_user.is_authenticated: return fail("Authentication required.", 401)
    if not current_user.is_admin: return fail("Administrator access required.", 403)

@api.before_request
def anti_csrf():
    response = protect_csrf()
    return response

@api.get("/csrf")
def get_csrf(): return ok({"token": csrf()})

@api.get("/support/faqs")
def public_faqs():
    entries = KnowledgeBaseEntry.query.filter_by(is_active=True).order_by(KnowledgeBaseEntry.category_id, KnowledgeBaseEntry.intent).all()
    return ok([{"category": entry.category.name, "category_slug": entry.category.slug, "intent": entry.intent, "answer": entry.answer, "examples": [example.question for example in entry.examples]} for entry in entries])

@api.post("/support/contact")
def support_contact():
    data = body()
    name = data.get("name", "").strip() if isinstance(data.get("name"), str) else ""
    email = data.get("email", "").strip().lower() if isinstance(data.get("email"), str) else ""
    topic = data.get("topic", "").strip() if isinstance(data.get("topic"), str) else ""
    message_text = data.get("message", "").strip() if isinstance(data.get("message"), str) else ""
    if not name or len(name) > 100 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 255 or not topic or len(topic) > 120 or not 10 <= len(message_text) <= 2000:
        return fail("Enter a name, valid email, topic, and message between 10 and 2000 characters.")
    support_request = SupportRequest(name=name, email=email, topic=topic, message=message_text)
    db.session.add(support_request)
    db.session.commit()
    return ok({"id": support_request.id}, 201)

@api.post("/auth/register")
def register():
    data = body()
    name, email, password = data.get("name"), data.get("email"), data.get("password")
    if not isinstance(name, str) or not isinstance(email, str) or not isinstance(password, str):
        return fail("Enter a name, valid email, and password of at least 8 characters.")
    name, email = name.strip(), email.strip().lower()
    if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(password) < 8: return fail("Enter a name, valid email, and password of at least 8 characters.")
    if User.query.filter_by(email=email).first(): return fail("An account already exists for that email.", 409)
    user = User(name=name[:100], email=email); user.set_password(password); db.session.add(user); db.session.commit(); login_user(user); csrf()
    return ok({"user": user.as_dict()}, 201)

@api.post("/auth/login")
def login():
    data = body(); email, password = data.get("email"), data.get("password")
    if not isinstance(email, str) or not isinstance(password, str): return fail("Invalid email or password.", 401)
    user = User.query.filter_by(email=email.strip().lower()).first()
    if not user or not user.is_active or not user.check_password(password): return fail("Invalid email or password.", 401)
    login_user(user); csrf(); return ok({"user": user.as_dict()})

@api.post("/auth/logout")
@login_required
def logout(): logout_user(); session.clear(); return ok()

@api.get("/auth/me")
def me(): return ok({"authenticated": current_user.is_authenticated, "user": current_user.as_dict() if current_user.is_authenticated else None, "csrf_token": csrf()})

@api.get("/student/dashboard")
@login_required
def dashboard():
    announcements = Announcement.query.filter_by(is_published=True).order_by(Announcement.created_at.desc()).limit(3).all()
    recent = Conversation.query.filter_by(user_id=current_user.id).order_by(Conversation.updated_at.desc()).limit(5).all()
    return ok({"user": current_user.as_dict(), "recent_conversations": [x.as_dict() for x in recent], "announcements": [x.as_dict() for x in announcements], "categories": [x.as_dict() for x in Category.query.all()]})

@api.get("/student/announcements")
@login_required
def student_announcements(): return ok([x.as_dict() for x in Announcement.query.filter_by(is_published=True).order_by(Announcement.created_at.desc()).all()])

@api.get("/student/profile")
@login_required
def profile(): return ok(current_user.as_dict())

@api.get("/chatbot/categories")
@login_required
def chatbot_categories(): return ok([x.as_dict() for x in Category.query.all()])

@api.get("/chatbot/suggestions")
@login_required
def suggestions(): return ok([x.question for x in QuestionExample.query.limit(6)])

@api.get("/assistants")
@login_required
def assistants():
    result = []
    for assistant in ASSISTANTS:
        category = Category.query.filter_by(slug=assistant["category_slug"]).first()
        item = dict(assistant)
        item["entry_count"] = KnowledgeBaseEntry.query.filter_by(category_id=category.id, is_active=True).count() if category else 0
        result.append(item)
    return ok(result)

@api.post("/assistants/route")
@login_required
def route_assistant():
    content = body().get("content")
    if not isinstance(content, str) or not content.strip():
        return fail("Enter a question to find the right assistant.")
    routed_slug = route_question(content.strip())
    assistant_slug = routed_slug or "student-services"
    assistant = ASSISTANT_BY_SLUG[assistant_slug]
    return ok({"assistant": assistant, "language": detect_language(content), "routed": routed_slug is not None})

@api.get("/assistants/search")
@login_required
def search_assistants():
    term = request.args.get("q", "").strip().lower()
    if len(term) < 2:
        return fail("Enter at least 2 characters to search.")
    terms = [word for word in re.findall(r"[\w-]+", term) if len(word) > 1]
    if not terms:
        return fail("Search must include letters or numbers.")
    results = []
    for entry in KnowledgeBaseEntry.query.filter_by(is_active=True).all():
        assistant_slug = next((item["slug"] for item in ASSISTANTS if item["category_slug"] == entry.category.slug), None)
        if assistant_slug is None:
            continue
        matched_examples = [example.question for example in entry.examples if term in example.question.lower() or all(word in example.question.lower() for word in terms)]
        if term in entry.intent.lower() or term in entry.answer.lower() or matched_examples:
            results.append({"assistant_slug": assistant_slug, "assistant_name": ASSISTANT_BY_SLUG[assistant_slug]["name"], "intent": entry.intent, "answer": entry.answer, "question": matched_examples[0] if matched_examples else entry.intent})
    for document in UploadedDocument.query.filter_by(is_active=True).all():
        document_text = document.extracted_text.lower()
        positions = [document_text.find(word) for word in terms]
        if not terms or any(position < 0 for position in positions):
            continue
        position = positions[0]
        start, end = max(0, position - 100), min(len(document.extracted_text), position + len(term) + 220)
        snippet = document.extracted_text[start:end].strip()
        assistant = ASSISTANT_BY_SLUG.get(document.assistant_slug)
        if assistant:
            results.append({"assistant_slug": assistant["slug"], "assistant_name": assistant["name"], "intent": f"Document: {document.filename}", "answer": snippet, "question": document.filename})
    return ok(results[:20])

@api.get("/assistants/<assistant_slug>/suggestions")
@login_required
def assistant_suggestions(assistant_slug):
    assistant = ASSISTANT_BY_SLUG.get(assistant_slug)
    if assistant is None:
        return fail("Assistant not found.", 404)
    category = Category.query.filter_by(slug=assistant["category_slug"]).first()
    if category is None:
        return ok([])
    return ok([example.question for entry in KnowledgeBaseEntry.query.filter_by(category_id=category.id, is_active=True).all() for example in entry.examples][:6])

@api.post("/assistants/<assistant_slug>/message")
@login_required
def assistant_message(assistant_slug):
    assistant = ASSISTANT_BY_SLUG.get(assistant_slug)
    if assistant is None:
        return fail("Assistant not found.", 404)
    data = body()
    content = data.get("content")
    if not isinstance(content, str) or not content.strip() or len(content.strip()) > 1000:
        return fail("A message between 1 and 1000 characters is required.")
    try:
        result = answer(current_user, content.strip(), data.get("conversation_id"), current_app.config["NLP_THRESHOLD"], assistant_slug, data.get("language") or detect_language(content))
    except LookupError:
        return fail("Conversation not found for this assistant.", 404)
    return ok(result)

@api.get("/assistants/<assistant_slug>/conversations")
@login_required
def assistant_conversations(assistant_slug):
    if assistant_slug not in ASSISTANT_BY_SLUG:
        return fail("Assistant not found.", 404)
    items = Conversation.query.filter_by(user_id=current_user.id, assistant_slug=assistant_slug).order_by(Conversation.updated_at.desc()).all()
    return ok([item.as_dict() for item in items])

@api.route("/assistants/<assistant_slug>/conversations/<int:conversation_id>", methods=["GET", "DELETE"])
@login_required
def assistant_conversation(assistant_slug, conversation_id):
    if assistant_slug not in ASSISTANT_BY_SLUG:
        return fail("Assistant not found.", 404)
    item = Conversation.query.filter_by(id=conversation_id, user_id=current_user.id, assistant_slug=assistant_slug).first()
    if not item:
        return fail("Conversation not found for this assistant.", 404)
    if request.method == "DELETE":
        db.session.delete(item)
        db.session.commit()
        return ok()
    return ok(item.as_dict(include_messages=True))

@api.post("/student/attendance/calculate")
@login_required
def calculate_attendance():
    data = body()
    total, attended = data.get("total_classes"), data.get("attended_classes")
    if not isinstance(total, int) or isinstance(total, bool) or not isinstance(attended, int) or isinstance(attended, bool) or total < 1 or attended < 0 or attended > total or total > 100000:
        return fail("Enter a total class count and an attended count between 0 and the total.")
    threshold_percent = current_app.config["DEMO_MIN_ATTENDANCE_PERCENT"]
    if not 0 < threshold_percent <= 100:
        return fail("The configured demonstration attendance threshold must be greater than 0 and no more than 100 percent.", 500)
    threshold = threshold_percent / 100
    percentage = attended / total * 100
    classes_needed = max(0, math.ceil((threshold * total - attended) / (1 - threshold))) if 0 < threshold < 1 else None
    return ok({"total_classes": total, "attended_classes": attended, "percentage": round(percentage, 2), "demo_threshold_percent": threshold_percent, "at_or_above_demo_threshold": percentage >= threshold_percent, "additional_consecutive_attendances_to_reach_threshold": classes_needed, "disclaimer": "Calculator uses a configurable demonstration threshold, not verified university policy."})

@api.post("/student/feedback")
@login_required
def submit_feedback():
    data = body()
    message_id, rating = data.get("message_id"), data.get("rating")
    comment = data.get("comment", "")
    if not isinstance(message_id, int) or isinstance(message_id, bool) or not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5 or not isinstance(comment, str) or len(comment) > 1000:
        return fail("Provide a chatbot answer, a 1–5 rating, and an optional comment up to 1000 characters.")
    message = Message.query.join(Conversation).filter(Message.id == message_id, Conversation.user_id == current_user.id, Message.sender_type == "assistant").first()
    if message is None:
        return fail("Chatbot answer not found.", 404)
    feedback = AnswerFeedback.query.filter_by(message_id=message.id).first()
    if feedback is None:
        feedback = AnswerFeedback(message_id=message.id, user_id=current_user.id)
        db.session.add(feedback)
    feedback.rating, feedback.comment = rating, comment.strip()
    db.session.commit()
    return ok(feedback.as_dict(), 201)

@api.post("/student/grievances")
@login_required
def submit_grievance():
    data = body()
    subject, details = data.get("subject"), data.get("details")
    if not isinstance(subject, str) or not subject.strip() or len(subject.strip()) > 180 or not isinstance(details, str) or not 20 <= len(details.strip()) <= 5000:
        return fail("Enter a subject and details between 20 and 5000 characters.")
    item = StudentGrievance(user_id=current_user.id, subject=subject.strip(), details=details.strip())
    db.session.add(item)
    db.session.commit()
    return ok(item.as_dict(), 201)

@api.post("/chatbot/message")
@login_required
def chatbot_message():
    data = body(); content = data.get("content")
    if not isinstance(content, str): return fail("A message between 1 and 1000 characters is required.")
    content = content.strip()
    if not content or len(content) > 1000: return fail("A message between 1 and 1000 characters is required.")
    try: return ok(answer(current_user, content, data.get("conversation_id"), current_app.config["NLP_THRESHOLD"]))
    except LookupError: return fail("Conversation not found.", 404)

@api.route("/conversations", methods=["GET", "POST"])
@login_required
def conversations():
    if request.method == "GET": return ok([x.as_dict() for x in Conversation.query.filter_by(user_id=current_user.id).order_by(Conversation.updated_at.desc()).all()])
    conversation = Conversation(user_id=current_user.id, title=body().get("title", "New conversation")[:120]); db.session.add(conversation); db.session.commit(); return ok(conversation.as_dict(), 201)

@api.route("/conversations/<int:conversation_id>", methods=["GET", "DELETE"])
@login_required
def conversation(conversation_id):
    item = Conversation.query.filter_by(id=conversation_id, user_id=current_user.id).first()
    if not item: return fail("Conversation not found.", 404)
    if request.method == "DELETE": db.session.delete(item); db.session.commit(); return ok()
    return ok(item.as_dict(include_messages=True))

@api.get("/admin/analytics/overview")
def analytics():
    denied = admin_only()
    if denied: return denied
    average_rating = db.session.query(db.func.avg(AnswerFeedback.rating)).scalar()
    return ok({"students": User.query.filter_by(role="student").count(), "conversations": Conversation.query.count(), "questions": Message.query.filter_by(sender_type="user").count(), "knowledge_base_entries": KnowledgeBaseEntry.query.count(), "unmatched_questions": Message.query.filter_by(sender_type="assistant", matched_entry_id=None).count(), "documents": UploadedDocument.query.filter_by(is_active=True).count(), "feedback_submissions": AnswerFeedback.query.count(), "average_feedback_rating": round(average_rating, 2) if average_rating is not None else 0})

@api.get("/admin/analytics/assistants")
def assistant_analytics():
    denied = admin_only()
    if denied: return denied
    return ok([{"slug": assistant["slug"], "name": assistant["name"], "conversation_count": Conversation.query.filter_by(assistant_slug=assistant["slug"]).count()} for assistant in ASSISTANTS])

@api.get("/admin/support/requests")
def support_requests():
    denied = admin_only()
    if denied: return denied
    items = SupportRequest.query.order_by(SupportRequest.created_at.desc()).limit(100).all()
    return ok([item.as_dict() for item in items])

@api.route("/admin/documents", methods=["GET", "POST"])
def admin_documents():
    denied = admin_only()
    if denied: return denied
    if request.method == "GET":
        items = UploadedDocument.query.order_by(UploadedDocument.created_at.desc()).all()
        return ok([item.as_dict() for item in items])
    assistant_slug = request.form.get("assistant_slug", "")
    uploaded = request.files.get("document")
    if assistant_slug not in ASSISTANT_BY_SLUG or uploaded is None or not uploaded.filename:
        return fail("Choose an assistant and a PDF document.")
    filename = secure_filename(uploaded.filename)
    if not filename.lower().endswith(".pdf"):
        return fail("Only PDF documents are supported.")
    content = uploaded.read(8 * 1024 * 1024 + 1)
    if len(content) > 8 * 1024 * 1024:
        return fail("PDF documents must be 8 MB or smaller.", 413)
    if not content.startswith(b"%PDF-"):
        return fail("The uploaded file is not a valid PDF.")
    try:
        reader = PdfReader(BytesIO(content), strict=False)
        if reader.is_encrypted:
            return fail("Password-protected PDFs are not supported.")
        if len(reader.pages) > 500:
            return fail("PDFs are limited to 500 pages.")
        text_parts = []
        character_count = 0
        for page in reader.pages:
            remaining = 300000 - character_count
            if remaining <= 0:
                break
            page_text = page.extract_text() or ""
            text_parts.append(page_text[:remaining])
            character_count += min(len(page_text), remaining)
        extracted = "\n\n".join(text_parts).strip()
    except (PdfReadError, ValueError):
        return fail("The PDF could not be read.")
    if not extracted:
        return fail("No selectable text was found. Scanned PDFs require OCR and are not supported.")
    item = UploadedDocument(assistant_slug=assistant_slug, filename=filename[:255], extracted_text=extracted, uploaded_by=current_user.id)
    db.session.add(item)
    db.session.commit()
    return ok(item.as_dict(), 201)

@api.delete("/admin/documents/<int:document_id>")
def delete_admin_document(document_id):
    denied = admin_only()
    if denied: return denied
    item = db.session.get(UploadedDocument, document_id)
    if item is None:
        return fail("Document not found.", 404)
    db.session.delete(item)
    db.session.commit()
    return ok()

@api.get("/admin/feedback")
def admin_feedback():
    denied = admin_only()
    if denied: return denied
    items = AnswerFeedback.query.order_by(AnswerFeedback.created_at.desc()).limit(200).all()
    return ok([dict(item.as_dict(), student=item.user.name, answer=item.message.content, comment=item.comment) for item in items])

@api.get("/admin/grievances")
def admin_grievances():
    denied = admin_only()
    if denied: return denied
    items = StudentGrievance.query.order_by(StudentGrievance.created_at.desc()).limit(200).all()
    return ok([dict(item.as_dict(), student=item.user.name, email=item.user.email) for item in items])

@api.put("/admin/grievances/<int:grievance_id>")
def update_grievance(grievance_id):
    denied = admin_only()
    if denied: return denied
    item = db.session.get(StudentGrievance, grievance_id)
    if item is None:
        return fail("Grievance not found.", 404)
    status = body().get("status")
    if not isinstance(status, str) or status not in {"received", "in_review", "resolved", "closed"}:
        return fail("Choose a valid grievance status.")
    item.status = status
    db.session.commit()
    return ok(item.as_dict())

@api.route("/admin/categories", methods=["GET", "POST"])
def categories():
    denied = admin_only()
    if denied: return denied
    if request.method == "GET": return ok([x.as_dict() for x in Category.query.order_by(Category.name).all()])
    data = body(); name = data.get("name", "").strip(); slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not name or Category.query.filter((Category.name == name) | (Category.slug == slug)).first(): return fail("A unique category name is required.")
    item = Category(name=name, slug=slug, description=data.get("description", "")[:255]); db.session.add(item); db.session.commit(); return ok(item.as_dict(), 201)

@api.route("/admin/categories/<int:category_id>", methods=["PUT", "DELETE"])
def category_item(category_id):
    denied = admin_only()
    if denied: return denied
    item = db.session.get(Category, category_id)
    if not item: return fail("Category not found.", 404)
    if request.method == "DELETE":
        if item.entries: return fail("Delete or reassign this category's knowledge-base entries first.", 409)
        db.session.delete(item); db.session.commit(); return ok()
    data = body(); name = data.get("name", item.name).strip(); slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    duplicate = Category.query.filter(Category.id != item.id, (Category.name == name) | (Category.slug == slug)).first()
    if not name or duplicate: return fail("A unique category name is required.")
    item.name, item.slug, item.description = name, slug, data.get("description", item.description)[:255]; db.session.commit(); return ok(item.as_dict())

@api.route("/admin/knowledge-base", methods=["GET", "POST"])
def knowledge_base():
    denied = admin_only()
    if denied: return denied
    if request.method == "GET":
        search = request.args.get("q", "").strip(); query = KnowledgeBaseEntry.query
        if search: query = query.filter(KnowledgeBaseEntry.intent.ilike(f"%{search}%"))
        return ok([x.as_dict() for x in query.order_by(KnowledgeBaseEntry.intent).all()])
    data = body(); category = db.session.get(Category, data.get("category_id")); intent = data.get("intent", "").strip(); answer_text = data.get("answer", "").strip(); examples = data.get("examples", [])
    if not category or not intent or not answer_text or not isinstance(examples, list) or not examples: return fail("Category, intent, answer and one example are required.")
    entry = KnowledgeBaseEntry(category=category, intent=intent, answer=answer_text, source_reference=data.get("source_reference", "Sample content — verify with your institution."), is_active=bool(data.get("is_active", True)))
    entry.examples = [QuestionExample(question=str(x)[:500]) for x in examples if str(x).strip()]
    db.session.add(entry); db.session.commit(); nlp_service.refresh(); return ok(entry.as_dict(), 201)

@api.route("/admin/knowledge-base/<int:entry_id>", methods=["GET", "PUT", "DELETE"])
def knowledge_base_entry(entry_id):
    denied = admin_only()
    if denied: return denied
    entry = db.session.get(KnowledgeBaseEntry, entry_id)
    if not entry: return fail("Knowledge-base entry not found.", 404)
    if request.method == "GET": return ok(entry.as_dict())
    if request.method == "DELETE": db.session.delete(entry); db.session.commit(); nlp_service.refresh(); return ok()
    data = body()
    for key in ("intent", "answer", "source_reference", "is_active"):
        if key in data: setattr(entry, key, data[key])
    if "category_id" in data and db.session.get(Category, data["category_id"]): entry.category_id = data["category_id"]
    if "examples" in data and isinstance(data["examples"], list): entry.examples = [QuestionExample(question=str(x)[:500]) for x in data["examples"] if str(x).strip()]
    db.session.commit(); nlp_service.refresh(); return ok(entry.as_dict())

@api.route("/admin/announcements", methods=["GET", "POST"])
def admin_announcements():
    denied = admin_only()
    if denied: return denied
    if request.method == "GET": return ok([x.as_dict() for x in Announcement.query.order_by(Announcement.created_at.desc()).all()])
    data = body(); title, content = data.get("title", "").strip(), data.get("content", "").strip()
    if not title or not content: return fail("Title and content are required.")
    item = Announcement(title=title[:180], content=content, is_published=bool(data.get("is_published", False))); db.session.add(item); db.session.commit(); return ok(item.as_dict(), 201)

@api.route("/admin/announcements/<int:announcement_id>", methods=["PUT", "DELETE"])
def announcement_item(announcement_id):
    denied = admin_only()
    if denied: return denied
    item = db.session.get(Announcement, announcement_id)
    if not item: return fail("Announcement not found.", 404)
    if request.method == "DELETE": db.session.delete(item); db.session.commit(); return ok()
    data = body(); item.title = data.get("title", item.title).strip()[:180]; item.content = data.get("content", item.content).strip(); item.is_published = bool(data.get("is_published", item.is_published))
    if not item.title or not item.content: return fail("Title and content are required.")
    db.session.commit(); return ok(item.as_dict())

@api.post("/admin/announcements/<int:announcement_id>/summarize")
def summarize_announcement(announcement_id):
    denied = admin_only()
    if denied: return denied
    item = db.session.get(Announcement, announcement_id)
    if item is None:
        return fail("Announcement not found.", 404)
    return ok({"summary": summarize_notice(item.content), "method": "local extractive summary", "notice": item.title})

@api.get("/admin/users")
def users():
    denied = admin_only()
    if denied: return denied
    return ok([x.as_dict() for x in User.query.order_by(User.created_at.desc()).all()])

@api.put("/admin/users/<int:user_id>/status")
def user_status(user_id):
    denied = admin_only()
    if denied: return denied
    item = db.session.get(User, user_id)
    if not item: return fail("User not found.", 404)
    active = body().get("is_active")
    if not isinstance(active, bool): return fail("Account status must be enabled or disabled.")
    if item.is_admin and not active and User.query.filter_by(role="admin", is_active=True).count() <= 1: return fail("The last active administrator cannot be disabled.", 409)
    item.is_active = active; db.session.commit(); return ok(item.as_dict())

@api.put("/admin/users/<int:user_id>/role")
def user_role(user_id):
    denied = admin_only()
    if denied: return denied
    item = db.session.get(User, user_id)
    if item is None:
        return fail("User not found.", 404)
    role = body().get("role")
    if not isinstance(role, str) or role not in {"student", "admin"}:
        return fail("Role must be student or admin.")
    if item.role == "admin" and item.is_active and role != "admin" and User.query.filter_by(role="admin", is_active=True).count() <= 1:
        return fail("The last active administrator cannot be demoted.", 409)
    item.role = role
    db.session.commit()
    return ok(item.as_dict())
