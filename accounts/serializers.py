from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import (
    validate_password,
)
from django.core.exceptions import ValidationError

from rest_framework import serializers


User = get_user_model()


class SignupSerializer(serializers.Serializer):

    gym_name = serializers.CharField(
        max_length=255
    )

    owner_name = serializers.CharField(
        max_length=150
    )

    email = serializers.EmailField(
        max_length=150
    )

    phone = serializers.CharField(
        max_length=20
    )

    location = serializers.CharField(
        max_length=255
    )

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128
    )

    confirm_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128
    )

    # =================================================
    # VALIDATE EMAIL
    # =================================================

    def validate_email(self, value):

        email = value.strip().lower()

        if User.objects.filter(
            email__iexact=email
        ).exists():

            raise serializers.ValidationError(
                "An account with this email already exists."
            )

        if User.objects.filter(
            username__iexact=email
        ).exists():

            raise serializers.ValidationError(
                "This login already exists."
            )

        return email

    # =================================================
    # VALIDATE PASSWORD
    # =================================================

    def validate(self, attrs):

        if attrs["password"] != attrs["confirm_password"]:

            raise serializers.ValidationError({
                "confirm_password":
                    "Passwords do not match."
            })

        user = User(
            username=attrs["email"],
            email=attrs["email"],
            first_name=attrs["owner_name"]
        )

        try:

            validate_password(
                attrs["password"],
                user=user
            )

        except ValidationError as exc:

            raise serializers.ValidationError({
                "password": exc.messages
            })

        return attrs