from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


class CompteSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "password", "password_confirm"]

    # def validate_email(self, value):
    #     if User.objects.filter(email__iexact=value).exists():
    #         raise serializers.ValidationError("Ce courriel est déjà utilisé.")
    #     return value

    def validate(self, data):
        if data["password"] != data["password_confirm"]:
            raise serializers.ValidationError(
                {"password_confirm": "Les mots de passe ne correspondent pas."}
            )
        try:
            validate_password(data["password"], user=User(username=data["username"]))
        except DjangoValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)})
        return data

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        return User.objects.create_user(**validated_data)


class ProfilSerializer(serializers.ModelSerializer):
    nb_voyages_possedes = serializers.IntegerField(source="voyages_possedes.count", read_only=True)
    nb_voyages_participes = serializers.IntegerField(source="voyages_participes.count", read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "date_joined",
                  "nb_voyages_possedes", "nb_voyages_participes"]
        read_only_fields = fields
