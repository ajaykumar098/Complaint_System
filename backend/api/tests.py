import shutil
import tempfile

from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Complaint, Notification, User


@override_settings(
    CLOUDINARY_CLOUD_NAME='',
    CLOUDINARY_API_KEY='',
    CLOUDINARY_API_SECRET='',
    GEMINI_API_KEY='',
)
class ComplaintSystemAPITests(APITestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media)
        self.media_override.enable()

    def tearDown(self):
        self.media_override.disable()
        shutil.rmtree(self.temp_media, ignore_errors=True)

    def _register_user(self, email='citizen@example.com', mobile='9876543210'):
        return self.client.post(
            '/api/auth/register',
            {
                'name': 'Jane Citizen',
                'email': email,
                'mobile': mobile,
                'password': 'password123',
            },
            format='json',
        )

    def test_health_with_and_without_slash(self):
        for path in ('/api/health', '/api/health/'):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data['status'], 'UP')

    def test_auth_register_login_and_admin_login(self):
        reg = self._register_user()
        self.assertEqual(reg.status_code, 201)
        self.assertTrue(reg.data['success'])
        self.assertIsNotNone(reg.data['userId'])
        self.assertTrue(reg.data['access'])
        self.assertTrue(reg.data['refresh'])

        dup = self._register_user()
        self.assertEqual(dup.status_code, 400)

        login = self.client.post(
            '/api/auth/login',
            {'email': 'citizen@example.com', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.data['userId'], reg.data['userId'])

        with override_settings(
            ADMIN_USERNAME='admin',
            ADMIN_PASSWORD_HASH=make_password('admin-secret-123'),
        ):
            admin_res = self.client.post(
                '/api/auth/admin-login',
                {'username': 'admin', 'password': 'admin-secret-123'},
                format='json',
            )
            self.assertEqual(admin_res.status_code, 200)
            self.assertTrue(admin_res.data['isAdmin'])

            bad_admin = self.client.post(
                '/api/auth/admin-login',
                {'username': 'admin', 'password': 'wrong'},
                format='json',
            )
            self.assertEqual(bad_admin.status_code, 401)

    def test_user_profile_update(self):
        reg = self._register_user()
        user_id = reg.data['userId']

        res = self.client.put(
            f'/api/users/{user_id}',
            {'name': 'Jane Updated', 'email': 'jane.new@example.com', 'mobile': '9123456789'},
            format='json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['name'], 'Jane Updated')
        self.assertEqual(res.data['email'], 'jane.new@example.com')

        # Verify login works with updated email
        login = self.client.post(
            '/api/auth/login',
            {'email': 'jane.new@example.com', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(login.status_code, 200)

    def test_full_complaint_admin_chat_notification_lifecycle(self):
        reg = self._register_user()
        user_id = str(reg.data['userId'])

        photo = SimpleUploadedFile('pothole.jpg', b'\xff\xd8\xff\xe0testimage', content_type='image/jpeg')

        # Frontend ReportComplaint.jsx multipart FormData payload (camelCase, no trailing slash)
        create_res = self.client.post(
            '/api/complaints',
            {
                'description': 'Large pothole causing accidents near main intersection',
                'priority': 'HIGH',
                'userId': user_id,
                'userName': 'Jane Citizen',
                'userMobile': '9876543210',
                'userEmail': 'citizen@example.com',
                'locationAddress': '123 Main St',
                'locationLat': '12.9716',
                'locationLng': '77.5946',
                'evidenceFiles': [photo],
            },
            format='multipart',
        )
        self.assertEqual(create_res.status_code, 201, create_res.data)
        complaint = create_res.data
        self.assertTrue(complaint['complaintId'].startswith('CMP-'))
        self.assertEqual(complaint['userName'], 'Jane Citizen')
        self.assertEqual(complaint['locationAddress'], '123 Main St')
        self.assertIn('createdAt', complaint)
        self.assertEqual(len(complaint['evidence']), 1)
        self.assertEqual(complaint['evidence'][0]['type'], 'IMAGE')
        self.assertTrue(complaint['evidence'][0]['filePath'].startswith('http'))

        complaint_db_id = complaint['id']
        complaint_str_id = complaint['complaintId']

        # Fetch by user and by complaintId
        by_user = self.client.get(f'/api/complaints/user/{user_id}')
        self.assertEqual(by_user.status_code, 200)
        self.assertEqual(len(by_user.data), 1)
        self.assertEqual(by_user.data[0]['complaintId'], complaint_str_id)

        by_cid = self.client.get(f'/api/complaints/by-complaint-id/{complaint_str_id}')
        self.assertEqual(by_cid.status_code, 200)
        self.assertEqual(by_cid.data['id'], complaint_db_id)

        # Citizen sends chat message using senderType='USER' (matching ComplaintDetails.jsx)
        user_msg = self.client.post(
            f'/api/chat/complaints/{complaint_db_id}/messages',
            {'senderId': user_id, 'senderType': 'USER', 'message': 'Please fix soon'},
            format='json',
        )
        self.assertEqual(user_msg.status_code, 200, user_msg.data)
        self.assertEqual(user_msg.data['senderType'], 'CITIZEN')
        self.assertIn('createdAt', user_msg.data)

        # Admin sends chat message
        admin_msg = self.client.post(
            f'/api/chat/complaints/{complaint_db_id}/messages',
            {'senderId': 'admin', 'senderType': 'ADMIN', 'message': 'Team dispatched'},
            format='json',
        )
        self.assertEqual(admin_msg.status_code, 200)
        self.assertEqual(admin_msg.data['senderType'], 'ADMIN')

        # Admin updates status and adds response
        status_res = self.client.put(
            f'/api/admin/complaints/{complaint_db_id}/status',
            {'status': 'IN_PROGRESS'},
            format='json',
        )
        self.assertEqual(status_res.status_code, 200)
        self.assertEqual(status_res.data['status'], 'IN_PROGRESS')

        resp_res = self.client.post(
            f'/api/admin/complaints/{complaint_db_id}/response',
            {'responseText': 'Crew scheduled for tomorrow morning'},
            format='json',
        )
        self.assertEqual(resp_res.status_code, 200)
        self.assertEqual(resp_res.data['adminResponse']['responseText'], 'Crew scheduled for tomorrow morning')
        self.assertEqual(len(resp_res.data['chatMessages']), 2)

        # Cancelling IN_PROGRESS complaint must be forbidden (403)
        cancel_forbidden = self.client.delete(f'/api/complaints/{complaint_db_id}/cancel')
        self.assertEqual(cancel_forbidden.status_code, 403)

        # Dashboard stats
        stats = self.client.get('/api/admin/dashboard/stats')
        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.data['totalComplaints'], 1)
        self.assertEqual(stats.data['statusCounts']['IN_PROGRESS'], 1)
        self.assertEqual(stats.data['priorityCounts']['HIGH'], 1)

        # Notifications
        notifs = self.client.get(f'/api/notifications/user/{user_id}')
        self.assertEqual(notifs.status_code, 200)
        self.assertGreaterEqual(len(notifs.data), 4)
        self.assertEqual(notifs.data[0]['complaintIdStr'], complaint_str_id)
        self.assertIn('createdAt', notifs.data[0])
        self.assertFalse(notifs.data[0]['read'])

        unread = self.client.get(f'/api/notifications/user/{user_id}/unread-count')
        self.assertEqual(unread.status_code, 200)
        self.assertEqual(unread.data, len(notifs.data))

        mark_one = self.client.put(f"/api/notifications/{notifs.data[0]['id']}/read")
        self.assertEqual(mark_one.status_code, 200)
        self.assertTrue(mark_one.data['read'])

        mark_all = self.client.put(f'/api/notifications/user/{user_id}/read-all')
        self.assertEqual(mark_all.status_code, 200)

        unread_after = self.client.get(f'/api/notifications/user/{user_id}/unread-count')
        self.assertEqual(unread_after.data, 0)

        # AI chat unconfigured graceful response
        ai_res = self.client.post(
            '/api/ai/chat',
            {'userId': user_id, 'message': 'What is my complaint status?'},
            format='json',
        )
        self.assertEqual(ai_res.status_code, 200)
        self.assertIn('reply', ai_res.data)

    def test_cancel_sent_complaint(self):
        reg = self._register_user()
        user_id = str(reg.data['userId'])
        create_res = self.client.post(
            '/api/complaints',
            {
                'description': 'Street light not working for three nights in a row',
                'priority': 'LOW',
                'userId': user_id,
                'userName': 'Jane Citizen',
            },
            format='multipart',
        )
        self.assertEqual(create_res.status_code, 201)
        cid = create_res.data['id']

        del_res = self.client.delete(f'/api/complaints/{cid}/cancel')
        self.assertEqual(del_res.status_code, 204)
        self.assertFalse(Complaint.objects.filter(id=cid).exists())
