from typing import List, Dict, Any
from sqlalchemy import or_, and_
from ..models import db, User

SUPPORTED_OPERATORS = {
    'equals', 'not_equals', 'contains', 'not_contains',
    'starts_with', 'ends_with', 'in', 'not_in'
}

PROFILE_FIELDS = {'phone_number', 'email', 'first_name', 'last_name'}


def _get_attr(user: User, field: str):
    if field in PROFILE_FIELDS:
        return getattr(user, field)
    # support attributes.<key>
    if field.startswith('attributes.'):
        key = field.split('.', 1)[1]
        return (user.attributes or {}).get(key)
    # fallback: try attributes field name directly
    return (user.attributes or {}).get(field)


def _match(value, operator: str, expected):
    if operator == 'equals':
        return value == expected
    if operator == 'not_equals':
        return value != expected
    if value is None:
        return False
    val = str(value)
    exp = str(expected)
    if operator == 'contains':
        return exp.lower() in val.lower()
    if operator == 'not_contains':
        return exp.lower() not in val.lower()
    if operator == 'starts_with':
        return val.lower().startswith(exp.lower())
    if operator == 'ends_with':
        return val.lower().endswith(exp.lower())
    if operator == 'in':
        return val in (expected or [])
    if operator == 'not_in':
        return val not in (expected or [])
    return False


def evaluate_users(rules: Dict[str, Any]) -> List[User]:
    """Evaluate segment rules against all users.
    Rules format:
    {
      "conditions": [
        {"field": "attributes.country", "operator": "equals", "value": "US"},
        {"field": "first_name", "operator": "starts_with", "value": "J"}
      ],
      "logical_operator": "and" | "or"
    }
    """
    if not rules or 'conditions' not in rules:
        return User.query.all()

    conds = rules.get('conditions', [])
    logic = (rules.get('logical_operator') or 'and').lower()
    if logic not in {'and', 'or'}:
        logic = 'and'

    matched: List[User] = []
    for user in User.query.all():
        results = []
        for c in conds:
            field = c.get('field')
            operator = (c.get('operator') or '').lower()
            expected = c.get('value')
            if not field or operator not in SUPPORTED_OPERATORS:
                continue
            val = _get_attr(user, field)
            results.append(_match(val, operator, expected))
        if not results:
            continue
        ok = all(results) if logic == 'and' else any(results)
        if ok:
            matched.append(user)
    return matched
