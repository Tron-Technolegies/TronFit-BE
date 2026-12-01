
import json

from django.conf import settings
from twilio.rest import Client


def send_workout_whatsapp(member, workout_day):

    if not member.phone:
        raise ValueError("Member has no phone number")

    phone = str(member.phone).strip()

    # Example: Indian phone number
    if len(phone) == 10 and phone.isdigit():
        phone = "+91" + phone

    if not (
        phone.startswith("+")
        and phone[1:].isdigit()
    ):
        raise ValueError("Invalid WhatsApp number")

    exercises = workout_day.exercises or []

    workout_details = "\n".join(
        f"{i}. {exercise['name']} - "
        f"{exercise['sets']} sets x "
        f"{exercise['reps']} reps"
        for i, exercise in enumerate(exercises, 1)
    )

    client = Client(
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN,
    )

    message = client.messages.create(
        from_=settings.TWILIO_WHATSAPP_FROM,
        to=f"whatsapp:{phone}",
        content_sid=settings.TWILIO_CONTENT_SID,
        content_variables=json.dumps({
            "1": member.name or "Member",
            "2": workout_day.name,
            "3": workout_details,
        }),
    )

    return message.sid
