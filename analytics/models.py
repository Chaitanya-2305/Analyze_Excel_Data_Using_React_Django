# accounts/models.py

from django.contrib.auth.models import AbstractUser
from django.db import models

class CustomUser(AbstractUser):
    full_name = models.CharField(max_length=150, blank=True)


# analytics/models.py
from django.db import models

class Response(models.Model):
    # Your model fields here, e.g.:
    topic = models.CharField(max_length=255)
    subtopic = models.CharField(max_length=255)
    response_text = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
            
            return f"Response to '{self.topic}'"




class UploadedFile(models.Model):
    file = models.FileField(upload_to='uploads/', null=True)
    filename = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.filename
    
class AnalyticsResponse(models.Model):
    topic = models.CharField(max_length=255)
    subtopic = models.CharField(max_length=255)
    response_text = models.TextField()

    def __str__(self):
        return f"{self.topic}: {self.subtopic}"
