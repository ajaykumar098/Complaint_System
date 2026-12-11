import logging
import os
from datetime import datetime, timezone

import cloudinary
import cloudinary.uploader
import requests
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password
from django.core.files.storage import FileSystemStorage
from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    User, Complaint, ComplaintEvidence, AdminResponse,
    ChatMessage, Notification
)
from .serializers import (
    UserSerializer, ComplaintSerializer, ComplaintCreateSerializer,
    ComplaintUpdateSerializer, NotificationSerializer, ChatMessageSerializer,
    RegisterRequestSerializer, LoginRequestSerializer, AdminLoginRequestSerializer,
    StatusUpdateRequestSerializer, AdminResponseRequestSerializer,
    SendMessageRequestSerializer, AIChatRequestSerializer,
)

logger = logging.getLogger(__name__)


def _optimized_complaints_queryset():
    return (
        Complaint.objects
        .select_related('admin_response')
        .prefetch_related('evidence', 'chat_messages', 'notifications')
    )


class HealthView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        return Response({
            'status': 'UP',
            'timestamp': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'service': 'Complaint System Backend',
            'version': '1.0.0',
        })


class AuthView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request, action):
        if action == 'register':
            return self.register(request)
        if action == 'login':
            return self.login(request)
        if action == 'admin-login':
            return self.admin_login(request)
        return Response({'error': 'Invalid action'}, status=status.HTTP_400_BAD_REQUEST)

    def register(self, request):
        serializer = RegisterRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({
                'success': False,
                'message': ', '.join(f'{k}: {v[0]}' for k, v in serializer.errors.items()),
            }, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        email = data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            return Response({
                'success': False,
                'message': 'Email already registered',
            }, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.create_user(
            username=email,
            email=email,
            password=data['password'],
            name=data['name'].strip(),
            mobile=data['mobile'].strip(),
            is_admin=False,
        )

        refresh = RefreshToken.for_user(user)
        return Response({
            'success': True,
            'message': 'Registration successful',
            'userId': user.id,
            'name': user.name,
            'email': user.email,
            'mobile': user.mobile,
            'isAdmin': user.is_admin,
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        }, status=status.HTTP_201_CREATED)

    def login(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({
                'success': False,
                'message': 'Invalid credentials',
            }, status=status.HTTP_401_UNAUTHORIZED)

        data = serializer.validated_data
        email = data['email'].strip()
        existing = User.objects.filter(email__iexact=email).first()
        user = authenticate(username=existing.email if existing else email, password=data['password'])
        if not user:
            return Response({
                'success': False,
                'message': 'Invalid email or password',
            }, status=status.HTTP_401_UNAUTHORIZED)

        refresh = RefreshToken.for_user(user)
        return Response({
            'success': True,
            'message': 'Login successful',
            'userId': user.id,
            'name': user.name,
            'email': user.email,
            'mobile': user.mobile,
            'isAdmin': user.is_admin,
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        })

    def admin_login(self, request):
        serializer = AdminLoginRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({
                'success': False,
                'message': 'Invalid admin credentials',
            }, status=status.HTTP_401_UNAUTHORIZED)

        data = serializer.validated_data
        admin_username = getattr(settings, 'ADMIN_USERNAME', 'admin')
        admin_password_hash = getattr(settings, 'ADMIN_PASSWORD_HASH', '')

        if not admin_password_hash:
            logger.warning('ADMIN_PASSWORD_HASH is not configured in environment variables.')
            return Response({
                'success': False,
                'message': 'Admin login is not configured on the server',
            }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        if data['username'] != admin_username or not check_password(data['password'], admin_password_hash):
            return Response({
                'success': False,
                'message': 'Invalid admin credentials',
            }, status=status.HTTP_401_UNAUTHORIZED)

        return Response({
            'success': True,
            'message': 'Admin login successful',
            'userId': None,
            'name': admin_username,
            'email': None,
            'mobile': None,
            'isAdmin': True,
            'access': 'admin-token',
            'refresh': 'admin-refresh',
        })


class ComplaintViewSet(viewsets.ModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = Complaint.objects.all()
    serializer_class = ComplaintSerializer

    def create(self, request):
        serializer = ComplaintCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'error': ', '.join(f'{k}: {v[0]}' for k, v in serializer.errors.items()), 'details': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        evidence_files = request.FILES.getlist('evidenceFiles')

        complaint_id = self._generate_complaint_id()
        complaint = Complaint.objects.create(
            complaint_id=complaint_id,
            status='SENT',
            **data,
        )

        if evidence_files:
            self._save_evidence_files(request, complaint, complaint_id, evidence_files, data)

        self._create_notification(complaint, 'SUBMITTED', 'Complaint submitted successfully')

        complaint = _optimized_complaints_queryset().get(id=complaint.id)
        return Response(ComplaintSerializer(complaint).data, status=status.HTTP_201_CREATED)

    def _save_evidence_files(self, request, complaint, complaint_id, evidence_files, data):
        cloud_name = getattr(settings, 'CLOUDINARY_CLOUD_NAME', '')
        api_key = getattr(settings, 'CLOUDINARY_API_KEY', '')
        api_secret = getattr(settings, 'CLOUDINARY_API_SECRET', '')
        use_cloudinary = bool(cloud_name and api_key and api_secret)

        if use_cloudinary:
            cloudinary.config(cloud_name=cloud_name, api_key=api_key, api_secret=api_secret)

        folder_path = f"complaints/{complaint_id}/"
        local_dir = os.path.join(settings.MEDIA_ROOT, 'complaints', complaint_id)

        for file in evidence_files:
            try:
                if use_cloudinary:
                    result = cloudinary.uploader.upload(
                        file,
                        folder=folder_path,
                        resource_type='auto',
                    )
                    file_url = result.get('secure_url', '')
                else:
                    os.makedirs(local_dir, exist_ok=True)
                    fs = FileSystemStorage(location=local_dir, base_url=f"{settings.MEDIA_URL}complaints/{complaint_id}/")
                    saved_name = fs.save(file.name, file)
                    file_url = request.build_absolute_uri(fs.url(saved_name))

                content_type = getattr(file, 'content_type', '') or 'image/jpeg'
                evidence_type = 'VIDEO' if content_type.startswith('video/') else 'IMAGE'
                location_type = 'EMBEDDED' if data.get('location_lat') is not None and data.get('location_lng') is not None else 'NONE'

                ComplaintEvidence.objects.create(
                    complaint=complaint,
                    file_name=file.name,
                    file_path=file_url,
                    type=evidence_type,
                    location_type=location_type,
                    location_address=data.get('location_address'),
                    location_lat=data.get('location_lat'),
                    location_lng=data.get('location_lng'),
                )
            except Exception:
                logger.exception('Failed to save evidence file %s for complaint %s', getattr(file, 'name', 'unknown'), complaint_id)

    def list(self, request):
        queryset = _optimized_complaints_queryset()
        status_filter = request.query_params.get('status')
        priority_filter = request.query_params.get('priority')
        sort_by = request.query_params.get('sortBy')

        if status_filter:
            queryset = queryset.filter(status=status_filter.strip().upper())
        if priority_filter:
            queryset = queryset.filter(priority=priority_filter.strip().upper())

        if sort_by == 'priority':
            priority_order = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
            queryset = sorted(queryset, key=lambda c: priority_order.get(c.priority, 99))
        else:
            queryset = queryset.order_by('-created_at')

        return Response(self.serializer_class(queryset, many=True).data)

    def retrieve(self, request, pk=None):
        try:
            complaint = _optimized_complaints_queryset().get(id=pk)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        return Response(self.serializer_class(complaint).data)

    def update(self, request, pk=None):
        try:
            complaint = Complaint.objects.get(id=pk)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        if complaint.status != 'SENT':
            return Response(
                {'error': 'Complaint can only be edited when status is SENT'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = ComplaintUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        complaint.description = serializer.validated_data['description']
        complaint.priority = serializer.validated_data['priority']
        complaint.save()

        complaint = _optimized_complaints_queryset().get(id=complaint.id)
        return Response(ComplaintSerializer(complaint).data)

    def by_user(self, request, user_id=None):
        complaints = _optimized_complaints_queryset().filter(user_id=str(user_id)).order_by('-created_at')
        return Response(self.serializer_class(complaints, many=True).data)

    def by_complaint_id(self, request, complaint_id=None):
        try:
            complaint = _optimized_complaints_queryset().get(complaint_id=complaint_id)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        return Response(self.serializer_class(complaint).data)

    def cancel(self, request, pk=None):
        try:
            complaint = Complaint.objects.get(id=pk)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        if complaint.status != 'SENT':
            return Response(
                {'error': 'Complaint can only be cancelled when status is SENT'},
                status=status.HTTP_403_FORBIDDEN,
            )

        complaint.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _generate_complaint_id(self):
        year = str(datetime.now(timezone.utc).year)
        prefix = f"CMP-{year}-"
        existing = Complaint.objects.filter(complaint_id__startswith=prefix).values_list('complaint_id', flat=True)
        max_seq = 0
        for cid in existing:
            try:
                seq = int(cid[len(prefix):])
                if seq > max_seq:
                    max_seq = seq
            except ValueError:
                pass
        return f"{prefix}{max_seq + 1:05d}"

    def _create_notification(self, complaint, notification_type, message):
        Notification.objects.create(
            complaint=complaint,
            complaint_id_str=complaint.complaint_id,
            message=message,
            type=notification_type,
            is_read=False,
        )


class AdminViewSet(viewsets.ViewSet):
    authentication_classes = []
    permission_classes = []

    def update_status(self, request, pk=None):
        serializer = StatusUpdateRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': 'Invalid status'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            complaint = Complaint.objects.get(id=pk)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        old_status = complaint.status
        complaint.status = serializer.validated_data['status']
        complaint.save()

        notification_type = self._map_status_to_notification_type(complaint.status)
        Notification.objects.create(
            complaint=complaint,
            complaint_id_str=complaint.complaint_id,
            message=f"Complaint status updated from {old_status} to {complaint.status}",
            type=notification_type,
            is_read=False,
        )

        complaint = _optimized_complaints_queryset().get(id=complaint.id)
        return Response(ComplaintSerializer(complaint).data)

    def add_response(self, request, pk=None):
        serializer = AdminResponseRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            complaint = Complaint.objects.get(id=pk)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        admin_response, created = AdminResponse.objects.get_or_create(
            complaint=complaint,
            defaults={'response_text': serializer.validated_data['responseText']},
        )
        if not created:
            admin_response.response_text = serializer.validated_data['responseText']
            admin_response.save()

        Notification.objects.create(
            complaint=complaint,
            complaint_id_str=complaint.complaint_id,
            message='Admin has responded to your complaint',
            type='ADMIN_RESPONSE',
            is_read=False,
        )

        complaint = _optimized_complaints_queryset().get(id=complaint.id)
        return Response(ComplaintSerializer(complaint).data)

    def dashboard_stats(self, request):
        total = Complaint.objects.count()

        status_counts = {s: 0 for s in ['SENT', 'IN_PROGRESS', 'RESOLVED', 'REJECTED', 'CANCELLED']}
        for row in Complaint.objects.values('status').annotate(count=Count('id')):
            status_counts[row['status']] = row['count']

        priority_counts = {p: 0 for p in ['LOW', 'MEDIUM', 'HIGH']}
        for row in Complaint.objects.values('priority').annotate(count=Count('id')):
            priority_counts[row['priority']] = row['count']

        return Response({
            'totalComplaints': total,
            'statusCounts': status_counts,
            'priorityCounts': priority_counts,
        })

    def _map_status_to_notification_type(self, status_val):
        mapping = {
            'IN_PROGRESS': 'IN_PROGRESS',
            'RESOLVED': 'RESOLVED',
            'REJECTED': 'REJECTED',
            'CANCELLED': 'REJECTED',
        }
        return mapping.get(status_val, 'SUBMITTED')


class ChatViewSet(viewsets.ViewSet):
    authentication_classes = []
    permission_classes = []

    def send_message(self, request, pk=None):
        serializer = SendMessageRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            complaint = Complaint.objects.get(id=pk)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        message = ChatMessage.objects.create(
            complaint=complaint,
            sender_type=serializer.validated_data['senderType'],
            message=serializer.validated_data['message'],
        )

        if message.sender_type == 'ADMIN':
            msg_preview = message.message[:50] + '...' if len(message.message) > 50 else message.message
            Notification.objects.create(
                complaint=complaint,
                complaint_id_str=complaint.complaint_id,
                message=f"Admin sent an update: {msg_preview}",
                type='ADMIN_RESPONSE',
                is_read=False,
            )

        return Response(ChatMessageSerializer(message).data)

    def get_messages(self, request, pk=None):
        try:
            complaint = Complaint.objects.get(id=pk)
        except Complaint.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        messages = ChatMessage.objects.filter(complaint=complaint).order_by('created_at')
        return Response(ChatMessageSerializer(messages, many=True).data)


class NotificationViewSet(viewsets.ViewSet):
    authentication_classes = []
    permission_classes = []

    def by_user(self, request, user_id=None):
        notifications = Notification.objects.filter(
            complaint__user_id=str(user_id)
        ).order_by('-created_at')
        return Response(NotificationSerializer(notifications, many=True).data)

    def mark_read(self, request, pk=None):
        try:
            notification = Notification.objects.get(id=pk)
        except Notification.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        notification.is_read = True
        notification.save()
        return Response(NotificationSerializer(notification).data)

    def mark_all_read(self, request, user_id=None):
        Notification.objects.filter(
            complaint__user_id=str(user_id),
            is_read=False,
        ).update(is_read=True)
        return Response(status=status.HTTP_200_OK)

    def unread_count(self, request, user_id=None):
        count = Notification.objects.filter(
            complaint__user_id=str(user_id),
            is_read=False,
        ).count()
        return Response(count)


class UserViewSet(viewsets.ViewSet):
    authentication_classes = []
    permission_classes = []

    def retrieve(self, request, pk=None):
        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        return Response(UserSerializer(user).data)

    def update(self, request, pk=None):
        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        new_email = request.data.get('email', user.email)
        if new_email is not None:
            new_email = new_email.strip().lower()
            if new_email != user.email.lower() and User.objects.filter(email__iexact=new_email).exclude(id=user.id).exists():
                return Response({'error': 'Email is already in use by another account'}, status=status.HTTP_400_BAD_REQUEST)
            user.email = new_email
            user.username = new_email

        if 'name' in request.data and request.data['name'] is not None:
            user.name = request.data['name'].strip()
        if 'mobile' in request.data and request.data['mobile'] is not None:
            user.mobile = request.data['mobile'].strip()

        user.save()
        return Response(UserSerializer(user).data)


class AIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = AIChatRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': 'Invalid request'}, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        gemini_api_key = getattr(settings, 'GEMINI_API_KEY', '')

        if not gemini_api_key or gemini_api_key == '${GEMINI_API_KEY}':
            return Response({'reply': 'Sorry, AI service is not configured. Please contact support.'})

        complaints = Complaint.objects.filter(user_id=str(data['userId'])).select_related('admin_response')
        context = self._build_context(complaints)

        prompt = (
            "You are a helpful assistant for a citizen complaint tracking system. "
            "Answer the user's question using ONLY the following complaint data. "
            "Be concise and friendly. If the answer isn't in the data, say so.\n\n"
            f"Complaint Data:\n{context}\n\n"
            f"User Question: {data['message']}"
        )

        try:
            api_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={gemini_api_key}"
            payload = {
                'contents': [{
                    'parts': [{'text': prompt}],
                }]
            }
            response = requests.post(api_url, json=payload, timeout=30)
            response.raise_for_status()

            result = response.json()
            candidates = result.get('candidates') or []
            if candidates:
                parts = candidates[0].get('content', {}).get('parts', [])
                if parts:
                    return Response({'reply': parts[0].get('text', "Sorry, I couldn't process your request.")})

            return Response({'reply': "Sorry, I couldn't process your request. Please try again."})
        except Exception:
            logger.exception('Gemini API call failed')
            return Response({'reply': "Sorry, I'm having trouble right now. Please try again."})

    def _build_context(self, complaints):
        if not complaints:
            return 'No complaints found for this user.'
        lines = []
        for c in complaints:
            lines.append(
                f"Complaint ID: {c.complaint_id}\n"
                f"Status: {c.status}\n"
                f"Priority: {c.priority}\n"
                f"Description: {c.description}\n"
                f"Created: {c.created_at}"
            )
            if hasattr(c, 'admin_response') and c.admin_response:
                lines.append(f"Admin Response: {c.admin_response.response_text}")
            lines.append('')
        return '\n'.join(lines)
