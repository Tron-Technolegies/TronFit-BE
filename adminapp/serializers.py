from rest_framework import serializers
from .models import GymEquipment


class GymEquipmentSerializer(serializers.ModelSerializer):
    branch_id = serializers.IntegerField(read_only=True, allow_null=True)
    branch_name = serializers.CharField(
        source="branch.name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = GymEquipment
        fields = [
            "id",
            "name",
            "quantity",
            "weight",
            "is_available",
            "branch_id",
            "branch_name",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "branch_id",
            "branch_name",
        ]
