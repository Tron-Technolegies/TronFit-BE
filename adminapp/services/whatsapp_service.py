import json
from django.conf import settings
from twilio.rest import Client


def send_workout_whatsapp(
    phone,
    member_name,
    workout_name,
    workout_details,
):
    client = Client(
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN
    )

    phone = str(phone).strip()

    # Example normalization for Indian mobile numbers.
    # Validate country code in production.
    if len(phone) == 10 and phone.isdigit():
        phone = "+91" + phone

    if not phone.startswith("+"):
        raise ValueError("Invalid phone number")

    if not phone[1:].isdigit():
        raise ValueError("Invalid phone number")

    message = client.messages.create(
        from_=settings.TWILIO_WHATSAPP_FROM,
        to=f"whatsapp:{phone}",
        content_sid=settings.TWILIO_CONTENT_SID,
        content_variables=json.dumps({
            "1": member_name,
            "2": workout_name,
            "3": workout_details,
        }),
    )

    return message.sid