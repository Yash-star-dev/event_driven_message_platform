from flask import request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from ..models import db, Segment, Campaign, User, UserConsentState
from ..utils import handle_validation_errors, paginate, ValidationError, NotFoundError, admin_required
import json
from . import api_bp

# Validation schemas
SEGMENT_CREATE_SCHEMA = {
    'type': 'object',
    'required': ['name', 'rules'],
    'properties': {
        'name': {'type': 'string', 'minLength': 3, 'maxLength': 100},
        'description': {'type': 'string'},
        'rules': {
            'type': 'object',
            'properties': {
                'conditions': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'required': ['field', 'operator', 'value'],
                        'properties': {
                            'field': {'type': 'string'},
                            'operator': {
                                'type': 'string',
                                'enum': ['equals', 'not_equals', 'contains', 'not_contains', 
                                         'starts_with', 'ends_with', 'greater_than', 'less_than',
                                         'greater_than_or_equal', 'less_than_or_equal', 'in', 'not_in']
                            },
                            'value': {}  # Can be any type
                        }
                    }
                },
                'logical_operator': {
                    'type': 'string',
                    'enum': ['and', 'or'],
                    'default': 'and'
                }
            },
            'required': ['conditions']
        }
    }
}

@api_bp.route('/segments', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def create_segment():
    """Create a new user segment"""
    data = request.get_json()
    
    # Validate required fields
    if not data or 'name' not in data or 'rules' not in data:
        raise ValidationError('Name and rules are required')
    
    # Check if segment with same name already exists
    if Segment.query.filter_by(name=data['name']).first():
        raise ValidationError('A segment with this name already exists')
    
    # Validate rules
    try:
        # This is a simple validation - in a real app, you'd want more thorough validation
        rules = data['rules']
        if not isinstance(rules, dict) or 'conditions' not in rules:
            raise ValidationError('Invalid rules format')
        
        # Test if rules can be JSON serialized
        json.dumps(rules)
    except (TypeError, ValueError) as e:
        raise ValidationError(f'Invalid rules format: {str(e)}')
    
    # Create the segment
    segment = Segment(
        name=data['name'],
        description=data.get('description'),
        rules=rules
    )
    
    db.session.add(segment)
    db.session.commit()
    
    return jsonify(segment.to_dict()), 201

@api_bp.route('/segments', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_segments():
    """List all segments with pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    query = Segment.query
    
    # Search by name
    if 'q' in request.args:
        search = f"%{request.args['q']}%"
        query = query.filter(Segment.name.ilike(search))
    
    # Apply pagination
    result = paginate(query, page, per_page)
    return jsonify(result)

@api_bp.route('/segments/<int:segment_id>', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_segment(segment_id):
    """Get a specific segment by ID"""
    segment = Segment.query.get_or_404(segment_id)
    return jsonify(segment.to_dict())

@api_bp.route('/segments/<int:segment_id>', methods=['PUT'])
@jwt_required()
@admin_required
@handle_validation_errors
def update_segment(segment_id):
    """Update a segment"""
    segment = Segment.query.get_or_404(segment_id)
    data = request.get_json() or {}
    
    # Check if segment with the same name already exists (if name is being updated)
    if 'name' in data and data['name'] != segment.name:
        if Segment.query.filter_by(name=data['name']).first():
            raise ValidationError('A segment with this name already exists')
    
    # Update segment fields
    if 'name' in data:
        segment.name = data['name']
    if 'description' in data:
        segment.description = data['description']
    
    # Update rules if provided
    if 'rules' in data:
        try:
            # Validate rules
            rules = data['rules']
            if not isinstance(rules, dict) or 'conditions' not in rules:
                raise ValidationError('Invalid rules format')
            
            # Test if rules can be JSON serialized
            json.dumps(rules)
            
            segment.rules = rules
        except (TypeError, ValueError) as e:
            raise ValidationError(f'Invalid rules format: {str(e)}')
    
    db.session.commit()
    return jsonify(segment.to_dict())

@api_bp.route('/segments/<int:segment_id>', methods=['DELETE'])
@jwt_required()
@admin_required
@handle_validation_errors
def delete_segment(segment_id):
    """Delete a segment"""
    segment = Segment.query.get_or_404(segment_id)
    
    # Check if segment is being used by any campaigns
    if Campaign.query.filter_by(segment_id=segment.id).first():
        raise ValidationError('Cannot delete a segment that is being used by campaigns')
    
    db.session.delete(segment)
    db.session.commit()
    
    return '', 204

@api_bp.route('/segments/<int:segment_id>/evaluate', methods=['GET'])
@jwt_required()
@admin_required
@handle_validation_errors
def evaluate_segment(segment_id):
    """Evaluate a segment and return matching users"""
    segment = Segment.query.get_or_404(segment_id)
    
    # In a real implementation, this would evaluate the segment rules against users
    # For now, we'll just return a count of all active users as a placeholder
    user_count = User.query.filter_by(consent_state=UserConsentState.SUBSCRIBED).count()
    
    return jsonify({
        'segment_id': segment.id,
        'segment_name': segment.name,
        'matching_users_count': user_count,
        'evaluated_at': datetime.utcnow().isoformat()
    })

@api_bp.route('/segments/preview', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def preview_segment():
    """Preview a segment by evaluating rules without saving"""
    data = request.get_json()
    
    if not data or 'rules' not in data:
        raise ValidationError('Rules are required for preview')
    
    # In a real implementation, this would evaluate the rules against users
    # For now, we'll just return a sample response
    return jsonify({
        'matching_users_count': 0,  # Placeholder
        'sample_users': [],  # In a real implementation, this would contain sample users
        'evaluated_at': datetime.utcnow().isoformat()
    })
