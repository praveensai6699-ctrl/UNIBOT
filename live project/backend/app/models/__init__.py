from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from extensions import db

def now(): return datetime.now(timezone.utc)

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    conversations = db.relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)
    @property
    def is_admin(self): return self.role == "admin"
    def as_dict(self): return {"id": self.id, "name": self.name, "email": self.email, "role": self.role, "is_active": self.is_active}

class Category(db.Model):
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    slug = db.Column(db.String(80), nullable=False, unique=True, index=True)
    description = db.Column(db.String(255), default="")
    entries = db.relationship("KnowledgeBaseEntry", back_populates="category", cascade="all, delete-orphan")
    def as_dict(self): return {"id": self.id, "name": self.name, "slug": self.slug, "description": self.description, "entry_count": len(self.entries)}

class KnowledgeBaseEntry(db.Model):
    __tablename__ = "knowledge_base_entries"
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False, index=True)
    intent = db.Column(db.String(120), nullable=False, unique=True)
    answer = db.Column(db.Text, nullable=False)
    source_reference = db.Column(db.String(255), default="Sample content — verify with your institution.")
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now, nullable=False)
    category = db.relationship("Category", back_populates="entries")
    examples = db.relationship("QuestionExample", back_populates="entry", cascade="all, delete-orphan")
    def as_dict(self): return {"id": self.id, "category_id": self.category_id, "category": self.category.name, "intent": self.intent, "answer": self.answer, "source_reference": self.source_reference, "is_active": self.is_active, "examples": [x.question for x in self.examples]}

class QuestionExample(db.Model):
    __tablename__ = "question_examples"
    id = db.Column(db.Integer, primary_key=True)
    entry_id = db.Column(db.Integer, db.ForeignKey("knowledge_base_entries.id"), nullable=False, index=True)
    question = db.Column(db.String(500), nullable=False)
    entry = db.relationship("KnowledgeBaseEntry", back_populates="examples")

class Conversation(db.Model):
    __tablename__ = "conversations"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    assistant_slug = db.Column(db.String(80), nullable=False, default="general", index=True)
    title = db.Column(db.String(120), nullable=False, default="New conversation")
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now, nullable=False, index=True)
    user = db.relationship("User", back_populates="conversations")
    messages = db.relationship("Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")
    def as_dict(self, include_messages=False):
        result = {"id": self.id, "title": self.title, "assistant_slug": self.assistant_slug, "created_at": self.created_at.isoformat(), "updated_at": self.updated_at.isoformat(), "message_count": len(self.messages)}
        if include_messages: result["messages"] = [x.as_dict() for x in self.messages]
        return result

class Message(db.Model):
    __tablename__ = "messages"
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id"), nullable=False, index=True)
    sender_type = db.Column(db.String(12), nullable=False)
    content = db.Column(db.Text, nullable=False)
    matched_entry_id = db.Column(db.Integer, db.ForeignKey("knowledge_base_entries.id"))
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    conversation = db.relationship("Conversation", back_populates="messages")
    def as_dict(self): return {"id": self.id, "role": self.sender_type, "content": self.content, "created_at": self.created_at.isoformat()}

class Announcement(db.Model):
    __tablename__ = "announcements"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    content = db.Column(db.Text, nullable=False)
    is_published = db.Column(db.Boolean, default=False, nullable=False, index=True)
    publish_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now, nullable=False)
    def as_dict(self): return {"id": self.id, "title": self.title, "content": self.content, "is_published": self.is_published, "publish_at": self.publish_at.isoformat() if self.publish_at else None}

class SupportRequest(db.Model):
    __tablename__ = "support_requests"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    topic = db.Column(db.String(120), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="new", index=True)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    def as_dict(self):
        return {"id": self.id, "name": self.name, "email": self.email, "topic": self.topic, "message": self.message, "status": self.status, "created_at": self.created_at.isoformat()}

class UploadedDocument(db.Model):
    __tablename__ = "uploaded_documents"
    id = db.Column(db.Integer, primary_key=True)
    assistant_slug = db.Column(db.String(80), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    extracted_text = db.Column(db.Text, nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    def as_dict(self):
        return {"id": self.id, "assistant_slug": self.assistant_slug, "filename": self.filename, "characters": len(self.extracted_text), "is_active": self.is_active, "created_at": self.created_at.isoformat()}

class AnswerFeedback(db.Model):
    __tablename__ = "answer_feedback"
    id = db.Column(db.Integer, primary_key=True)
    message_id = db.Column(db.Integer, db.ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(1000), nullable=False, default="")
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    message = db.relationship("Message")
    user = db.relationship("User")
    def as_dict(self):
        return {"id": self.id, "message_id": self.message_id, "user_id": self.user_id, "rating": self.rating, "comment": self.comment, "assistant_slug": self.message.conversation.assistant_slug, "created_at": self.created_at.isoformat()}

class StudentGrievance(db.Model):
    __tablename__ = "student_grievances"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    subject = db.Column(db.String(180), nullable=False)
    details = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="received", index=True)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    user = db.relationship("User")
    def as_dict(self):
        return {"id": self.id, "subject": self.subject, "details": self.details, "status": self.status, "created_at": self.created_at.isoformat()}
