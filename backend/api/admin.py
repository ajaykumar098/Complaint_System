from django.contrib import admin
from .models import User, Complaint, ComplaintEvidence, AdminResponse, ChatMessage, Notification


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'email', 'mobile', 'is_admin', 'created_at']
    list_filter = ['is_admin', 'created_at']
    search_fields = ['name', 'email', 'mobile']


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ['id', 'complaint_id', 'status', 'priority', 'user_name', 'created_at']
    list_filter = ['status', 'priority', 'created_at']
    search_fields = ['complaint_id', 'user_name', 'user_email']


@admin.register(ComplaintEvidence)
class ComplaintEvidenceAdmin(admin.ModelAdmin):
    list_display = ['id', 'complaint', 'file_name', 'type', 'created_at']
    list_filter = ['type', 'created_at']


@admin.register(AdminResponse)
class AdminResponseAdmin(admin.ModelAdmin):
    list_display = ['id', 'complaint', 'created_at', 'updated_at']


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ['id', 'complaint', 'sender_type', 'created_at']
    list_filter = ['sender_type', 'created_at']


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['id', 'complaint', 'type', 'is_read', 'created_at']
    list_filter = ['type', 'is_read', 'created_at']
