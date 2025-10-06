import os
import sys
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
import pytest
from event_driven_message_platform import create_app
from event_driven_message_platform.app import db
from event_driven_message_platform.app.models import User, UserRole, UserConsentState

@pytest.fixture(scope='session')
def app(tmp_path_factory):
    db_path = tmp_path_factory.mktemp('data') / 'test.db'
    app = create_app('testing')
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{db_path}'
    with app.app_context():
        db.create_all()
        # Create an admin user for tests
        admin = User(
            phone_number='+12025550123',
            first_name='Admin',
            last_name='User',
            email='admin@example.com',
            attributes={},
            consent_state=UserConsentState.SUBSCRIBED,
            role=UserRole.ADMIN
        )
        admin.set_password('adminpass')
        db.session.add(admin)
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()

@pytest.fixture()
def client(app):
    return app.test_client()

@pytest.fixture()
def admin_token(client):
    res = client.post('/api/v1/auth/login', json={
        'phone_number': '+12025550123',
        'password': 'adminpass'
    })
    assert res.status_code == 200, res.json
    return res.json['access_token']

@pytest.fixture()
def admin_auth_header(admin_token):
    return {'Authorization': f'Bearer {admin_token}'}
