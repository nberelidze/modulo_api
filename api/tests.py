from unittest.mock import MagicMock, patch

from django.test import TestCase

from .patient_types import is_valid_partner_inno_id
from .serializers import CheckPatientExistsRequestSerializer
from .utils import find_patient_partner_id


class PartnerInnoIdValidationTests(TestCase):
    def test_georgian(self):
        self.assertTrue(is_valid_partner_inno_id('01234567890', None))
        self.assertTrue(is_valid_partner_inno_id('01234567890', ''))
        self.assertFalse(is_valid_partner_inno_id('0123456789', None))
        self.assertFalse(is_valid_partner_inno_id('01234567890\n', None))

    def test_foreign_citizen(self):
        self.assertTrue(is_valid_partner_inno_id('AB-12/3', 'foreign_citizen'))
        self.assertFalse(is_valid_partner_inno_id('--//', 'foreign_citizen'))
        self.assertFalse(is_valid_partner_inno_id('AB 12', 'foreign_citizen'))

    def test_anonymous_animal_and_unknown(self):
        self.assertTrue(is_valid_partner_inno_id('anything at all', 'anonymous'))
        self.assertTrue(is_valid_partner_inno_id('x', 'animal'))
        self.assertFalse(is_valid_partner_inno_id('   ', 'animal'))
        self.assertFalse(is_valid_partner_inno_id('x', 'other'))


class CheckPatientSerializerTests(TestCase):
    def validate(self, **data):
        data.setdefault('mobilePhone', '555123456')
        serializer = CheckPatientExistsRequestSerializer(data=data)
        return serializer, serializer.is_valid()

    def test_backward_compatible_default(self):
        serializer, valid = self.validate(personalNumber='012-345-678-90')
        self.assertTrue(valid)
        self.assertEqual(serializer.validated_data['personalNumber'], '01234567890')
        self.assertEqual(serializer.validated_data['patientType'], 'georgian_citizen')

    def test_georgian_rejects_short_number(self):
        _, valid = self.validate(personalNumber='123')
        self.assertFalse(valid)

    def test_foreign_citizen_is_not_digit_stripped(self):
        serializer, valid = self.validate(personalNumber=' AB-12/3 ', patientType='foreign_citizen')
        self.assertTrue(valid)
        self.assertEqual(serializer.validated_data['personalNumber'], 'AB-12/3')

    def test_foreign_citizen_invalid_chars(self):
        _, valid = self.validate(personalNumber='AB#12', patientType='foreign_citizen')
        self.assertFalse(valid)

    def test_unknown_type(self):
        _, valid = self.validate(personalNumber='AB12', patientType='alien')
        self.assertFalse(valid)

    def test_georgian_phone_still_required_for_all_types(self):
        _, valid = self.validate(personalNumber='x', patientType='animal', mobilePhone='12345')
        self.assertFalse(valid)


class FindPatientPartnerIdTests(TestCase):
    def run_query(self, patient_type):
        cursor = MagicMock()
        cursor.fetchone.return_value = (7,)
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch('api.utils.get_oerp_connection', return_value=conn):
            partner_id = find_patient_partner_id('X1', '555123456', patient_type)
        sql, params = cursor.execute.call_args[0]
        return partner_id, sql, params

    def test_georgian_filters_blank_special_type(self):
        partner_id, sql, params = self.run_query('georgian_citizen')
        self.assertEqual(partner_id, 7)
        self.assertIn("COALESCE(special_type, '') = ''", sql)
        self.assertEqual(params, ('X1', '555123456'))

    def test_special_type_is_filtered(self):
        _, sql, params = self.run_query('animal')
        self.assertIn('special_type = %s', sql)
        self.assertEqual(params, ('X1', 'animal', '555123456'))
