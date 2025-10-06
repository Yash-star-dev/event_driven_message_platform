from flask import request, jsonify
from flask_jwt_extended import jwt_required
from . import api_bp
from ..models import db, InboundMessage
from ..utils import handle_validation_errors

@api_bp.route('/inbound', methods=['GET'])
@jwt_required()
@handle_validation_errors
def list_inbound():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)

    q = InboundMessage.query.order_by(InboundMessage.created_at.desc())
    pagination = q.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        'items': [m.to_dict() for m in pagination.items],
        'page': page,
        'per_page': per_page,
        'total': pagination.total,
        'pages': pagination.pages
    })
