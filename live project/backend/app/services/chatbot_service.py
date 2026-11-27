from app.models import Category, Conversation, KnowledgeBaseEntry, Message
from extensions import db
from .assistant_catalog import ASSISTANTS
from .assistant_service import OUT_OF_SCOPE, localized_fallback, retrieve_document_answer, route_question, search_query
from .nlp_service import nlp_service

FALLBACK = "I don't have a reliable answer for that in the sample knowledge base. Please check an official notice or contact the relevant student support office."

def answer(user, content, conversation_id, threshold, assistant_slug="general", language="en"):
    conversation = Conversation.query.filter_by(id=conversation_id, user_id=user.id, assistant_slug=assistant_slug).first() if conversation_id else None
    if conversation_id and not conversation: raise LookupError("Conversation not found.")
    if not conversation:
        conversation = Conversation(user_id=user.id, assistant_slug=assistant_slug, title=content[:72])
        db.session.add(conversation); db.session.flush()
    assistant = next((item for item in ASSISTANTS if item["slug"] == assistant_slug), None)
    category_id = None
    if assistant:
        category = Category.query.filter_by(slug=assistant["category_slug"]).first()
        if category:
            category_id = category.id
    query = search_query(content)
    document_result = retrieve_document_answer(assistant_slug, query) if assistant else None
    if assistant:
        entry_id, _score = nlp_service.match(query, threshold, category_id=category_id) if category_id else (None, 0.0)
    else:
        entry_id, _score = nlp_service.match(query, threshold)
    entry = db.session.get(KnowledgeBaseEntry, entry_id) if entry_id is not None else None
    if entry is not None and not entry.is_active:
        entry = None
    redirect = None
    if assistant and not document_result and not entry:
        routed_assistant = route_question(query)
        if routed_assistant and routed_assistant != assistant_slug:
            redirect = next((item for item in ASSISTANTS if item["slug"] == routed_assistant), None)
    db.session.add(Message(conversation_id=conversation.id, sender_type="user", content=content))
    if document_result:
        reply = document_result["content"]
    elif redirect:
        reply = OUT_OF_SCOPE.format(department=redirect["name"], current=assistant["name"])
    elif entry:
        reply = entry.answer
        if "{minimum_attendance}" in reply:
            from flask import current_app
            reply = reply.replace("{minimum_attendance}", str(current_app.config["DEMO_MIN_ATTENDANCE_PERCENT"]))
        if language != "en":
            reply = f"{reply}\n\nNote: sample answer text is currently in English; confirm details with your university."
    else:
        reply = localized_fallback(language) if assistant else FALLBACK
    assistant_message = Message(conversation_id=conversation.id, sender_type="assistant", content=reply, matched_entry_id=entry.id if entry else None)
    db.session.add(assistant_message)
    db.session.commit()
    related = []
    if entry:
        siblings = KnowledgeBaseEntry.query.filter(KnowledgeBaseEntry.category_id == entry.category_id, KnowledgeBaseEntry.id != entry.id, KnowledgeBaseEntry.is_active.is_(True)).limit(3)
        related = [candidate.examples[0].question for candidate in siblings if candidate.examples]
    return {"conversation_id": conversation.id, "message": {"id": assistant_message.id, "role": "assistant", "content": reply, "category": entry.category.name if entry else assistant["name"] if assistant else None, "sources": [document_result["source"]] if document_result else []}, "matched": bool(entry or document_result), "related_questions": related}
