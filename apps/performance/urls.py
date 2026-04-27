from django.urls import path
from . import views

app_name = 'performance'

urlpatterns = [
    path('claim/<int:claim_id>/status/', views.get_claim_status, name='claim_status'),
    path('claim/create/', views.create_claim, name='create_claim'),
    path('claim/<int:claim_id>/submit/', views.submit_claim, name='submit_claim'),
    path('claim/<int:claim_id>/confirm-duplicate/', views.confirm_duplicate_check, name='confirm_duplicate'),
    path('claim/my/', views.get_my_claims, name='my_claims'),
    path('library/search/', views.search_performances, name='search_performances'),
    path('library/<int:performance_id>/detail/', views.get_performance_detail, name='performance_detail'),
    path('claim/<int:claim_id>/trigger-check/', views.trigger_duplicate_check, name='trigger_check'),
]
