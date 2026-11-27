import re
import unicodedata

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.models import Category, KnowledgeBaseEntry, UploadedDocument
from extensions import db
from .assistant_catalog import ASSISTANTS, ROUTE_KEYWORDS
from .nlp_service import nlp_service

ASSISTANT_BY_SLUG = {assistant["slug"]: assistant for assistant in ASSISTANTS}
CATEGORY_TO_ASSISTANT = {assistant["category_slug"]: assistant["slug"] for assistant in ASSISTANTS}

ENGLISH_FALLBACK = "I couldn't find a reliable answer for that department in the available demo information. Try another suggested question or contact the relevant university office."
OUT_OF_SCOPE = "That question appears to belong to {department}. I’m the {current} assistant; switch assistants to get relevant guidance."
MULTILINGUAL_QUERY_HINTS = {
    "मेरी उपस्थिति कितनी है": "what is my current attendance",
    "न्यूनतम उपस्थिति कितनी है": "what is the minimum attendance requirement",
    "परीक्षा की समय सारणी": "exam schedule",
    "फीस कैसे जमा करें": "how do I pay fees",
    "पुस्तकालय का समय": "library opening hours",
    "నా హాజరు ఎంత": "what is my current attendance",
    "కనీస హాజరు ఎంత": "what is the minimum attendance requirement",
    "పరీక్షల షెడ్యూల్": "exam schedule",
    "ఫీజు ఎలా చెల్లించాలి": "how do I pay fees",
    "గ్రంథాలయం సమయం": "library opening hours",
}


def detect_language(text):
    if re.search(r"[\u0c00-\u0c7f]", text):
        return "te"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    return "en"


def localized_fallback(language):
    if language == "hi":
        return "इस विभाग की डेमो जानकारी में इसका विश्वसनीय उत्तर नहीं मिला। सुझाए गए प्रश्नों में से चुनें या संबंधित विश्वविद्यालय कार्यालय से पुष्टि करें।"
    if language == "te":
        return "ఈ విభాగం డెమో సమాచారంలో నమ్మదగిన సమాధానం లేదు. సూచించిన ప్రశ్నను ఎంచుకోండి లేదా సంబంధిత విశ్వవిద్యాలయ కార్యాలయాన్ని సంప్రదించండి."
    return ENGLISH_FALLBACK


def search_query(question):
    normalized = unicodedata.normalize("NFKC", question).strip()
    for phrase, english_hint in MULTILINGUAL_QUERY_HINTS.items():
        if phrase in normalized:
            return english_hint
    return question


def _category_for_assistant(assistant_slug):
    assistant = ASSISTANT_BY_SLUG.get(assistant_slug)
    if assistant is None:
        return None
    return Category.query.filter_by(slug=assistant["category_slug"]).first()


def route_question(question):
    normalized = unicodedata.normalize("NFKC", question).lower()
    for assistant_slug, keywords in ROUTE_KEYWORDS.items():
        if any(keyword in normalized for keyword in keywords):
            return assistant_slug
    if re.search(r"उपस्थिति|हाज़िरी|हाजिरी|परीक्षा|फीस|शुल्क|पुस्तकालय|छात्रावास|बस|प्रवेश|शिकायत", question):
        if re.search(r"उपस्थिति|हाज़िरी|हाजिरी", question):
            return "attendance"
        if re.search(r"परीक्षा", question):
            return "examinations"
        if re.search(r"फीस|शुल्क", question):
            return "fees"
        if re.search(r"पुस्तकालय", question):
            return "library"
        if re.search(r"छात्रावास", question):
            return "hostel"
        if re.search(r"बस", question):
            return "transport"
        if re.search(r"प्रवेश", question):
            return "admission"
        return "grievance"
    entry_id, score = nlp_service.match(question, 0.12)
    if entry_id is None or score < 0.12:
        return None
    entry = db.session.get(KnowledgeBaseEntry, entry_id)
    return CATEGORY_TO_ASSISTANT.get(entry.category.slug) if entry else None


def retrieve_document_answer(assistant_slug, question):
    documents = UploadedDocument.query.filter_by(assistant_slug=assistant_slug, is_active=True).all()
    chunks = []
    for document in documents:
        for paragraph in re.split(r"\n{2,}|(?<=[.!?])\s+", document.extracted_text):
            paragraph = paragraph.strip()
            if len(paragraph) >= 35:
                chunks.append((paragraph[:1200], document.filename))
    if not chunks or not question.strip():
        return None
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform([chunk[0] for chunk in chunks])
        scores = cosine_similarity(vectorizer.transform([question]), matrix)[0]
    except ValueError:
        return None
    index = int(scores.argmax())
    if float(scores[index]) < 0.10:
        return None
    return {"content": chunks[index][0], "source": chunks[index][1]}


def summarize_notice(text, sentence_limit=3):
    sentences = [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+|\n+", text) if len(sentence.strip()) > 20]
    if len(sentences) <= sentence_limit:
        return " ".join(sentences)
    words = re.findall(r"[a-zA-Z]{3,}", text.lower())
    frequencies = {}
    for word in words:
        frequencies[word] = frequencies.get(word, 0) + 1
    ranked = sorted(enumerate(sentences), key=lambda item: (-sum(frequencies.get(word, 0) for word in re.findall(r"[a-zA-Z]{3,}", item[1].lower())), item[0]))
    selected = sorted(index for index, _ in ranked[:sentence_limit])
    return " ".join(sentences[index] for index in selected)
