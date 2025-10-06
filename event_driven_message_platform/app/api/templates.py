from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from ..models import db, Template, Campaign
from ..utils import handle_validation_errors, paginate, ValidationError, NotFoundError, admin_required
import json
from . import api_bp

# Validation schemas
TEMPLATE_CREATE_SCHEMA = {
    'type': 'object',
    'required': ['name', 'content'],
    'properties': {
        'name': {'type': 'string', 'minLength': 3, 'maxLength': 100},
        'content': {'type': 'string', 'minLength': 1},
        'variables': {
            'type': 'array',
            'items': {'type': 'string'},
            'default': []
        },
        'locale': {'type': 'string', 'default': 'en'},
        'channel': {'type': 'string', 'default': 'whatsapp'}
    }
}

@api_bp.route('/templates', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def create_template():
    """Create a new message template"""
    data = request.get_json()
    
    # Validate required fields
    if not data or 'name' not in data or 'content' not in data:
        raise ValidationError('Name and content are required')
    
    # Check if template with same name already exists
    if Template.query.filter_by(name=data['name']).first():
        raise ValidationError('A template with this name already exists')
    
    # Create the template
    template = Template(
        name=data['name'],
        content=data['content'],
        variables=data.get('variables', []),
        locale=data.get('locale', 'en'),
        channel=data.get('channel', 'whatsapp')
    )
    
    db.session.add(template)
    db.session.commit()
    
    return jsonify(template.to_dict()), 201

@api_bp.route('/templates', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_templates():
    """List all templates with pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    channel = request.args.get('channel')
    
    query = Template.query
    
    # Filter by channel if provided
    if channel:
        query = query.filter_by(channel=channel)
    
    # Search by name or content
    if 'q' in request.args:
        search = f"%{request.args['q']}%"
        query = query.filter(
            db.or_(
                Template.name.ilike(search),
                Template.content.ilike(search)
            )
        )
    
    # Apply pagination
    result = paginate(query, page, per_page)
    return jsonify(result)

@api_bp.route('/templates/<int:template_id>', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_template(template_id):
    """Get a specific template by ID"""
    template = Template.query.get_or_404(template_id)
    return jsonify(template.to_dict())

@api_bp.route('/templates/<int:template_id>', methods=['PUT'])
@jwt_required()
@admin_required
@handle_validation_errors
def update_template(template_id):
    """Update a template"""
    template = Template.query.get_or_404(template_id)
    data = request.get_json() or {}
    
    # Check if template with the same name already exists (if name is being updated)
    if 'name' in data and data['name'] != template.name:
        if Template.query.filter_by(name=data['name']).first():
            raise ValidationError('A template with this name already exists')
    
    # Update template fields
    if 'name' in data:
        template.name = data['name']
    if 'content' in data:
        template.content = data['content']
    if 'variables' in data:
        template.variables = data['variables']
    if 'locale' in data:
        template.locale = data['locale']
    if 'channel' in data:
        template.channel = data['channel']
    
    db.session.commit()
    return jsonify(template.to_dict())

@api_bp.route('/templates/<int:template_id>', methods=['DELETE'])
@jwt_required()
@admin_required
@handle_validation_errors
def delete_template(template_id):
    """Delete a template"""
    template = Template.query.get_or_404(template_id)
    
    # Check if template is being used by any campaigns
    if Campaign.query.filter_by(template_id=template.id).first():
        raise ValidationError('Cannot delete a template that is being used by campaigns')
    
    db.session.delete(template)
    db.session.commit()
    
    return '', 204

@api_bp.route('/templates/preview', methods=['POST'])
@jwt_required()
@handle_validation_errors
def preview_template():
    """Preview a template with provided variables"""
    data = request.get_json()
    
    if not data or 'content' not in data:
        raise ValidationError('Template content is required')
    
    content = data['content']
    variables = data.get('variables', {})
    
    # Replace variables in the template
    try:
        rendered_content = content.format(**variables)
    except KeyError as e:
        raise ValidationError(f'Missing variable: {e}')
    except Exception as e:
        raise ValidationError(f'Error rendering template: {str(e)}')
    
    return jsonify({
        'rendered_content': rendered_content,
        'variables_used': list(variables.keys())
    })
