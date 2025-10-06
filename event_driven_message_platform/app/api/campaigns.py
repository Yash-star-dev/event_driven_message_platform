from flask import request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime, time
from ..models import (
    db, Campaign, Template, Segment, Message, User, 
    CampaignStatus, MessageStatus, UserConsentState
)
from ..utils import (
    handle_validation_errors, paginate, APIError, 
    ValidationError, NotFoundError, admin_required
)
import json
from sqlalchemy import or_
from ..services.campaign_runner import run_campaign
from . import api_bp

# Validation schemas
CAMPAIGN_CREATE_SCHEMA = {
    'type': 'object',
    'required': ['name', 'segment_id', 'template_id'],
    'properties': {
        'name': {'type': 'string', 'minLength': 3, 'maxLength': 200},
        'description': {'type': 'string'},
        'segment_id': {'type': 'integer'},
        'template_id': {'type': 'integer'},
        'scheduled_for': {'type': 'string', 'format': 'date-time'},
        'rate_limit': {'type': 'integer', 'minimum': 1, 'maximum': 1000},
        'quiet_hours_start': {'type': 'string', 'format': 'time'},
        'quiet_hours_end': {'type': 'string', 'format': 'time'}
    }
}

@api_bp.route('/campaigns', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def create_campaign():
    """Create a new campaign"""
    data = request.get_json()
    
    # Validate required fields
    if not data or 'name' not in data or 'segment_id' not in data or 'template_id' not in data:
        raise ValidationError('Name, segment_id, and template_id are required')
    
    # Check if segment exists
    segment = Segment.query.get(data['segment_id'])
    if not segment:
        raise NotFoundError('Segment not found')
    
    # Check if template exists
    template = Template.query.get(data['template_id'])
    if not template:
        raise NotFoundError('Template not found')
    
    # Parse scheduled_for if provided
    scheduled_for = None
    if 'scheduled_for' in data and data['scheduled_for']:
        try:
            scheduled_for = datetime.fromisoformat(data['scheduled_for'].replace('Z', '+00:00'))
        except (ValueError, TypeError):
            raise ValidationError('Invalid date format for scheduled_for. Use ISO 8601 format.')
    
    # Parse quiet hours if provided
    quiet_hours_start = None
    quiet_hours_end = None
    
    if 'quiet_hours_start' in data and data['quiet_hours_start']:
        try:
            quiet_hours_start = datetime.strptime(data['quiet_hours_start'], '%H:%M').time()
        except (ValueError, TypeError):
            raise ValidationError('Invalid time format for quiet_hours_start. Use HH:MM format.')
    
    if 'quiet_hours_end' in data and data['quiet_hours_end']:
        try:
            quiet_hours_end = datetime.strptime(data['quiet_hours_end'], '%H:%M').time()
        except (ValueError, TypeError):
            raise ValidationError('Invalid time format for quiet_hours_end. Use HH:MM format.')
    
    # Create the campaign
    campaign = Campaign(
        name=data['name'],
        description=data.get('description'),
        segment_id=segment.id,
        template_id=template.id,
        scheduled_for=scheduled_for,
        rate_limit=data.get('rate_limit', 100),  # Default to 100 messages per minute
        quiet_hours_start=quiet_hours_start,
        quiet_hours_end=quiet_hours_end,
        status=CampaignStatus.DRAFT
    )
    
    db.session.add(campaign)
    db.session.commit()
    
    return jsonify(campaign.to_dict()), 201

@api_bp.route('/campaigns', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_campaigns():
    """List all campaigns with pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status')
    
    query = Campaign.query
    
    # Filter by status if provided
    if status:
        query = query.filter_by(status=CampaignStatus(status))
    
    # Search by name or description
    if 'q' in request.args:
        search = f"%{request.args['q']}%"
        query = query.filter(
            or_(
                Campaign.name.ilike(search),
                Campaign.description.ilike(search)
            )
        )
    
    # Apply pagination
    result = paginate(query, page, per_page)
    return jsonify(result)

@api_bp.route('/campaigns/<int:campaign_id>', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_campaign(campaign_id):
    """Get a specific campaign by ID"""
    campaign = Campaign.query.get_or_404(campaign_id)
    return jsonify(campaign.to_dict())

@api_bp.route('/campaigns/<int:campaign_id>', methods=['PUT'])
@jwt_required()
@admin_required
@handle_validation_errors
def update_campaign(campaign_id):
    """Update a campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    data = request.get_json() or {}
    
    # Prevent updating a running or completed campaign
    if campaign.status in [CampaignStatus.RUNNING, CampaignStatus.COMPLETED]:
        raise ValidationError('Cannot update a running or completed campaign')
    
    # Update campaign fields
    if 'name' in data:
        campaign.name = data['name']
    if 'description' in data:
        campaign.description = data['description']
    if 'segment_id' in data:
        segment = Segment.query.get(data['segment_id'])
        if not segment:
            raise NotFoundError('Segment not found')
        campaign.segment_id = segment.id
    if 'template_id' in data:
        template = Template.query.get(data['template_id'])
        if not template:
            raise NotFoundError('Template not found')
        campaign.template_id = template.id
    if 'scheduled_for' in data:
        if data['scheduled_for'] is None:
            campaign.scheduled_for = None
        else:
            try:
                campaign.scheduled_for = datetime.fromisoformat(data['scheduled_for'].replace('Z', '+00:00'))
            except (ValueError, TypeError):
                raise ValidationError('Invalid date format for scheduled_for. Use ISO 8601 format.')
    if 'rate_limit' in data:
        campaign.rate_limit = max(1, min(1000, int(data['rate_limit'])))
    
    # Update quiet hours
    if 'quiet_hours_start' in data:
        if data['quiet_hours_start'] is None:
            campaign.quiet_hours_start = None
        else:
            try:
                campaign.quiet_hours_start = datetime.strptime(data['quiet_hours_start'], '%H:%M').time()
            except (ValueError, TypeError):
                raise ValidationError('Invalid time format for quiet_hours_start. Use HH:MM format.')
    
    if 'quiet_hours_end' in data:
        if data['quiet_hours_end'] is None:
            campaign.quiet_hours_end = None
        else:
            try:
                campaign.quiet_hours_end = datetime.strptime(data['quiet_hours_end'], '%H:%M').time()
            except (ValueError, TypeError):
                raise ValidationError('Invalid time format for quiet_hours_end. Use HH:MM format.')
    
    db.session.commit()
    return jsonify(campaign.to_dict())

@api_bp.route('/campaigns/<int:campaign_id>', methods=['DELETE'])
@jwt_required()
@admin_required
@handle_validation_errors
def delete_campaign(campaign_id):
    """Delete a campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    
    # Prevent deleting a running or completed campaign
    if campaign.status in [CampaignStatus.RUNNING, CampaignStatus.COMPLETED]:
        raise ValidationError('Cannot delete a running or completed campaign')
    
    db.session.delete(campaign)
    db.session.commit()
    
    return '', 204

@api_bp.route('/campaigns/<int:campaign_id>/launch', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def launch_campaign(campaign_id):
    """Launch a campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    
    # Check if campaign is in a valid state to be launched
    if campaign.status not in [CampaignStatus.DRAFT, CampaignStatus.SCHEDULED, CampaignStatus.PAUSED]:
        raise ValidationError('Campaign cannot be launched from its current state')
    
    # If campaign is scheduled for the future, update status to SCHEDULED
    if campaign.scheduled_for and campaign.scheduled_for > datetime.utcnow():
        campaign.status = CampaignStatus.SCHEDULED
        message = f'Campaign scheduled to launch at {campaign.scheduled_for.isoformat()}'
    else:
        # Otherwise, start the campaign immediately
        campaign.status = CampaignStatus.RUNNING
        campaign.started_at = datetime.utcnow()
        # For this test task, run synchronously and return summary
        summary = run_campaign(campaign.id)
        message = 'Campaign executed'
    
    db.session.commit()
    
    resp = {'message': message, 'campaign': campaign.to_dict()}
    if 'summary' in locals():
        resp['summary'] = summary
    return jsonify(resp), 200

@api_bp.route('/campaigns/<int:campaign_id>/pause', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def pause_campaign(campaign_id):
    """Pause a running campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    
    if campaign.status != CampaignStatus.RUNNING:
        raise ValidationError('Only running campaigns can be paused')
    
    campaign.status = CampaignStatus.PAUSED
    db.session.commit()
    
    return jsonify({
        'message': 'Campaign paused',
        'campaign': campaign.to_dict()
    }), 200

@api_bp.route('/campaigns/<int:campaign_id>/resume', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def resume_campaign(campaign_id):
    """Resume a paused campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    
    if campaign.status != CampaignStatus.PAUSED:
        raise ValidationError('Only paused campaigns can be resumed')
    
    campaign.status = CampaignStatus.RUNNING
    db.session.commit()
    
    return jsonify({
        'message': 'Campaign resumed',
        'campaign': campaign.to_dict()
    }), 200

@api_bp.route('/campaigns/<int:campaign_id>/cancel', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def cancel_campaign(campaign_id):
    """Cancel a campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    
    if campaign.status not in [CampaignStatus.SCHEDULED, CampaignStatus.PAUSED, CampaignStatus.RUNNING]:
        raise ValidationError('Only scheduled, paused, or running campaigns can be canceled')
    
    campaign.status = CampaignStatus.CANCELLED
    campaign.completed_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        'message': 'Campaign canceled',
        'campaign': campaign.to_dict()
    }), 200

@api_bp.route('/campaigns/<int:campaign_id>/messages', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_campaign_messages(campaign_id):
    """List all messages for a campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status')
    
    query = Message.query.filter_by(campaign_id=campaign.id)
    
    # Filter by status if provided
    if status:
        query = query.filter_by(status=MessageStatus(status))
    
    # Apply pagination
    result = paginate(query, page, per_page)
    return jsonify(result)

@api_bp.route('/campaigns/<int:campaign_id>/stats', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_campaign_stats(campaign_id):
    """Get statistics for a campaign"""
    campaign = Campaign.query.get_or_404(campaign_id)
    
    # Get total messages
    total_messages = Message.query.filter_by(campaign_id=campaign.id).count()
    
    # Get message status counts
    status_counts = db.session.query(
        Message.status,
        db.func.count(Message.id)
    ).filter(
        Message.campaign_id == campaign.id
    ).group_by(Message.status).all()
    
    # Calculate delivery rate
    delivered_count = sum(count for status, count in status_counts 
                         if status in [MessageStatus.DELIVERED.value, MessageStatus.READ.value])
    delivery_rate = (delivered_count / total_messages * 100) if total_messages > 0 else 0
    
    # Get error breakdown
    error_breakdown = db.session.query(
        Message.error_code,
        db.func.count(Message.id)
    ).filter(
        Message.campaign_id == campaign.id,
        Message.status.in_([MessageStatus.FAILED.value, MessageStatus.UNDELIVERED.value])
    ).group_by(Message.error_code).all()
    
    return jsonify({
        'total_messages': total_messages,
        'status_counts': {status: count for status, count in status_counts},
        'delivery_rate': round(delivery_rate, 2),
        'error_breakdown': {code: count for code, count in error_breakdown if code}
    })
