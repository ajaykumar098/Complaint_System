from django.db import models
from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
import uuid


class UserManager(DjangoUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        username = extra_fields.pop('username', email)
        return super().create_user(username=username, email=email, password=password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_admin', True)
        username = extra_fields.pop('username', email)
        return super().create_superuser(username=username, email=email, password=password, **extra_fields)


class User(AbstractUser):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    mobile = models.CharField(max_length=10)
    is_admin = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name', 'mobile']

    class Meta:
        db_table = 'users'

    def __str__(self):
        return self.email


class Complaint(models.Model):
    PRIORITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
    ]
    STATUS_CHOICES = [
        ('SENT', 'Sent'),
        ('IN_PROGRESS', 'In Progress'),
        ('RESOLVED', 'Resolved'),
        ('REJECTED', 'Rejected'),
        ('CANCELLED', 'Cancelled'),
    ]

    id = models.BigAutoField(primary_key=True)
    complaint_id = models.CharField(max_length=50, unique=True)
    description = models.TextField()
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SENT')
    user_id = models.CharField(max_length=50)
    user_name = models.CharField(max_length=255)
    user_mobile = models.CharField(max_length=20, blank=True, null=True)
    user_email = models.EmailField(blank=True, null=True)
    location_address = models.TextField(blank=True, null=True)
    location_lat = models.FloatField(blank=True, null=True)
    location_lng = models.FloatField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'complaints'
        ordering = ['-created_at']

    def __str__(self):
        return self.complaint_id


class ComplaintEvidence(models.Model):
    EVIDENCE_TYPE_CHOICES = [
        ('IMAGE', 'Image'),
        ('VIDEO', 'Video'),
    ]
    LOCATION_TYPE_CHOICES = [
        ('EMBEDDED', 'Embedded'),
        ('ATTACHED', 'Attached'),
        ('NONE', 'None'),
    ]

    id = models.BigAutoField(primary_key=True)
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name='evidence')
    file_name = models.CharField(max_length=255)
    file_path = models.URLField(max_length=1000)
    type = models.CharField(max_length=10, choices=EVIDENCE_TYPE_CHOICES)
    location_type = models.CharField(max_length=10, choices=LOCATION_TYPE_CHOICES, default='NONE')
    location_address = models.TextField(blank=True, null=True)
    location_lat = models.FloatField(blank=True, null=True)
    location_lng = models.FloatField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'complaint_evidence'

    def __str__(self):
        return f"{self.file_name} ({self.type})"


class AdminResponse(models.Model):
    id = models.BigAutoField(primary_key=True)
    complaint = models.OneToOneField(Complaint, on_delete=models.CASCADE, related_name='admin_response')
    response_text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'admin_responses'

    def __str__(self):
        return f"Response for {self.complaint.complaint_id}"


class ChatMessage(models.Model):
    SENDER_CHOICES = [
        ('CITIZEN', 'Citizen'),
        ('ADMIN', 'Admin'),
    ]

    id = models.BigAutoField(primary_key=True)
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name='chat_messages')
    sender_type = models.CharField(max_length=10, choices=SENDER_CHOICES)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'chat_messages'
        ordering = ['created_at']

    def __str__(self):
        return f"{self.sender_type}: {self.message[:30]}"


class Notification(models.Model):
    NOTIFICATION_TYPE_CHOICES = [
        ('SUBMITTED', 'Submitted'),
        ('IN_PROGRESS', 'In Progress'),
        ('RESOLVED', 'Resolved'),
        ('REJECTED', 'Rejected'),
        ('ADMIN_RESPONSE', 'Admin Response'),
    ]

    id = models.BigAutoField(primary_key=True)
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name='notifications')
    complaint_id_str = models.CharField(max_length=50)
    notification_id = models.CharField(max_length=100, unique=True, default=uuid.uuid4)
    message = models.TextField()
    type = models.CharField(max_length=20, choices=NOTIFICATION_TYPE_CHOICES)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.type}: {self.message[:30]}"
