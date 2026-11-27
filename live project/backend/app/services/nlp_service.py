import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from app.models import KnowledgeBaseEntry

class NLPService:
    def __init__(self):
        self.vectorizer = self.matrix = None
        self.examples = []

    @staticmethod
    def normalize(text):
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", text.lower())).strip()

    def refresh(self):
        self.examples = [(example.question, entry.id, entry.category_id) for entry in KnowledgeBaseEntry.query.filter_by(is_active=True).all() for example in entry.examples]
        if not self.examples:
            self.vectorizer = self.matrix = None
            return
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.matrix = self.vectorizer.fit_transform([self.normalize(item[0]) for item in self.examples])

    def match(self, question, threshold, category_id=None):
        if self.matrix is None: self.refresh()
        if self.matrix is None: return None, 0.0
        scores = cosine_similarity(self.vectorizer.transform([self.normalize(question)]), self.matrix)[0]
        if category_id is not None:
            scores = scores.copy()
            scores[[index for index, item in enumerate(self.examples) if item[2] != category_id]] = 0
        index, score = scores.argmax(), float(scores.max())
        return (self.examples[index][1] if score >= threshold else None), score

nlp_service = NLPService()
