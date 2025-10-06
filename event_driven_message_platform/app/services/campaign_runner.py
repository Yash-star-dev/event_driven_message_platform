from datetime import datetime, time
import os
import time as time_module
from typing import Dict, Any
from ..models import db, Campaign, CampaignStatus, Message, MessageStatus, UserConsentState, SendAudit, Template
from .segment_engine import evaluate_users
from ..utils import normalize_phone_number
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException


def _within_quiet_hours(campaign: Campaign, now: datetime) -> bool:
    if not campaign.quiet_hours_start or not campaign.quiet_hours_end:
        return False
    ntime = now.time()
    start = campaign.quiet_hours_start
    end = campaign.quiet_hours_end
    if start <= end:
        return start <= ntime <= end
    # over midnight window
    return ntime >= start or ntime <= end


def _twilio_client():
    sid = os.getenv('TWILIO_ACCOUNT_SID')
    tok = os.getenv('TWILIO_AUTH_TOKEN')
    if not sid or not tok:
        return None
    return Client(sid, tok)


def render_template(content: str, variables: Dict[str, Any]) -> str:
    try:
        return content.format(**(variables or {}))
    except Exception:
        return content


def run_campaign(campaign_id: int) -> Dict[str, Any]:
    """Synchronously process a campaign end-to-end for demo/test purposes.
    - evaluates segment
    - enforces consent and quiet hours
    - rate limits sends
    - records audits
    - sends via Twilio if configured; otherwise marks SENT in test mode
    """
    campaign = Campaign.query.get(campaign_id)
    if not campaign:
        return {'error': 'Campaign not found'}

    template: Template = campaign.template
    rules = campaign.segment.rules if campaign.segment else None

    campaign.status = CampaignStatus.RUNNING
    db.session.commit()

    users = evaluate_users(rules)
    now = datetime.utcnow()
    counts = {'eligible': 0, 'sent': 0, 'skipped_consent': 0, 'skipped_quiet_hours': 0, 'errors': 0}

    client = _twilio_client()

    for u in users:
        # consent enforcement
        if u.consent_state != UserConsentState.SUBSCRIBED:
            db.session.add(SendAudit(campaign_id=campaign.id, user_id=u.id,
                                     decision='skipped_consent', reason='User not subscribed'))
            counts['skipped_consent'] += 1
            continue
        # quiet hours enforcement
        if _within_quiet_hours(campaign, now):
            db.session.add(SendAudit(campaign_id=campaign.id, user_id=u.id,
                                     decision='skipped_quiet_hours', reason='Within quiet hours'))
            counts['skipped_quiet_hours'] += 1
            continue

        counts['eligible'] += 1
        text = render_template(template.content, {
            'first_name': u.first_name,
            'last_name': u.last_name,
            **(u.attributes or {})
        })
        msg = Message(recipient_id=u.id, campaign_id=campaign.id, content=text, status=MessageStatus.QUEUED)
        db.session.add(msg)
        db.session.flush()

        if client:
            try:
                twmsg = client.messages.create(
                    body=text,
                    from_=f"whatsapp:{os.getenv('TWILIO_WHATSAPP_NUMBER')}",
                    to=f"whatsapp:{u.phone_number}",
                    status_callback=f"{os.getenv('APP_URL')}/webhooks/twilio/status"
                )
                msg.external_id = twmsg.sid
                msg.status = MessageStatus(twmsg.status)
                msg.provider_meta = {'twilio_response': {'sid': twmsg.sid, 'status': twmsg.status}}
                db.session.add(SendAudit(campaign_id=campaign.id, user_id=u.id, decision='sent'))
                counts['sent'] += 1
            except TwilioRestException as e:
                msg.status = MessageStatus.FAILED
                msg.error_code = str(e.code) if getattr(e, 'code', None) else 'twilio_error'
                msg.error_message = str(getattr(e, 'msg', e))
                db.session.add(SendAudit(campaign_id=campaign.id, user_id=u.id, decision='error', reason=msg.error_message))
                counts['errors'] += 1
        else:
            # test mode
            msg.status = MessageStatus.SENT
            msg.provider_meta = {'test_mode': True}
            db.session.add(SendAudit(campaign_id=campaign.id, user_id=u.id, decision='sent', reason='test_mode'))
            counts['sent'] += 1

        db.session.commit()
        # simple rate limit: messages per minute
        per_min = max(1, campaign.rate_limit or 100)
        sleep_seconds = 60.0 / per_min
        time_module.sleep(min(sleep_seconds, 0.25))  # cap sleep for demo

    campaign.status = CampaignStatus.COMPLETED
    db.session.commit()
    return {'campaign_id': campaign.id, **counts}
