from app.models import Category, KnowledgeBaseEntry, QuestionExample
from .assistant_catalog import ASSISTANTS, SEED_ENTRIES
from extensions import db

SEED = [
    ("Admissions", "admissions", "Admission support", ["how do I apply for admission", "admission process", "new student eligibility", "admission application documents"], "Admission eligibility, application dates, and required documents vary by institution and programme. Review the current official admission notice and contact the admissions office before submitting an application."),
    ("Courses & Academics", "courses-academics", "Course and academic support", ["how do I choose my courses", "course registration", "academic advising", "change my course selection"], "Course offerings, registration windows, and programme requirements are institution-specific. Check your official student portal and academic handbook, or speak with your department adviser before changing your enrolment."),
    ("Examinations", "examinations", "Exam dates", ["when will exams begin", "exam schedule", "when are semester examinations", "where is the exam timetable"], "Examination dates and room assignments are not configured in this demonstration data. Use your institution's official examination notice or contact the examinations office for confirmed details."),
    ("Fees", "fees", "Fee payment", ["how do I pay fees", "tuition fee payment", "where can I pay college fees", "fee deadline"], "Fee amounts, payment instructions, and deadlines are not configured in this sample system. Confirm the approved payment procedure with the accounts office or official student portal."),
    ("Attendance", "attendance", "Attendance requirement", ["what is attendance policy", "minimum attendance required", "how much attendance do I need", "how can I check my attendance"], "Attendance requirements differ by institution and programme. Check your student portal and academic handbook, or ask your department office for the current verified policy and attendance record."),
    ("Timetable", "timetable", "Class timetable", ["where can I find my class timetable", "class schedule", "when is my next class", "timetable changes"], "Class schedules and room changes are not configured in this demonstration. Check the latest timetable shared by your department or official student portal; confirm urgent changes with your class coordinator."),
    ("Library", "library", "Library services", ["library opening hours", "how to borrow books", "library rules", "how do I renew a library book"], "Library opening hours, borrowing limits, and renewal rules depend on your campus. Contact the library desk or consult its official page for current services and availability."),
    ("Hostel", "hostel", "Hostel support", ["how do I apply for hostel accommodation", "hostel application", "hostel fees", "hostel rules"], "Hostel availability, applications, fees, and residence rules are institution-specific. Contact the campus housing or hostel office for current application steps and verified information."),
    ("Technical Support", "technical-support", "Student technology help", ["I cannot log in to the student portal", "reset my campus password", "wifi is not working", "report a technical issue"], "For a portal, account, or campus Wi‑Fi problem, use your institution's official IT help desk. Never share your password or one-time codes in a chat or support request."),
    ("General FAQs", "general-faqs", "General student support", ["who should I contact for help", "where is the student support office", "how do I contact my department", "student services"], "For general student support, start with your department office or the student services centre. Office locations and contact details are not configured in this demo, so verify them on your institution's official website."),
]

def seed_database():
    for name, slug, intent, questions, answer in SEED:
        category = Category.query.filter_by(slug=slug).first()
        if category is None:
            category = Category(name=name, slug=slug, description=f"Sample {name.lower()} guidance")
            db.session.add(category)
            db.session.flush()
        entry = KnowledgeBaseEntry.query.filter_by(intent=intent).first()
        if entry is None:
            entry = KnowledgeBaseEntry(category=category, intent=intent, answer=answer)
            entry.examples = [QuestionExample(question=question) for question in questions]
            db.session.add(entry)
    legacy_calendar = Category.query.filter_by(slug="academic-calendar").first()
    academics = Category.query.filter_by(slug="courses-academics").first()
    if legacy_calendar is not None and academics is not None:
        for entry in list(legacy_calendar.entries):
            entry.category = academics
        db.session.delete(legacy_calendar)
    for assistant in ASSISTANTS:
        category = Category.query.filter_by(slug=assistant["category_slug"]).first()
        if category is None:
            category = Category(name=assistant["name"], slug=assistant["category_slug"], description=f"Sample {assistant['name'].lower()} guidance")
            db.session.add(category)
            db.session.flush()
    categories = {category.slug: category for category in Category.query.all()}
    assistant_categories = {assistant["slug"]: categories[assistant["category_slug"]] for assistant in ASSISTANTS}
    for assistant_slug, intent, questions, response in SEED_ENTRIES:
        category = assistant_categories[assistant_slug]
        entry = KnowledgeBaseEntry.query.filter_by(intent=intent).first()
        if entry is None:
            entry = KnowledgeBaseEntry(category=category, intent=intent, answer=response)
            entry.examples = [QuestionExample(question=question) for question in questions]
            db.session.add(entry)
    db.session.commit()
