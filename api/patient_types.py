import re

GEORGIAN_CITIZEN = 'georgian_citizen'

# API patient type -> res_partner.special_type value (None means blank/NULL)
PATIENT_TYPE_TO_SPECIAL_TYPE = {
    GEORGIAN_CITIZEN: None,
    'foreign_citizen': 'foreign_citizen',
    'anonymous': 'anonymous',
    'animal': 'animal',
}

PATIENT_TYPE_CHOICES = list(PATIENT_TYPE_TO_SPECIAL_TYPE)


def is_valid_partner_inno_id(inno_id, special_type):
    """Validate a personal ID according to the partner's special type (mirrors OpenERP)."""
    if not inno_id:
        return False

    value = str(inno_id)
    if not value.strip():
        return False

    if not special_type:
        return bool(re.match(r'^[0-9]{11}\Z', value))

    if special_type == 'foreign_citizen':
        return (any(char.isalnum() for char in value) and
                all(char.isalnum() or char in '-/' for char in value))

    if special_type in ('anonymous', 'animal'):
        return True

    return False
