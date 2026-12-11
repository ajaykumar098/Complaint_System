from django.urls import re_path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    HealthView, AuthView, ComplaintViewSet, AdminViewSet,
    ChatViewSet, NotificationViewSet, UserViewSet, AIView
)

complaint_list = ComplaintViewSet.as_view({'get': 'list', 'post': 'create'})
complaint_detail = ComplaintViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'})
complaint_by_user = ComplaintViewSet.as_view({'get': 'by_user'})
complaint_by_complaint_id = ComplaintViewSet.as_view({'get': 'by_complaint_id'})
complaint_cancel = ComplaintViewSet.as_view({'delete': 'cancel'})

admin_update_status = AdminViewSet.as_view({'put': 'update_status'})
admin_add_response = AdminViewSet.as_view({'post': 'add_response'})
admin_dashboard_stats = AdminViewSet.as_view({'get': 'dashboard_stats'})

chat_messages = ChatViewSet.as_view({'get': 'get_messages', 'post': 'send_message'})

notification_by_user = NotificationViewSet.as_view({'get': 'by_user'})
notification_mark_read = NotificationViewSet.as_view({'put': 'mark_read'})
notification_mark_all_read = NotificationViewSet.as_view({'put': 'mark_all_read'})
notification_unread_count = NotificationViewSet.as_view({'get': 'unread_count'})

user_detail = UserViewSet.as_view({'get': 'retrieve', 'put': 'update'})

urlpatterns = [
    re_path(r'^health/?$', HealthView.as_view(), name='health'),
    re_path(r'^auth/token/refresh/?$', TokenRefreshView.as_view(), name='token-refresh'),
    re_path(r'^auth/(?P<action>register|login|admin-login)/?$', AuthView.as_view(), name='auth'),
    re_path(r'^ai/chat/?$', AIView.as_view(), name='ai-chat'),

    # Complaints
    re_path(r'^complaints/?$', complaint_list, name='complaint-list'),
    re_path(r'^complaints/(?P<pk>\d+)/?$', complaint_detail, name='complaint-detail'),
    re_path(r'^complaints/(?P<pk>\d+)/cancel/?$', complaint_cancel, name='complaint-cancel'),
    re_path(r'^complaints/user/(?P<user_id>[^/]+)/?$', complaint_by_user, name='complaint-by-user'),
    re_path(r'^complaints/by-complaint-id/(?P<complaint_id>[^/]+)/?$', complaint_by_complaint_id, name='complaint-by-complaint-id'),

    # Admin
    re_path(r'^admin/complaints/(?P<pk>\d+)/status/?$', admin_update_status, name='admin-update-status'),
    re_path(r'^admin/complaints/(?P<pk>\d+)/response/?$', admin_add_response, name='admin-add-response'),
    re_path(r'^admin/dashboard/stats/?$', admin_dashboard_stats, name='admin-dashboard-stats'),

    # Chat
    re_path(r'^chat/complaints/(?P<pk>\d+)/messages/?$', chat_messages, name='chat-messages'),

    # Notifications
    re_path(r'^notifications/user/(?P<user_id>[^/]+)/?$', notification_by_user, name='notification-by-user'),
    re_path(r'^notifications/(?P<pk>\d+)/read/?$', notification_mark_read, name='notification-mark-read'),
    re_path(r'^notifications/user/(?P<user_id>[^/]+)/read-all/?$', notification_mark_all_read, name='notification-mark-all-read'),
    re_path(r'^notifications/user/(?P<user_id>[^/]+)/unread-count/?$', notification_unread_count, name='notification-unread-count'),

    # Users
    re_path(r'^users/(?P<pk>\d+)/?$', user_detail, name='user-detail'),
]
