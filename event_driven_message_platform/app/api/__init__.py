from flask import Blueprint, request, jsonify, current_app

api_bp = Blueprint('api', __name__)

# Import all route modules to register them with the blueprint
from . import users, campaigns, messages, segments, templates
from . import ingestion, inbound

@api_bp.route('/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'ok',
        'version': '1.0.0',
        'service': 'event-driven-messaging-platform'
    }), 200

# Error handlers specific to the API
@api_bp.errorhandler(400)
def bad_request_error(error):
    return jsonify({
        'error': 'Bad Request',
        'message': str(error)
    }), 400

@api_bp.errorhandler(401)
def unauthorized_error(error):
    return jsonify({
        'error': 'Unauthorized',
        'message': 'Authentication required'
    }), 401

@api_bp.errorhandler(403)
def forbidden_error(error):
    return jsonify({
        'error': 'Forbidden',
        'message': 'You do not have permission to perform this action'
    }), 403

@api_bp.errorhandler(404)
def not_found_error(error):
    return jsonify({
        'error': 'Not Found',
        'message': 'The requested resource was not found.'
    }), 404

@api_bp.errorhandler(422)
def validation_error(error):
    return jsonify({
        'error': 'Validation Error',
        'message': 'The request was well-formed but contained invalid data',
        'errors': error.description if hasattr(error, 'description') else None
    }), 422

@api_bp.errorhandler(500)
def internal_error(error):
    current_app.logger.error(f'Internal Server Error: {str(error)}')
    return jsonify({
        'error': 'Internal Server Error',
        'message': 'An unexpected error occurred.'
    }), 500
