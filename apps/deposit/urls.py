from django.urls import path
from . import views

app_name = 'deposit'

urlpatterns = [
    path('account/balance/', views.get_account_balance, name='account_balance'),
    path('account/frozen-records/', views.get_frozen_records, name='frozen_records'),
    path('refund/create/', views.create_refund_request, name='create_refund'),
    path('refund/history/', views.get_refund_history, name='refund_history'),
    path('bid/eligibility/<int:section_id>/', views.check_bid_eligibility, name='bid_eligibility'),
    path('project/budget/<int:project_id>/', views.get_project_budget_status, name='project_budget'),
]
