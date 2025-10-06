from datetime import datetime
from enum import Enum
from werkzeug.security import generate_password_hash, check_password_hash

from . import db

# Association Tables
user_subscriptions = db.Table('user_subscriptions',
    db.Column('user_id', db.Integer, db.ForeignKey('users.id'), primary_key=True),
    db.Column('topic_id', db.Integer, db.ForeignKey('topics.id'), primary_key=True),
    db.Column('created_at', db.DateTime, default=datetime.utcnow)
)

class UserConsentState(Enum):
    SUBSCRIBED = 'subscribed'
    UNSUBSCRIBED = 'unsubscribed'
    PENDING_VERIFICATION = 'pending_verification'

class MessageStatus(Enum):    
    QUEUED = 'queued'
    SENDING = 'sending'
    SENT = 'sent'
    DELIVERED = 'delivered'
    READ = 'read'
    FAILED = 'failed'
    UNDELIVERED = 'undelivered'

class CampaignStatus(Enum):
    DRAFT = 'draft'
    SCHEDULED = 'scheduled'
    RUNNING = 'running'
    PAUSED = 'paused'
    COMPLETED = 'completed'
    CANCELLED = 'cancelled'


class UserRole(Enum):
    ADMIN = 'admin'
    USER = 'user'

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    phone_number = db.Column(db.String(20), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=True)
    first_name = db.Column(db.String(50), nullable=True)
    last_name = db.Column(db.String(50), nullable=True)
    attributes = db.Column(db.JSON, default=dict, nullable=False)
    consent_state = db.Column(db.Enum(UserConsentState), 
                            default=UserConsentState.PENDING_VERIFICATION,
                            nullable=False)
    role = db.Column(db.Enum(UserRole), default=UserRole.USER, nullable=False)
    password_hash = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    subscriptions = db.relationship('Topic', secondary=user_subscriptions, 
                                  lazy='dynamic', backref=db.backref('subscribers', lazy=True))
    messages = db.relationship('Message', backref='recipient', lazy=True)
    
    def __repr__(self):
        return f'<User {self.phone_number}>'
    
    # Auth helpers
    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password: str) -> bool:
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)
    
    def has_subscription(self, topic_name):
        return self.subscriptions.filter_by(name=topic_name).first() is not None
    
    def add_subscription(self, topic):
        if not self.has_subscription(topic.name):
            self.subscriptions.append(topic)
            return True
        return False
    
    def remove_subscription(self, topic):
        if self.has_subscription(topic.name):
            self.subscriptions.remove(topic)
            return True
        return False
    
    def to_dict(self):
        return {
            'id': self.id,
            'phone_number': self.phone_number,
            'email': self.email,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'attributes': self.attributes or {},
            'consent_state': self.consent_state.value,
            'role': self.role.value,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

class Topic(db.Model):
    __tablename__ = 'topics'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Topic {self.name}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

class Segment(db.Model):
    __tablename__ = 'segments'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    rules = db.Column(db.JSON, nullable=False)  # Store segment rules as JSON
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    campaigns = db.relationship('Campaign', backref='segment', lazy=True)
    
    def __repr__(self):
        return f'<Segment {self.name}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'rules': self.rules,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

class Template(db.Model):
    __tablename__ = 'templates'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    variables = db.Column(db.JSON, default=list)  # List of template variables
    locale = db.Column(db.String(10), default='en')
    channel = db.Column(db.String(20), default='whatsapp')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    campaigns = db.relationship('Campaign', backref='template', lazy=True)
    
    def __repr__(self):
        return f'<Template {self.name}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'content': self.content,
            'variables': self.variables or [],
            'locale': self.locale,
            'channel': self.channel,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

class Campaign(db.Model):
    __tablename__ = 'campaigns'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.Enum(CampaignStatus), default=CampaignStatus.DRAFT, nullable=False)
    scheduled_for = db.Column(db.DateTime, nullable=True)
    segment_id = db.Column(db.Integer, db.ForeignKey('segments.id'), nullable=False)
    template_id = db.Column(db.Integer, db.ForeignKey('templates.id'), nullable=False)
    rate_limit = db.Column(db.Integer, default=100)  # Messages per minute
    quiet_hours_start = db.Column(db.Time, default=None)
    quiet_hours_end = db.Column(db.Time, default=None)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    messages = db.relationship('Message', backref='campaign', lazy=True)
    
    def __repr__(self):
        return f'<Campaign {self.name}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'status': self.status.value,
            'scheduled_for': self.scheduled_for.isoformat() if self.scheduled_for else None,
            'segment_id': self.segment_id,
            'template_id': self.template_id,
            'rate_limit': self.rate_limit,
            'quiet_hours_start': self.quiet_hours_start.isoformat() if self.quiet_hours_start else None,
            'quiet_hours_end': self.quiet_hours_end.isoformat() if self.quiet_hours_end else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

class Message(db.Model):
    __tablename__ = 'messages'
    
    id = db.Column(db.Integer, primary_key=True)
    external_id = db.Column(db.String(100), nullable=True, index=True)  # Twilio SID
    recipient_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    campaign_id = db.Column(db.Integer, db.ForeignKey('campaigns.id'), nullable=True)
    content = db.Column(db.Text, nullable=False)
    status = db.Column(db.Enum(MessageStatus), default=MessageStatus.QUEUED, nullable=False)
    error_code = db.Column(db.String(50), nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    provider_meta = db.Column(db.JSON, default=dict, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Message {self.id} to {self.recipient.phone_number} ({self.status})>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'external_id': self.external_id,
            'recipient_id': self.recipient_id,
            'campaign_id': self.campaign_id,
            'content': self.content,
            'status': self.status.value,
            'error_code': self.error_code,
            'error_message': self.error_message,
            'metadata': self.provider_meta or {},
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

class InboundMessage(db.Model):
    __tablename__ = 'inbound_messages'
    
    id = db.Column(db.Integer, primary_key=True)
    message_sid = db.Column(db.String(100), unique=True, nullable=False)
    from_number = db.Column(db.String(20), nullable=False, index=True)
    to_number = db.Column(db.String(20), nullable=False)
    body = db.Column(db.Text, nullable=False)
    raw_data = db.Column(db.JSON, nullable=False)  # Store complete webhook payload
    processed = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<InboundMessage {self.message_sid} from {self.from_number}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'message_sid': self.message_sid,
            'from_number': self.from_number,
            'to_number': self.to_number,
            'body': self.body,
            'raw_data': self.raw_data,
            'processed': self.processed,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }

class DeliveryReceipt(db.Model):
    __tablename__ = 'delivery_receipts'
    
    id = db.Column(db.Integer, primary_key=True)
    message_sid = db.Column(db.String(100), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False)
    error_code = db.Column(db.String(20), nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    raw_data = db.Column(db.JSON, nullable=False)  # Store complete webhook payload
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    message = db.relationship('Message', 
                             primaryjoin="foreign(Message.external_id)==DeliveryReceipt.message_sid",
                             uselist=False,
                             viewonly=True)
    
    def __repr__(self):
        return f'<DeliveryReceipt for {self.message_sid}: {self.status}>'

class SendAudit(db.Model):
    __tablename__ = 'send_audits'
    
    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey('campaigns.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    decision = db.Column(db.String(50), nullable=False)  # sent, skipped_consent, skipped_quiet_hours, error
    reason = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', lazy=True)
    campaign = db.relationship('Campaign', lazy=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'campaign_id': self.campaign_id,
            'user_id': self.user_id,
            'decision': self.decision,
            'reason': self.reason,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
