from flask import request, jsonify, current_app
from flask_jwt_extended import (
    jwt_required, create_access_token, get_jwt_identity,
    create_refresh_token, get_jwt
)
from ..models import db, User, UserRole, UserConsentState, Topic, user_subscriptions
from ..utils import (
    normalize_phone_number, validate_e164, handle_validation_errors,
    paginate, APIError, ValidationError, NotFoundError, ConflictError
)
from datetime import datetime, timedelta
import re
from . import api_bp

# Validation schemas
USER_CREATE_SCHEMA = {
    'type': 'object',
    'required': ['phone_number'],
    'properties': {
        'phone_number': {'type': 'string', 'pattern': '^\\+[1-9]\\d{1,14}$'},
        'email': {'type': 'string', 'format': 'email'},
        'first_name': {'type': 'string', 'maxLength': 50},
        'last_name': {'type': 'string', 'maxLength': 50},
        'attributes': {'type': 'object'},
        'consent_state': {
            'type': 'string',
            'enum': [state.value for state in UserConsentState]
        },
        'role': {
            'type': 'string',
            'enum': [role.value for role in UserRole]
        },
        'password': {'type': 'string', 'minLength': 8}
    }
}

USER_UPDATE_SCHEMA = {
    'type': 'object',
    'properties': {
        'email': {'type': 'string', 'format': 'email'},
        'first_name': {'type': 'string', 'maxLength': 50},
        'last_name': {'type': 'string', 'maxLength': 50},
        'attributes': {'type': 'object'},
        'consent_state': {
            'type': 'string',
            'enum': [state.value for state in UserConsentState]
        },
        'role': {
            'type': 'string',
            'enum': [role.value for role in UserRole]
        },
        'password': {'type': 'string', 'minLength': 8}
    }
}

@api_bp.route('/users', methods=['POST'])
@handle_validation_errors
def create_user():
    """Create a new user"""
    data = request.get_json()
    
    # Validate request data
    if not data or 'phone_number' not in data:
        raise ValidationError('Phone number is required')
    
    try:
        # Normalize phone number
        phone_number = normalize_phone_number(data['phone_number'])
    except ValueError as e:
        raise ValidationError(str(e))
    
    # Check if user already exists
    if User.query.filter_by(phone_number=phone_number).first():
        raise ConflictError('A user with this phone number already exists')
    
    # Create the user
    user = User(
        phone_number=phone_number,
        email=data.get('email'),
        first_name=data.get('first_name'),
        last_name=data.get('last_name'),
        attributes=data.get('attributes', {}),
        consent_state=UserConsentState(data.get('consent_state', 'pending_verification')),
        role=UserRole.USER  # Default role
    )
    
    # Set password if provided
    if 'password' in data:
        user.set_password(data['password'])
    
    db.session.add(user)
    db.session.commit()
    
    return jsonify(user.to_dict()), 201

@api_bp.route('/users', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_users():
    """List all users with pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    query = User.query
    
    # Filter by consent state if provided
    if 'consent_state' in request.args:
        query = query.filter_by(consent_state=UserConsentState(request.args['consent_state']))
    
    # Search by name or phone number
    if 'q' in request.args:
        search = f"%{request.args['q']}%"
        query = query.filter(
            (User.phone_number.ilike(search)) |
            (User.first_name.ilike(search)) |
            (User.last_name.ilike(search))
        )
    
    # Apply pagination
    result = paginate(query, page, per_page)
    return jsonify(result)

@api_bp.route('/users/<int:user_id>', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_user(user_id):
    """Get a specific user by ID"""
    user = User.query.get_or_404(user_id)
    return jsonify(user.to_dict())

@api_bp.route('/users/<int:user_id>', methods=['PUT'])
@jwt_required()
@handle_validation_errors
def update_user(user_id):
    """Update a user"""
    user = User.query.get_or_404(user_id)
    data = request.get_json() or {}
    
    # Update user fields
    if 'email' in data:
        user.email = data['email']
    if 'first_name' in data:
        user.first_name = data['first_name']
    if 'last_name' in data:
        user.last_name = data['last_name']
    if 'attributes' in data and isinstance(data['attributes'], dict):
        user.attributes = {**user.attributes, **data['attributes']}
    if 'consent_state' in data:
        user.consent_state = UserConsentState(data['consent_state'])
    if 'password' in data:
        user.set_password(data['password'])
    
    # Only admins can change roles
    if 'role' in data and get_jwt().get('role') == UserRole.ADMIN.value:
        user.role = UserRole(data['role'])
    
    db.session.commit()
    return jsonify(user.to_dict())

@api_bp.route('/users/<int:user_id>', methods=['DELETE'])
@jwt_required()
@handle_validation_errors
def delete_user(user_id):
    """Delete a user"""
    user = User.query.get_or_404(user_id)
    
    # Prevent deleting your own account
    current_user_id = get_jwt_identity()
    if user.id == current_user_id:
        raise ValidationError('You cannot delete your own account')
    
    db.session.delete(user)
    db.session.commit()
    
    return '', 204

@api_bp.route('/users/<int:user_id>/subscriptions', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_user_subscriptions(user_id):
    """List all topics a user is subscribed to"""
    user = User.query.get_or_404(user_id)
    return jsonify([topic.to_dict() for topic in user.subscriptions])

@api_bp.route('/users/<int:user_id>/subscriptions', methods=['POST'])
@jwt_required()
@handle_validation_errors
def subscribe_user_to_topic(user_id):
    """Subscribe a user to a topic"""
    data = request.get_json()
    if not data or 'topic_id' not in data:
        raise ValidationError('Topic ID is required')
    
    user = User.query.get_or_404(user_id)
    topic = Topic.query.get_or_404(data['topic_id'])
    
    if user.add_subscription(topic):
        db.session.commit()
        return jsonify({'message': f'Subscribed to {topic.name}'}), 200
    else:
        return jsonify({'message': 'Already subscribed to this topic'}), 200

@api_bp.route('/users/<int:user_id>/subscriptions/<int:topic_id>', methods=['DELETE'])
@jwt_required()
@handle_validation_errors
def unsubscribe_user_from_topic(user_id, topic_id):
    """Unsubscribe a user from a topic"""
    user = User.query.get_or_404(user_id)
    topic = Topic.query.get_or_404(topic_id)
    
    if user.remove_subscription(topic):
        db.session.commit()
        return jsonify({'message': f'Unsubscribed from {topic.name}'}), 200
    else:
        return jsonify({'message': 'Not subscribed to this topic'}), 200

# Authentication endpoints
@api_bp.route('/auth/login', methods=['POST'])
@handle_validation_errors
def login():
    """User login"""
    data = request.get_json()
    if not data or 'phone_number' not in data or 'password' not in data:
        raise ValidationError('Phone number and password are required')
    
    try:
        phone_number = normalize_phone_number(data['phone_number'])
    except ValueError as e:
        raise ValidationError(str(e))
    
    user = User.query.filter_by(phone_number=phone_number).first()
    
    if not user or not user.check_password(data['password']):
        raise ValidationError('Invalid phone number or password')
    
    # Create tokens
    access_token = create_access_token(
        identity=user.id,
        additional_claims={'role': user.role.value}
    )
    refresh_token = create_refresh_token(
        identity=user.id,
        additional_claims={'role': user.role.value}
    )
    
    return jsonify({
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user.to_dict()
    }), 200

@api_bp.route('/auth/refresh', methods=['POST'])
@jwt_required(refresh=True)
@handle_validation_errors
def refresh():
    """Refresh access token"""
    current_user_id = get_jwt_identity()
    claims = get_jwt()
    
    access_token = create_access_token(
        identity=current_user_id,
        additional_claims={'role': claims.get('role')}
    )
    
    return jsonify({
        'access_token': access_token
    }), 200

@api_bp.route('/auth/me', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_current_user():
    """Get the current authenticated user"""
    user_id = get_jwt_identity()
    user = User.query.get_or_404(user_id)
    return jsonify(user.to_dict())
