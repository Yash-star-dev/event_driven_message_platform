import re
import phonenumbers
from functools import wraps
from flask import jsonify, request, current_app
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
from .models import User, UserRole

# Regular expression for E.164 phone number format
E164_REGEX = re.compile(r'^\+[1-9]\d{1,14}$')

def normalize_phone_number(phone_number):
    """
    Normalize a phone number to E.164 format.
    
    Args:
        phone_number (str): The phone number to normalize
        
    Returns:
        str: The normalized phone number in E.164 format
        
    Raises:
        ValueError: If the phone number is invalid
    """
    if not phone_number:
        raise ValueError("Phone number cannot be empty")
    
    # Remove any non-digit characters except leading +
    cleaned = re.sub(r'[^0-9+]', '', phone_number)
    
    # Parse the phone number with a default region if missing '+'.
    # Default to US for demo/testing; this can be made configurable.
    try:
        if cleaned.startswith('+'):
            parsed = phonenumbers.parse(cleaned)
        else:
            parsed = phonenumbers.parse(cleaned, region='US')
        # Accept numbers that are structurally possible for testing/demo.
        if not phonenumbers.is_possible_number(parsed):
            raise ValueError("Invalid phone number")
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.phonenumberutil.NumberParseException as e:
        raise ValueError(f"Invalid phone number: {str(e)}")

def validate_e164(phone_number):
    """Check if a phone number is in E.164 format"""
    return bool(E164_REGEX.match(phone_number))

def admin_required(fn):
    """Decorator to require admin role for a route"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        current_user_id = get_jwt_identity()
        user = User.query.get(current_user_id)
        
        if not user or user.role != UserRole.ADMIN:
            return jsonify({
                'error': 'Forbidden',
                'message': 'Admin privileges required'
            }), 403
            
        return fn(*args, **kwargs)
    return wrapper

def handle_validation_errors(fn):
    """Decorator to handle validation errors in API routes"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except APIError as e:
            return jsonify({
                'error': e.__class__.__name__,
                'message': e.message
            }), e.status_code
        except ValueError as e:
            return jsonify({
                'error': 'Validation Error',
                'message': str(e)
            }), 400
        except Exception as e:
            # Log the unexpected error
            current_app.logger.error(f"Unexpected error in {fn.__name__}: {str(e)}")
            return jsonify({
                'error': 'Internal Server Error',
                'message': 'An unexpected error occurred'
            }), 500
    return wrapper

def paginate(query, page=1, per_page=20):
    """Paginate a SQLAlchemy query"""
    page = max(1, page)
    per_page = min(100, max(1, per_page))  # Limit to 100 items per page
    
    items = query.paginate(page=page, per_page=per_page, error_out=False)
    
    return {
        'items': [item.to_dict() for item in items.items],
        'page': page,
        'per_page': per_page,
        'total': items.total,
        'pages': items.pages
    }

class APIError(Exception):
    """Base class for API errors"""
    status_code = 400
    
    def __init__(self, message, status_code=None, payload=None):
        super().__init__()
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        self.payload = payload
    
    def to_dict(self):
        rv = dict(self.payload or ())
        rv['message'] = self.message
        rv['status'] = 'error'
        return rv

class ValidationError(APIError):
    """Raised when validation fails"""
    status_code = 400

class UnauthorizedError(APIError):
    """Raised when authentication is required but not provided or invalid"""
    status_code = 401

class ForbiddenError(APIError):
    """Raised when the user doesn't have permission to access the resource"""
    status_code = 403

class NotFoundError(APIError):
    """Raised when a resource is not found"""
    status_code = 404

class ConflictError(APIError):
    """Raised when there's a conflict with the current state of the resource"""
    status_code = 409
