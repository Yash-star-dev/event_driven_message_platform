from flask import Blueprint, request, current_app, jsonify
from twilio.twiml.messaging_response import MessagingResponse
from ..models import db, InboundMessage, DeliveryReceipt, Message, User, UserConsentState, Topic
from ..utils import normalize_phone_number
from datetime import datetime
import re

webhooks_bp = Blueprint('webhooks', __name__)

# Command patterns
COMMAND_PATTERNS = {
    'START': re.compile(r'^start$', re.IGNORECASE),
    'STOP': re.compile(r'^stop$', re.IGNORECASE),
    'SUBSCRIBE': re.compile(r'^subscribe\s+(\w+)$', re.IGNORECASE),
    'UNSUBSCRIBE': re.compile(r'^unsubscribe\s+(\w+)$', re.IGNORECASE),
    'HELP': re.compile(r'^help$', re.IGNORECASE)
}

@webhooks_bp.route('/twilio/inbound', methods=['POST'])
def twilio_inbound_webhook():
    """Handle incoming WhatsApp messages from Twilio"""
    try:
        # Log the raw request data
        current_app.logger.info(f"Inbound webhook received: {request.form}")
        
        # Extract message data
        message_sid = request.form.get('MessageSid')
        from_number = request.form.get('From', '').replace('whatsapp:', '')
        to_number = request.form.get('To', '').replace('whatsapp:', '')
        body = request.form.get('Body', '').strip()
        
        # Store the raw message
        inbound_msg = InboundMessage(
            message_sid=message_sid,
            from_number=from_number,
            to_number=to_number,
            body=body,
            raw_data=request.form.to_dict()
        )
        
        db.session.add(inbound_msg)
        db.session.commit()
        
        # Process the message
        response = process_inbound_message(from_number, body)
        
        # Create TwiML response
        resp = MessagingResponse()
        resp.message(response)
        
        return str(resp), 200
        
    except Exception as e:
        current_app.logger.error(f"Error processing inbound message: {str(e)}", exc_info=True)
        return jsonify({'error': 'Internal server error'}), 500

def process_inbound_message(phone_number, message_body):
    """Process an incoming message and return a response"""
    # Normalize the phone number
    phone_number = normalize_phone_number(phone_number)
    
    # Get or create the user
    user = User.query.filter_by(phone_number=phone_number).first()
    if not user:
        user = User(phone_number=phone_number)
        db.session.add(user)
        db.session.commit()
    
    # Check for commands
    message_body_lower = message_body.lower().strip()
    
    # Check for START command
    if COMMAND_PATTERNS['START'].match(message_body_lower):
        user.consent_state = UserConsentState.SUBSCRIBED
        db.session.commit()
        return "Welcome! You've successfully subscribed to our messaging service. Send 'HELP' to see available commands."
    
    # Check for STOP command
    elif COMMAND_PATTERNS['STOP'].match(message_body_lower):
        user.consent_state = UserConsentState.UNSUBSCRIBED
        db.session.commit()
        return "You have been unsubscribed from all messages. You won't receive any further messages from us. Text 'START' to resubscribe."
    
    # Check for SUBSCRIBE command
    subscribe_match = COMMAND_PATTERNS['SUBSCRIBE'].match(message_body_lower)
    if subscribe_match:
        topic_name = subscribe_match.group(1).lower()
        topic = Topic.query.filter_by(name=topic_name).first()
        
        if not topic:
            return f"Error: Topic '{topic_name}' does not exist."
        
        if user.add_subscription(topic):
            db.session.commit()
            return f"You've been subscribed to '{topic_name}' updates!"
        else:
            return f"You're already subscribed to '{topic_name}'."
    
    # Check for UNSUBSCRIBE command
    unsubscribe_match = COMMAND_PATTERNS['UNSUBSCRIBE'].match(message_body_lower)
    if unsubscribe_match:
        topic_name = unsubscribe_match.group(1).lower()
        topic = Topic.query.filter_by(name=topic_name).first()
        
        if not topic:
            return f"Error: Topic '{topic_name}' does not exist."
        
        if user.remove_subscription(topic):
            db.session.commit()
            return f"You've been unsubscribed from '{topic_name}' updates."
        else:
            return f"You're not subscribed to '{topic_name}'."
    
    # Check for HELP command
    elif COMMAND_PATTERNS['HELP'].match(message_body_lower):
        return (
            "Available commands:\n"
            "• START - Subscribe to messages\n"
            "• STOP - Unsubscribe from all messages\n"
            "• SUBSCRIBE [topic] - Subscribe to a specific topic\n"
            "• UNSUBSCRIBE [topic] - Unsubscribe from a topic\n"
            "• HELP - Show this help message"
        )
    
    # Default response for unrecognized commands
    return (
        "Sorry, I didn't understand that command. "
        "Send 'HELP' to see available commands."
    )

@webhooks_bp.route('/twilio/status', methods=['POST'])
def twilio_status_webhook():
    """Handle message status callbacks from Twilio"""
    try:
        # Log the status update
        current_app.logger.info(f"Status webhook received: {request.form}")
        
        # Extract status data
        message_sid = request.form.get('MessageSid')
        message_status = request.form.get('MessageStatus')
        error_code = request.form.get('ErrorCode')
        error_message = request.form.get('ErrorMessage')
        
        # Store the delivery receipt
        receipt = DeliveryReceipt(
            message_sid=message_sid,
            status=message_status,
            error_code=error_code,
            error_message=error_message,
            raw_data=request.form.to_dict()
        )
        
        db.session.add(receipt)
        
        # Update the message status if the message exists in our system
        message = Message.query.filter_by(external_id=message_sid).first()
        if message:
            if message_status in ['sent', 'delivered', 'read', 'failed', 'undelivered']:
                message.status = message_status
                if error_code:
                    message.error_code = error_code
                if error_message:
                    message.error_message = error_message
        
        db.session.commit()
        
        return '', 200
        
    except Exception as e:
        current_app.logger.error(f"Error processing status callback: {str(e)}", exc_info=True)
        return jsonify({'error': 'Internal server error'}), 500
