from flask import request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime, timedelta
from ..models import (
    db, Message, User, Campaign, MessageStatus, 
    UserConsentState, Template, DeliveryReceipt
)
from ..utils import (
    handle_validation_errors, paginate, normalize_phone_number,
    ValidationError, NotFoundError, admin_required
)
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException
import os
from . import api_bp

def get_twilio_client():
    """Create a Twilio client lazily to avoid import-time app context issues."""
    account_sid = os.getenv('TWILIO_ACCOUNT_SID')
    auth_token = os.getenv('TWILIO_AUTH_TOKEN')
    if not account_sid or not auth_token:
        return None
    return Client(account_sid, auth_token)

@api_bp.route('/messages', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_messages():
    """List all messages with pagination and filtering"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status')
    user_id = request.args.get('user_id', type=int)
    campaign_id = request.args.get('campaign_id', type=int)
    
    query = Message.query
    
    # Apply filters
    if status:
        query = query.filter_by(status=MessageStatus(status))
    if user_id:
        query = query.filter_by(recipient_id=user_id)
    if campaign_id:
        query = query.filter_by(campaign_id=campaign_id)
    
    # Search by content or external ID
    if 'q' in request.args:
        search = f"%{request.args['q']}%"
        query = query.filter(
            db.or_(
                Message.content.ilike(search),
                Message.external_id.ilike(search)
            )
        )
    
    # Apply date range filter
    if 'start_date' in request.args:
        try:
            start_date = datetime.fromisoformat(request.args['start_date'].replace('Z', '+00:00'))
            query = query.filter(Message.created_at >= start_date)
        except (ValueError, TypeError):
            raise ValidationError('Invalid start_date format. Use ISO 8601 format.')
    
    if 'end_date' in request.args:
        try:
            end_date = datetime.fromisoformat(request.args['end_date'].replace('Z', '+00:00'))
            query = query.filter(Message.created_at <= end_date)
        except (ValueError, TypeError):
            raise ValidationError('Invalid end_date format. Use ISO 8601 format.')
    
    # Apply sorting
    sort_by = request.args.get('sort_by', 'created_at')
    sort_order = request.args.get('sort_order', 'desc')
    
    if hasattr(Message, sort_by):
        column = getattr(Message, sort_by)
        if sort_order.lower() == 'asc':
            query = query.order_by(column.asc())
        else:
            query = query.order_by(column.desc())
    
    # Apply pagination
    result = paginate(query, page, per_page)
    return jsonify(result)

@api_bp.route('/messages/<int:message_id>', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_message(message_id):
    """Get a specific message by ID"""
    message = Message.query.get_or_404(message_id)
    return jsonify(message.to_dict())

@api_bp.route('/messages', methods=['POST'])
@jwt_required()
@admin_required
@handle_validation_errors
def send_message():
    """Send a new message to a user"""
    data = request.get_json()
    
    # Validate required fields
    if not data or 'to' not in data or 'content' not in data:
        raise ValidationError('Recipient and content are required')
    
    # Get or create the recipient
    try:
        to_phone = normalize_phone_number(data['to'])
    except ValueError as e:
        raise ValidationError(str(e))
    
    recipient = User.query.filter_by(phone_number=to_phone).first()
    if not recipient:
        # Create a new user if they don't exist
        recipient = User(
            phone_number=to_phone,
            consent_state=UserConsentState.SUBSCRIBED  # Implicit consent for direct messages
        )
        db.session.add(recipient)
        db.session.flush()  # Get the ID without committing
    
    # Check if user has unsubscribed
    if recipient.consent_state != UserConsentState.SUBSCRIBED:
        raise ValidationError(f'Recipient has unsubscribed (status: {recipient.consent_state.value})')
    
    # Create the message record
    message = Message(
        recipient_id=recipient.id,
        content=data['content'],
        status=MessageStatus.QUEUED,
        campaign_id=data.get('campaign_id')
    )
    
    db.session.add(message)
    db.session.flush()  # Get the message ID without committing
    
    # Send the message via Twilio
    twilio_client = get_twilio_client()
    if twilio_client:
        try:
            twilio_message = twilio_client.messages.create(
                body=data['content'],
                from_=f"whatsapp:{os.getenv('TWILIO_WHATSAPP_NUMBER')}",
                to=f"whatsapp:{to_phone}",
                status_callback=f"{os.getenv('APP_URL')}/webhooks/twilio/status"
            )
            
            # Update message with Twilio SID and status
            message.external_id = twilio_message.sid
            message.status = MessageStatus(twilio_message.status)
            
            # Add to metadata
            message.provider_meta = {
                'twilio_response': {
                    'sid': twilio_message.sid,
                    'status': twilio_message.status,
                    'date_created': twilio_message.date_created.isoformat() if twilio_message.date_created else None,
                    'date_sent': twilio_message.date_sent.isoformat() if twilio_message.date_sent else None,
                    'date_updated': twilio_message.date_updated.isoformat() if twilio_message.date_updated else None,
                    'num_media': twilio_message.num_media,
                    'num_segments': twilio_message.num_segments,
                    'price': str(twilio_message.price) if twilio_message.price else None,
                    'price_unit': twilio_message.price_unit,
                    'error_code': twilio_message.error_code,
                    'error_message': twilio_message.error_message
                }
            }
            
        except TwilioRestException as e:
            current_app.logger.error(f"Twilio error: {str(e)}")
            message.status = MessageStatus.FAILED
            message.error_code = str(e.code) if hasattr(e, 'code') else 'twilio_error'
            message.error_message = str(e.msg) if hasattr(e, 'msg') else str(e)
            
            # Add error to metadata
            message.provider_meta = {
                'error': {
                    'code': message.error_code,
                    'message': message.error_message,
                    'details': str(e)
                }
            }
        except Exception as e:
            current_app.logger.error(f"Error sending message: {str(e)}")
            message.status = MessageStatus.FAILED
            message.error_code = 'internal_error'
            message.error_message = str(e)
    else:
        # If Twilio is not configured, mark as sent for testing
        message.status = MessageStatus.SENT
        message.provider_meta = {'test_mode': True}
    
    db.session.commit()
    
    return jsonify(message.to_dict()), 201

@api_bp.route('/messages/<int:message_id>/status', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_message_status(message_id):
    """Get the status of a message"""
    message = Message.query.get_or_404(message_id)
    
    # If we have an external ID and the message is not in a final state,
    # we can fetch the latest status from Twilio
    if message.external_id and message.status not in [
        MessageStatus.DELIVERED, 
        MessageStatus.READ, 
        MessageStatus.FAILED
    ]:
        twilio_client = get_twilio_client()
        if twilio_client:
            try:
                twilio_message = twilio_client.messages(message.external_id).fetch()
                
                # Update the message status if it has changed
                if twilio_message.status != message.status.value:
                    message.status = MessageStatus(twilio_message.status)
                    
                    # Update error information if available
                    if twilio_message.error_code:
                        message.error_code = str(twilio_message.error_code)
                        message.error_message = twilio_message.error_message
                    
                    # Update metadata
                    if not message.provider_meta:
                        message.provider_meta = {}
                    
                    message.provider_meta['twilio_status'] = {
                        'status': twilio_message.status,
                        'date_updated': twilio_message.date_updated.isoformat() if twilio_message.date_updated else None,
                        'error_code': twilio_message.error_code,
                        'error_message': twilio_message.error_message
                    }
                    
                    db.session.commit()
            except Exception as e:
                current_app.logger.error(f"Error fetching message status from Twilio: {str(e)}")
    
    return jsonify({
        'message_id': message.id,
        'external_id': message.external_id,
        'status': message.status.value,
        'error_code': message.error_code,
        'error_message': message.error_message,
        'last_updated': message.updated_at.isoformat() if message.updated_at else None
    })

@api_bp.route('/messages/stats', methods=['GET'])
@jwt_required()
@handle_validation_errors
def get_message_stats():
    """Get message statistics"""
    # Get date range from query parameters (default to last 30 days)
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=30)
    
    try:
        if 'start_date' in request.args:
            start_date = datetime.fromisoformat(request.args['start_date'].replace('Z', '+00:00'))
        if 'end_date' in request.args:
            end_date = datetime.fromisoformat(request.args['end_date'].replace('Z', '+00:00'))
    except (ValueError, TypeError) as e:
        raise ValidationError(f'Invalid date format: {str(e)}. Use ISO 8601 format.')
    
    # Calculate time range in days
    days = (end_date - start_date).days
    if days <= 0:
        raise ValidationError('End date must be after start date')
    
    # Get total message count
    total_messages = Message.query.filter(
        Message.created_at.between(start_date, end_date)
    ).count()
    
    # Get message status counts
    status_counts = db.session.query(
        Message.status,
        db.func.count(Message.id)
    ).filter(
        Message.created_at.between(start_date, end_date)
    ).group_by(Message.status).all()
    
    # Calculate delivery rate (delivered + read / total sent)
    delivered_count = sum(
        count for status, count in status_counts 
        if status in [MessageStatus.DELIVERED.value, MessageStatus.READ.value]
    )
    
    sent_count = sum(
        count for status, count in status_counts
        if status != MessageStatus.FAILED.value
    )
    
    delivery_rate = (delivered_count / sent_count * 100) if sent_count > 0 else 0
    
    # Get error breakdown
    error_breakdown = db.session.query(
        Message.error_code,
        db.func.count(Message.id)
    ).filter(
        Message.created_at.between(start_date, end_date),
        Message.status == MessageStatus.FAILED.value
    ).group_by(Message.error_code).all()
    
    # Get messages per day for the time period
    messages_per_day = db.session.query(
        db.func.date(Message.created_at).label('date'),
        db.func.count(Message.id).label('count')
    ).filter(
        Message.created_at.between(start_date, end_date)
    ).group_by('date').order_by('date').all()
    
    # Format the response
    return jsonify({
        'time_period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'days': days
        },
        'total_messages': total_messages,
        'status_counts': {status: count for status, count in status_counts},
        'delivery_rate': round(delivery_rate, 2),
        'error_breakdown': {code: count for code, count in error_breakdown if code},
        'messages_per_day': [
            {'date': date.isoformat(), 'count': count} 
            for date, count in messages_per_day
        ]
    })

    
