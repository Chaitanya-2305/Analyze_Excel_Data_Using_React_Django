# Serializer for UploadedData
# analytics/serializers.py
from rest_framework import serializers
from .models import UploadedFile

class UploadedDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = UploadedFile
        fields = ['id', 'filename', 'uploaded_at']


# Serializer for CustomUser registration (for dj-rest-auth)
from dj_rest_auth.registration.serializers import RegisterSerializer
from django.contrib.auth import get_user_model

User = get_user_model()

class CustomRegisterSerializer(RegisterSerializer):
    username = serializers.CharField(required=True)
    email = serializers.EmailField(required=True)

    def get_cleaned_data(self):
        data = super().get_cleaned_data()
        data['username'] = self.validated_data.get('username', '')
        data['email'] = self.validated_data.get('email', '')
        return data
