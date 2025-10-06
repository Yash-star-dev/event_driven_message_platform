from flask import request, jsonify
from flask_jwt_extended import jwt_required
from . import api_bp
from ..models import db, User, UserConsentState
from ..utils import handle_validation_errors, normalize_phone_number
import io
import json
import csv

@api_bp.route('/ingest/users', methods=['POST'])
@jwt_required()
@handle_validation_errors
def ingest_users():
    """Ingest users from CSV or JSON. Accepts multipart file upload (file field) or JSON body.
    Performs:
    - E.164 normalization
    - de-duplication by phone_number
    - attribute merge
    Returns a data-quality report and counts.
    """
    report = {
        'received': 0,
        'created': 0,
        'updated': 0,
        'invalid': 0,
        'errors': []
    }

    users_payload = []

    if 'file' in request.files:
        f = request.files['file']
        filename = f.filename or ''
        content = f.read()
        try:
            if filename.lower().endswith('.csv'):
                text = content.decode('utf-8')
                reader = csv.DictReader(io.StringIO(text))
                users_payload = list(reader)
            else:
                # Assume JSON array
                users_payload = json.loads(content)
        except Exception as e:
            return jsonify({'error': 'Failed to parse file', 'message': str(e)}), 400
    else:
        data = request.get_json(silent=True)
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        if isinstance(data, list):
            users_payload = data
        elif isinstance(data, dict) and 'users' in data:
            users_payload = data['users']
        else:
            return jsonify({'error': 'Invalid payload format. Provide a list or {"users": [...]}'}), 400

    for row in users_payload:
        report['received'] += 1
        try:
            raw_phone = row.get('phone_number') or row.get('phone')
            if not raw_phone:
                raise ValueError('Missing phone_number')
            phone = normalize_phone_number(raw_phone)

            attrs = row.get('attributes') or {}
            if not isinstance(attrs, dict):
                attrs = {}

            first_name = row.get('first_name')
            last_name = row.get('last_name')
            email = row.get('email')

            user = User.query.filter_by(phone_number=phone).first()
            if user:
                # merge attributes, update fields
                user.attributes = {**(user.attributes or {}), **attrs}
                if first_name:
                    user.first_name = first_name
                if last_name:
                    user.last_name = last_name
                if email:
                    user.email = email
                report['updated'] += 1
            else:
                user = User(
                    phone_number=phone,
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    attributes=attrs,
                    consent_state=UserConsentState.PENDING_VERIFICATION
                )
                db.session.add(user)
                report['created'] += 1
        except Exception as e:
            report['invalid'] += 1
            report['errors'].append({'row': row, 'error': str(e)})

    db.session.commit()

    return jsonify({'status': 'ok', 'report': report}), 200

@api_bp.route('/ingest/triggers', methods=['POST'])
@jwt_required()
@handle_validation_errors
def ingest_triggers():
    """Ingest JSONL triggers. Body may be raw text (newline-delimited JSON) or multipart file.
    Optional query/body parameters:
    - segment_id: evaluate triggers against this saved segment
    - rules: inline segment rules (object) to evaluate
    Returns count ingested and basic echo.
    """
    content = None
    if 'file' in request.files:
        content = request.files['file'].read().decode('utf-8')
    else:
        # Accept raw text or JSON with key 'payload'
        content = request.data.decode('utf-8') if request.data else None
        if not content:
            data = request.get_json(silent=True)
            if data and 'payload' in data:
                payload = data['payload']
                if isinstance(payload, list):
                    # convert to JSONL
                    content = '\n'.join(json.dumps(x) for x in payload)
                else:
                    content = str(payload)

    if not content:
        return jsonify({'error': 'No trigger content provided'}), 400

    lines = [ln.strip() for ln in content.split('\n') if ln.strip()]
    events = []
    for ln in lines:
        try:
            events.append(json.loads(ln))
        except json.JSONDecodeError as e:
            return jsonify({'error': 'Invalid JSONL', 'line': ln, 'message': str(e)}), 400

    # For now, we just acknowledge the triggers; a real pipeline would enqueue tasks.
    return jsonify({'status': 'ok', 'ingested': len(events)}), 200
