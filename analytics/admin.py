# analytics/admin.py
from django.contrib import admin
from .models import UploadedFile

@admin.register(UploadedFile)
class UploadedFileAdmin(admin.ModelAdmin):
    list_display = ('filename', 'uploaded_at') # Ensure these field names match your model
    list_filter = ('uploaded_at',)             # Ensure this field name matches your model
    search_fields = ('filename',)
    ordering = ('-uploaded_at',)