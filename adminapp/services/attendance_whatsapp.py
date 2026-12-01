from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from workouts.models import (
    MemberWorkoutPlan,
    WorkoutWhatsAppLog,
)
from workouts.tasks import send_workout_message


INDIA_TZ = ZoneInfo("Asia/Kolkata")


def process_attendance_whatsapp(attendance):

    # Only explicit IN events
    if attendance.punch_type != "IN":
        return "NOT_PUNCH_IN"

    mapping = attendance.biometric_mapping

    if not mapping or not mapping.member_id:
        return "MEMBER_NOT_LINKED"

    if not mapping.is_active:
        return "MAPPING_INACTIVE"

    member = mapping.member

    if member.tenant_id != attendance.tenant_id:
        return "TENANT_MISMATCH"

    workout_date = timezone.localtime(
        attendance.punch_time,
        INDIA_TZ
    ).date()

    # Prevent old historical sync records from
    # automatically sending WhatsApp messages.
    if workout_date != timezone.localdate(
        timezone=INDIA_TZ
    ):
        return "HISTORICAL_ATTENDANCE"

    # Add your member WhatsApp opt-in check here.
    # Do not send if the member has not consented.

    with transaction.atomic():

        plan = (
            MemberWorkoutPlan.objects
            .select_for_update()
            .filter(
                member=member,
                template__tenant=member.tenant,
                is_active=True,
            )
            .first()
        )

        if not plan:
            return "NO_WORKOUT_ASSIGNED"

        workout_day = plan.template.days.filter(
            day_number=plan.current_day
        ).first()

        if not workout_day:
            return "WORKOUT_DAY_NOT_FOUND"

        log, created = (
            WorkoutWhatsAppLog.objects.get_or_create(
                member=member,
                workout_date=workout_date,
                defaults={
                    "workout_day": workout_day,
                    "status": "PENDING"
                }
            )
        )

        if not created:
            return "ALREADY_SCHEDULED_TODAY"

        transaction.on_commit(
            lambda log_id=log.pk:
                send_workout_message.delay(log_id)
        )

    return "WHATSAPP_QUEUED"