from django.urls import path
from . import views

app_name = 'evaluation'

urlpatterns = [
    path('rooms/available/', views.get_available_rooms, name='available_rooms'),
    path('reservation/create/', views.create_reservation, name='create_reservation'),
    path('reservation/<int:reservation_id>/submit/', views.submit_reservation, name='submit_reservation'),
    path('reservation/my/', views.get_my_reservations, name='my_reservations'),
    path('checkin/qr/', views.checkin_by_qr, name='checkin_by_qr'),
    path('checkin/manual/<int:reservation_id>/', views.manual_checkin, name='manual_checkin'),
    path('checkout/<int:reservation_id>/', views.checkout, name='checkout'),
    path('room/<int:room_id>/usage/', views.get_room_current_usage, name='room_usage'),
    path('reservation/<int:reservation_id>/checkin-history/', views.get_checkin_history, name='checkin_history'),
    path('reservation/<int:reservation_id>/qr/', views.get_reservation_qr, name='reservation_qr'),
]
