import pytest
from app import create_app
from extensions import db
from app.services.seed import seed_database
from app.services.nlp_service import nlp_service

class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    FRONTEND_ORIGIN = "http://127.0.0.1:5500"
    NLP_THRESHOLD = 0.16
    DEMO_MIN_ATTENDANCE_PERCENT = 75

@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all(); seed_database(); nlp_service.refresh()
        yield app
        db.session.remove(); db.drop_all()

@pytest.fixture()
def client(app): return app.test_client()

def csrf(client): return client.get("/api/v1/csrf").get_json()["data"]["token"]

@pytest.fixture()
def student(client):
    token = csrf(client)
    response = client.post("/api/v1/auth/register", json={"name":"Student","email":"student@example.test","password":"long-password"}, headers={"X-CSRF-Token":token})
    return client, response
