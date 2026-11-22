from unittest.mock import patch

from backend.skills.whatsapp import send_whatsapp_message, whatsapp_from_command


@patch('backend.skills.whatsapp._load_contacts', return_value={'mom': '919876543210'})
@patch('backend.skills.whatsapp.webbrowser.open')
def test_whatsapp_command(_mock_open, _mock_contacts):
    result = whatsapp_from_command('whatsapp mom saying I am on my way')
    assert result and 'WhatsApp' in result
    _mock_open.assert_called_once()


@patch('backend.skills.whatsapp._load_contacts', return_value={})
def test_unknown_contact(_mock_contacts):
    assert 'do not have' in send_whatsapp_message('unknown', 'hi').lower()
