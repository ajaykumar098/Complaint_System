from rest_framework import serializers
from .models import User, Complaint, ComplaintEvidence, AdminResponse, ChatMessage, Notification


class UserSerializer(serializers.ModelSerializer):
    isAdmin = serializers.BooleanField(source='is_admin', read_only=True)
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'name', 'email', 'mobile', 'isAdmin', 'createdAt', 'updatedAt']
        read_only_fields = ['id', 'isAdmin', 'createdAt', 'updatedAt']


class UserPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'name', 'email', 'mobile']


class ComplaintEvidenceSerializer(serializers.ModelSerializer):
    fileName = serializers.CharField(source='file_name', read_only=True)
    filePath = serializers.CharField(source='file_path', read_only=True)
    locationType = serializers.CharField(source='location_type', read_only=True)
    locationAddress = serializers.CharField(source='location_address', read_only=True)
    locationLat = serializers.FloatField(source='location_lat', read_only=True)
    locationLng = serializers.FloatField(source='location_lng', read_only=True)
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)

    class Meta:
        model = ComplaintEvidence
        fields = [
            'id', 'fileName', 'filePath', 'type', 'locationType',
            'locationAddress', 'locationLat', 'locationLng', 'createdAt',
        ]
        read_only_fields = fields


class AdminResponseSerializer(serializers.ModelSerializer):
    responseText = serializers.CharField(source='response_text', read_only=True)
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)

    class Meta:
        model = AdminResponse
        fields = ['id', 'responseText', 'createdAt', 'updatedAt']
        read_only_fields = fields


class ChatMessageSerializer(serializers.ModelSerializer):
    senderType = serializers.CharField(source='sender_type', read_only=True)
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)

    class Meta:
        model = ChatMessage
        fields = ['id', 'senderType', 'message', 'createdAt']
        read_only_fields = fields


class NotificationSerializer(serializers.ModelSerializer):
    complaintIdStr = serializers.CharField(source='complaint_id_str', read_only=True)
    notificationId = serializers.CharField(source='notification_id', read_only=True)
    read = serializers.BooleanField(source='is_read', read_only=True)
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)

    class Meta:
        model = Notification
        fields = ['id', 'complaintIdStr', 'notificationId', 'message', 'type', 'read', 'createdAt']
        read_only_fields = fields


class ComplaintSerializer(serializers.ModelSerializer):
    complaintId = serializers.CharField(source='complaint_id', read_only=True)
    userId = serializers.CharField(source='user_id', read_only=True)
    userName = serializers.CharField(source='user_name', read_only=True)
    userMobile = serializers.CharField(source='user_mobile', read_only=True)
    userEmail = serializers.EmailField(source='user_email', read_only=True)
    locationAddress = serializers.CharField(source='location_address', read_only=True)
    locationLat = serializers.FloatField(source='location_lat', read_only=True)
    locationLng = serializers.FloatField(source='location_lng', read_only=True)
    evidence = ComplaintEvidenceSerializer(many=True, read_only=True)
    adminResponse = AdminResponseSerializer(source='admin_response', read_only=True)
    chatMessages = ChatMessageSerializer(source='chat_messages', many=True, read_only=True)
    notifications = NotificationSerializer(many=True, read_only=True)
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)

    class Meta:
        model = Complaint
        fields = [
            'id', 'complaintId', 'description', 'priority', 'status',
            'userId', 'userName', 'userMobile', 'userEmail',
            'locationAddress', 'locationLat', 'locationLng',
            'evidence', 'adminResponse', 'chatMessages', 'notifications',
            'createdAt', 'updatedAt',
        ]
        read_only_fields = fields


class ComplaintCreateSerializer(serializers.Serializer):
    description = serializers.CharField()
    priority = serializers.CharField()
    userId = serializers.CharField(source='user_id', max_length=50)
    userName = serializers.CharField(source='user_name', max_length=255, required=False, allow_blank=True, default='')
    userMobile = serializers.CharField(source='user_mobile', max_length=20, required=False, allow_blank=True, allow_null=True)
    userEmail = serializers.EmailField(source='user_email', required=False, allow_blank=True, allow_null=True)
    locationAddress = serializers.CharField(source='location_address', required=False, allow_blank=True, allow_null=True)
    locationLat = serializers.FloatField(source='location_lat', required=False, allow_null=True)
    locationLng = serializers.FloatField(source='location_lng', required=False, allow_null=True)

    def validate_priority(self, value):
        normalized = value.strip().upper()
        valid = {'LOW', 'MEDIUM', 'HIGH'}
        if normalized not in valid:
            raise serializers.ValidationError(f"Priority must be one of: {', '.join(sorted(valid))}")
        return normalized


class ComplaintUpdateSerializer(serializers.Serializer):
    description = serializers.CharField()
    priority = serializers.CharField()

    def validate_priority(self, value):
        normalized = value.strip().upper()
        valid = {'LOW', 'MEDIUM', 'HIGH'}
        if normalized not in valid:
            raise serializers.ValidationError(f"Priority must be one of: {', '.join(sorted(valid))}")
        return normalized


class RegisterRequestSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    email = serializers.EmailField()
    mobile = serializers.CharField(max_length=10, min_length=10)
    password = serializers.CharField(min_length=8)


class LoginRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField()


class AdminLoginRequestSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


class StatusUpdateRequestSerializer(serializers.Serializer):
    status = serializers.CharField()

    def validate_status(self, value):
        normalized = value.strip().upper()
        valid = {'SENT', 'IN_PROGRESS', 'RESOLVED', 'REJECTED', 'CANCELLED'}
        if normalized not in valid:
            raise serializers.ValidationError(f"Status must be one of: {', '.join(sorted(valid))}")
        return normalized


class AdminResponseRequestSerializer(serializers.Serializer):
    responseText = serializers.CharField()


class SendMessageRequestSerializer(serializers.Serializer):
    senderId = serializers.CharField(required=False, allow_blank=True, default='')
    senderType = serializers.CharField()
    message = serializers.CharField()

    def validate_senderType(self, value):
        normalized = value.strip().upper()
        if normalized == 'ADMIN':
            return 'ADMIN'
        if normalized in {'CITIZEN', 'USER'}:
            return 'CITIZEN'
        raise serializers.ValidationError("senderType must be ADMIN, CITIZEN, or USER")


class AIChatRequestSerializer(serializers.Serializer):
    userId = serializers.CharField(allow_blank=True)
    message = serializers.CharField()


class AIChatResponseSerializer(serializers.Serializer):
    reply = serializers.CharField()


class DashboardStatsSerializer(serializers.Serializer):
    totalComplaints = serializers.IntegerField()
    statusCounts = serializers.DictField()
    priorityCounts = serializers.DictField()
