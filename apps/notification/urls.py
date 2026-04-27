from django.urls import path
from . import views

app_name = 'notification'

urlpatterns = [
    path('unread-count/', views.get_unread_count, name='unread_count'),
    path('messages/', views.get_messages, name='messages'),
    path('messages/<int:message_id>/read/', views.mark_message_read, name='mark_message_read'),
    path('messages/read-all/', views.mark_all_messages_read, name='mark_all_read'),
    path('todos/', views.get_todos, name='todos'),
    path('todos/create/', views.create_todo, name='create_todo'),
    path('todos/<int:todo_id>/start/', views.start_todo, name='start_todo'),
    path('todos/<int:todo_id>/complete/', views.complete_todo, name='complete_todo'),
    path('todos/<int:todo_id>/cancel/', views.cancel_todo, name='cancel_todo'),
    path('settings/', views.get_notification_settings, name='notification_settings'),
    path('settings/update/', views.update_notification_settings, name='update_settings'),
    path('trigger-reminders/', views.trigger_reminders, name='trigger_reminders'),
]
