from django.urls import path

from . import views

urlpatterns = [
    path('', views.project_list, name='project_list'),
    path('new/', views.project_create, name='project_create'),
    path('share/', views.share_paper, name='share_paper'),
    path('notifications/', views.notification_list, name='notification_list'),
    path('notifications/read-all/', views.notifications_mark_read, name='notifications_mark_read'),
    path('notifications/<int:pk>/', views.notification_open, name='notification_open'),
    path('<int:project_id>/', views.project_detail, name='project_detail'),
    path('<int:project_id>/edit/', views.project_edit, name='project_edit'),
    path('<int:project_id>/delete/', views.project_delete, name='project_delete'),
    path('<int:project_id>/leave/', views.project_leave, name='project_leave'),
    path('<int:project_id>/export/', views.project_export, name='project_export'),
    path('<int:project_id>/activity/', views.project_activity, name='project_activity'),
    path('<int:project_id>/invite/', views.invite_member, name='invite_member'),
    path('<int:project_id>/members/<int:member_id>/role/', views.member_role, name='member_role'),
    path('<int:project_id>/members/<int:member_id>/remove/', views.member_remove, name='member_remove'),
    path('<int:project_id>/papers/add/', views.project_add_paper, name='project_add_paper'),
    path('<int:project_id>/papers/<int:paper_id>/', views.project_paper, name='project_paper'),
    path('<int:project_id>/papers/<int:paper_id>/remove/', views.project_remove_paper, name='project_remove_paper'),
    path('<int:project_id>/comments/<int:comment_id>/delete/', views.comment_delete, name='comment_delete'),
    path('<int:project_id>/tasks/', views.task_board, name='task_board'),
    path('<int:project_id>/tasks/<int:task_id>/edit/', views.task_edit, name='task_edit'),
    path('<int:project_id>/tasks/<int:task_id>/move/', views.task_move, name='task_move'),
    path('<int:project_id>/tasks/<int:task_id>/delete/', views.task_delete, name='task_delete'),
]
