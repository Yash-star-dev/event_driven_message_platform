from event_driven_message_platform.app.services.segment_engine import evaluate_users
from event_driven_message_platform.app.models import db, User, UserConsentState

def test_segment_engine_basic(app):
    with app.app_context():
        db.session.add_all([
            User(phone_number='+18880000001', first_name='Jane', attributes={'country':'US'}, consent_state=UserConsentState.SUBSCRIBED),
            User(phone_number='+18880000002', first_name='John', attributes={'country':'IN'}, consent_state=UserConsentState.SUBSCRIBED),
        ])
        db.session.commit()

        rules = {
            'conditions': [
                {'field':'attributes.country', 'operator':'equals', 'value':'US'}
            ],
            'logical_operator': 'and'
        }
        matched = evaluate_users(rules)
        phones = {u.phone_number for u in matched}
        assert '+18880000001' in phones
        assert '+18880000002' not in phones
