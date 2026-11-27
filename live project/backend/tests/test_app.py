from conftest import csrf
from io import BytesIO
from sqlalchemy import inspect, text
from app.models import AnswerFeedback, Category, KnowledgeBaseEntry, QuestionExample, StudentGrievance, SupportRequest, User
from app.services.migrations import migrate_schema
from app.services.nlp_service import nlp_service
from app.services.seed import seed_database
from extensions import db

def pdf_with_text(text_value):
    stream = f"BT /F1 12 Tf 72 720 Td ({text_value}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, content in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode() + content + b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode())
    return bytes(output)

def login_as_admin(client, email):
    admin = User(name="Administrator", email=email, role="admin")
    admin.set_password("long-password")
    db.session.add(admin)
    db.session.commit()
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf(client)})
    client.post("/api/v1/auth/login", json={"email": email, "password": "long-password"}, headers={"X-CSRF-Token": csrf(client)})
    return {"X-CSRF-Token": csrf(client)}

def test_registration_and_login_state(student):
    client, response = student
    assert response.status_code == 201
    assert client.get("/api/v1/auth/me").get_json()["data"]["authenticated"] is True

def test_chatbot_persists_and_matches(student):
    client, _ = student
    nlp_service.refresh()
    db.session.remove()
    response = client.post("/api/v1/chatbot/message", json={"content":"When will exams begin?"}, headers={"X-CSRF-Token":csrf(client)})
    data = response.get_json()["data"]
    assert response.status_code == 200 and data["matched"] is True
    history = client.get(f"/api/v1/conversations/{data['conversation_id']}").get_json()["data"]
    assert len(history["messages"]) == 2

def test_unknown_question_falls_back(student):
    client, _ = student
    data = client.post("/api/v1/chatbot/message", json={"content":"Can you reserve a spaceship parking bay?"}, headers={"X-CSRF-Token":csrf(client)}).get_json()["data"]
    assert data["matched"] is False

def test_conversation_ownership(app, student):
    client, _ = student
    reply = client.post("/api/v1/chatbot/message", json={"content":"library rules"}, headers={"X-CSRF-Token":csrf(client)}).get_json()["data"]
    with app.app_context():
        user = User(name="Other", email="other@example.test"); user.set_password("long-password"); db.session.add(user); db.session.commit()
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token":csrf(client)})
    client.post("/api/v1/auth/login", json={"email":"other@example.test","password":"long-password"}, headers={"X-CSRF-Token":csrf(client)})
    assert client.get(f"/api/v1/conversations/{reply['conversation_id']}").status_code == 404

def test_admin_route_rejects_student(student):
    client, _ = student
    assert client.get("/api/v1/admin/analytics/overview").status_code == 403
    assert client.get("/api/v1/admin/analytics/assistants").status_code == 403
    assert client.get("/api/v1/admin/documents").status_code == 403

def test_seeded_support_topics_match_questions(student):
    client, _ = student
    expected = {"Admissions", "Courses & Academics", "Examinations", "Fees", "Attendance", "Timetable", "Library", "Hostel", "Technical Support", "General FAQs"}
    assert expected <= {category.name for category in Category.query.all()}
    examples = {
        "admissions": ("how do I apply for admission", "Admissions"),
        "courses": ("how do I choose my courses", "Courses & Academics"),
        "examinations": ("when will exams begin", "Examinations"),
        "fees": ("how do I pay fees", "Fees"),
        "attendance": ("minimum attendance required", "Attendance"),
        "timetable": ("where can I find my class timetable", "Timetable"),
        "library": ("how to borrow books", "Library"),
        "hostel": ("how do I apply for hostel accommodation", "Hostel"),
        "technical": ("I cannot log in to the student portal", "Technical Support"),
        "general": ("who should I contact for help", "General FAQs"),
    }
    for question, expected_category in examples.values():
        response = client.post("/api/v1/chatbot/message", json={"content": question}, headers={"X-CSRF-Token": csrf(client)})
        data = response.get_json()["data"]
        assert response.status_code == 200 and data["matched"] is True
        assert data["message"]["category"] == expected_category

def test_seed_upgrades_legacy_calendar_without_losing_entry(app):
    with app.app_context():
        legacy = Category(name="Academic calendar", slug="academic-calendar")
        entry = KnowledgeBaseEntry(category=legacy, intent="Old calendar guidance", answer="Use the official calendar.")
        entry.examples = [QuestionExample(question="where is the calendar")]
        db.session.add(legacy)
        db.session.commit()
        seed_database()
        moved = KnowledgeBaseEntry.query.filter_by(intent="Old calendar guidance").first()
        assert Category.query.filter_by(slug="academic-calendar").first() is None
        assert moved is not None and moved.category.slug == "courses-academics"

def test_support_contact_validates_and_persists(student):
    client, _ = student
    headers = {"X-CSRF-Token": csrf(client)}
    invalid = client.post("/api/v1/support/contact", json={"name": "Student", "email": "not-an-email", "topic": "Fees", "message": "Please help me."}, headers=headers)
    assert invalid.status_code == 400
    response = client.post("/api/v1/support/contact", json={"name": "Student", "email": "student@example.test", "topic": "Fees", "message": "Could you clarify the payment process?"}, headers=headers)
    assert response.status_code == 201
    assert SupportRequest.query.count() == 1
    assert client.get("/api/v1/admin/support/requests").status_code == 403
    with db.session.begin_nested():
        admin = User(name="Administrator", email="admin@example.test", role="admin")
        admin.set_password("long-password")
        db.session.add(admin)
        db.session.flush()
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf(client)})
    client.post("/api/v1/auth/login", json={"email": "admin@example.test", "password": "long-password"}, headers={"X-CSRF-Token": csrf(client)})
    requests = client.get("/api/v1/admin/support/requests")
    assert requests.status_code == 200 and len(requests.get_json()["data"]) == 1

def test_student_can_clear_owned_conversation(student):
    client, _ = student
    response = client.post("/api/v1/chatbot/message", json={"content": "library rules"}, headers={"X-CSRF-Token": csrf(client)})
    conversation_id = response.get_json()["data"]["conversation_id"]
    deleted = client.delete(f"/api/v1/conversations/{conversation_id}", headers={"X-CSRF-Token": csrf(client)})
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/conversations/{conversation_id}").status_code == 404

def test_malformed_public_input_returns_validation_error(student):
    client, _ = student
    headers = {"X-CSRF-Token": csrf(client)}
    response = client.post("/api/v1/chatbot/message", json={"content": ["not", "text"]}, headers=headers)
    assert response.status_code == 400
    assert client.post("/api/v1/auth/login", json={"email": [], "password": None}, headers=headers).status_code == 401

def test_sixteen_assistants_and_scoped_chat_history(student):
    client, _ = student
    assistants = client.get("/api/v1/assistants").get_json()["data"]
    assert len(assistants) == 16
    for assistant in assistants:
        suggestions = client.get(f"/api/v1/assistants/{assistant['slug']}/suggestions").get_json()["data"]
        assert suggestions, f"{assistant['slug']} needs department-specific suggestions"
    headers = {"X-CSRF-Token": csrf(client)}
    attendance = client.post("/api/v1/assistants/attendance/message", json={"content": "what is the minimum attendance requirement"}, headers=headers).get_json()["data"]
    exam = client.post("/api/v1/assistants/examinations/message", json={"content": "how do I get my hall ticket"}, headers=headers).get_json()["data"]
    assert attendance["matched"] is True
    assert "75%" in attendance["message"]["content"]
    assert len(client.get("/api/v1/assistants/attendance/conversations").get_json()["data"]) == 1
    assert len(client.get("/api/v1/assistants/examinations/conversations").get_json()["data"]) == 1
    assert attendance["conversation_id"] != exam["conversation_id"]

def test_department_mismatch_redirects_and_global_router(student):
    client, _ = student
    headers = {"X-CSRF-Token": csrf(client)}
    response = client.post("/api/v1/assistants/fees/message", json={"content": "When does the library open?"}, headers=headers).get_json()["data"]
    assert response["matched"] is False
    assert "Library Assistant" in response["message"]["content"]
    routed = client.post("/api/v1/assistants/route", json={"content": "How do I get my bus pass?"}, headers=headers).get_json()["data"]
    assert routed["routed"] is True and routed["assistant"]["slug"] == "transport"

def test_global_search_matches_multiword_questions(student):
    client, _ = student
    results = client.get("/api/v1/assistants/search?q=library%20hours").get_json()["data"]
    assert results
    assert results[0]["assistant_slug"] == "library"

def test_attendance_calculator_validates_and_marks_demo_policy(student):
    client, _ = student
    headers = {"X-CSRF-Token": csrf(client)}
    result = client.post("/api/v1/student/attendance/calculate", json={"total_classes": 20, "attended_classes": 15}, headers=headers)
    assert result.status_code == 200
    data = result.get_json()["data"]
    assert data["percentage"] == 75
    assert data["at_or_above_demo_threshold"] is True
    assert "not verified" in data["disclaimer"]
    assert client.post("/api/v1/student/attendance/calculate", json={"total_classes": 0, "attended_classes": 0}, headers=headers).status_code == 400

def test_feedback_and_grievance_persist_with_student_ownership(app, student):
    client, _ = student
    headers = {"X-CSRF-Token": csrf(client)}
    reply = client.post("/api/v1/assistants/library/message", json={"content": "library opening hours"}, headers=headers).get_json()["data"]
    feedback = client.post("/api/v1/student/feedback", json={"message_id": reply["message"]["id"], "rating": 5, "comment": "Helpful"}, headers=headers)
    grievance = client.post("/api/v1/student/grievances", json={"subject": "Access issue", "details": "I cannot access the student service portal and need assistance."}, headers=headers)
    assert feedback.status_code == 201 and AnswerFeedback.query.count() == 1
    assert grievance.status_code == 201 and StudentGrievance.query.count() == 1
    assert client.get("/api/v1/admin/feedback").status_code == 403
    assert client.get("/api/v1/admin/grievances").status_code == 403
    admin_headers = login_as_admin(client, "review-admin@example.test")
    reviewed = client.get("/api/v1/admin/grievances")
    assert reviewed.status_code == 200 and reviewed.get_json()["data"][0]["student"] == "Student"
    grievance_id = reviewed.get_json()["data"][0]["id"]
    assert client.put(f"/api/v1/admin/grievances/{grievance_id}", json={"status": "in_review"}, headers=admin_headers).status_code == 200
    assert client.put(f"/api/v1/admin/grievances/{grievance_id}", json={"status": []}, headers=admin_headers).status_code == 400
    assert client.get("/api/v1/admin/feedback").status_code == 200

def test_pdf_document_upload_and_cited_chat_answer(student):
    client, _ = student
    headers = login_as_admin(client, "pdf-admin@example.test")
    uploaded = client.post("/api/v1/admin/documents", data={"assistant_slug": "library", "document": (BytesIO(pdf_with_text("Library quiet study spaces close at nine PM each day.")), "Library guide.pdf")}, headers=headers, content_type="multipart/form-data")
    assert uploaded.status_code == 201
    malformed = client.post("/api/v1/admin/documents", data={"assistant_slug": "library", "document": (BytesIO(b"not a PDF"), "guide.pdf")}, headers=headers, content_type="multipart/form-data")
    assert malformed.status_code == 400
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf(client)})
    client.post("/api/v1/auth/login", json={"email": "student@example.test", "password": "long-password"}, headers={"X-CSRF-Token": csrf(client)})
    headers = {"X-CSRF-Token": csrf(client)}
    result = client.post("/api/v1/assistants/library/message", json={"content": "When do quiet study spaces close?"}, headers=headers).get_json()["data"]
    assert result["matched"] is True
    assert result["message"]["sources"] == ["Library_guide.pdf"]
    invalid = client.post("/api/v1/admin/documents", data={"assistant_slug": "library", "document": (BytesIO(b"not a PDF"), "guide.pdf")}, headers=headers, content_type="multipart/form-data")
    assert invalid.status_code == 403

def test_admin_knowledge_and_announcement_crud(student):
    client, _ = student
    headers = login_as_admin(client, "crud-admin@example.test")
    assistant_usage = client.get("/api/v1/admin/analytics/assistants")
    assert assistant_usage.status_code == 200 and len(assistant_usage.get_json()["data"]) == 16
    admin = User.query.filter_by(email="crud-admin@example.test").first()
    student_user = User.query.filter_by(email="student@example.test").first()
    assert client.put(f"/api/v1/admin/users/{admin.id}/role", json={"role": "student"}, headers=headers).status_code == 409
    assert client.put(f"/api/v1/admin/users/{student_user.id}/role", json={"role": "admin"}, headers=headers).status_code == 200
    category = Category.query.filter_by(slug="placement").first()
    created = client.post("/api/v1/admin/knowledge-base", json={"category_id": category.id, "intent": "Placement test entry", "answer": "A demo response.", "examples": ["placement test question"]}, headers=headers)
    assert created.status_code == 201
    entry_id = created.get_json()["data"]["id"]
    updated = client.put(f"/api/v1/admin/knowledge-base/{entry_id}", json={"answer": "Updated demo response."}, headers=headers)
    assert updated.status_code == 200 and updated.get_json()["data"]["answer"] == "Updated demo response."
    assert client.delete(f"/api/v1/admin/knowledge-base/{entry_id}", headers=headers).status_code == 200
    notice = client.post("/api/v1/admin/announcements", json={"title": "Sample notice", "content": "The campus office opens Monday. Bring your student ID. Check the official website for more information.", "is_published": True}, headers=headers)
    assert notice.status_code == 201
    notice_id = notice.get_json()["data"]["id"]
    summary = client.post(f"/api/v1/admin/announcements/{notice_id}/summarize", json={}, headers=headers).get_json()["data"]
    assert summary["summary"] and summary["method"] == "local extractive summary"
    assert client.put(f"/api/v1/admin/announcements/{notice_id}", json={"title": "Updated sample notice"}, headers=headers).status_code == 200
    assert client.delete(f"/api/v1/admin/announcements/{notice_id}", headers=headers).status_code == 200

def test_legacy_conversation_schema_migration(app):
    with app.app_context():
        db.drop_all()
        db.session.execute(text("CREATE TABLE conversations (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, title VARCHAR(120) NOT NULL, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"))
        db.session.execute(text("INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (1, 1, 'Old chat', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        db.session.commit()
        migrate_schema()
        columns = {column["name"] for column in inspect(db.engine).get_columns("conversations")}
        assert "assistant_slug" in columns
        assert db.session.execute(text("SELECT assistant_slug FROM conversations")).scalar_one() == "general"
