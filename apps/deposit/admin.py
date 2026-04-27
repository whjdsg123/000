from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from datetime import datetime
from .models import (
    BidderAccount, DepositTransaction, DepositFreeze, DepositRefund,
    BudgetControl, BudgetUsageRecord
)


class DepositTransactionInline(admin.TabularInline):
    model = DepositTransaction
    extra = 0
    fields = ['transaction_no', 'transaction_type', 'amount', 'status', 'created_at']
    readonly_fields = ['transaction_no', 'created_at']


class DepositFreezeInline(admin.TabularInline):
    model = DepositFreeze
    extra = 0
    fields = ['section', 'freeze_amount', 'unfrozen_amount', 'remaining_frozen', 'status', 'frozen_at']
    readonly_fields = ['frozen_at']


class BudgetUsageRecordInline(admin.TabularInline):
    model = BudgetUsageRecord
    extra = 0
    fields = ['usage_no', 'usage_type', 'amount', 'created_at']
    readonly_fields = ['usage_no', 'created_at']


@admin.register(BidderAccount)
class BidderAccountAdmin(admin.ModelAdmin):
    list_display = ['bidder', 'company_name', 'total_balance', 'frozen_balance',
                    'available_balance', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['company_name', 'bidder__username', 'bidder__company_name']
    inlines = [DepositTransactionInline, DepositFreezeInline]
    readonly_fields = ['created_at', 'updated_at']


@admin.register(DepositTransaction)
class DepositTransactionAdmin(admin.ModelAdmin):
    list_display = ['transaction_no', 'bidder_account', 'transaction_type', 'amount',
                    'status', 'related_section', 'processed_at', 'created_at']
    list_filter = ['transaction_type', 'status', 'created_at', 'processed_at']
    search_fields = ['transaction_no', 'bidder_account__company_name',
                     'related_section__section_name']
    readonly_fields = ['transaction_no', 'created_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('transaction_no', 'bidder_account', 'transaction_type', 'amount')
        }),
        (_('余额变化'), {
            'fields': ('before_balance', 'after_balance', 'before_frozen', 'after_frozen')
        }),
        (_('关联信息'), {
            'fields': ('related_section', 'related_bid', 'remark')
        }),
        (_('状态信息'), {
            'fields': ('status', 'operated_by', 'processed_at', 'created_at')
        }),
    ]


@admin.register(DepositFreeze)
class DepositFreezeAdmin(admin.ModelAdmin):
    list_display = ['bidder_account', 'section', 'freeze_amount', 'unfrozen_amount',
                    'remaining_frozen', 'status', 'frozen_at', 'unfrozen_at']
    list_filter = ['status', 'frozen_at', 'unfrozen_at']
    search_fields = ['bidder_account__company_name', 'section__section_name',
                     'section__section_code']
    readonly_fields = ['frozen_at']


@admin.register(DepositRefund)
class DepositRefundAdmin(admin.ModelAdmin):
    list_display = ['refund_no', 'bidder_account', 'section', 'request_amount',
                    'actual_amount', 'status', 'applicant', 'created_at']
    list_filter = ['status', 'created_at', 'approved_at', 'completed_at']
    search_fields = ['refund_no', 'bidder_account__company_name',
                     'section__section_name', 'section__section_code']
    readonly_fields = ['refund_no', 'created_at', 'updated_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('refund_no', 'bidder_account', 'section', 'deposit_freeze')
        }),
        (_('退款信息'), {
            'fields': ('request_amount', 'actual_amount', 'refund_bank',
                      'refund_account', 'refund_account_name')
        }),
        (_('审批信息'), {
            'fields': ('applicant', 'approval_remark', 'approved_by', 'approved_at')
        }),
        (_('状态信息'), {
            'fields': ('status', 'transaction', 'completed_at', 'remark',
                      'created_at', 'updated_at')
        }),
    ]


@admin.register(BudgetControl)
class BudgetControlAdmin(admin.ModelAdmin):
    list_display = ['budget_code', 'budget_name', 'budget_type', 'total_budget',
                    'used_budget', 'available_budget', 'is_active', 'created_at']
    list_filter = ['budget_type', 'is_active', 'created_at', 'year']
    search_fields = ['budget_code', 'budget_name', 'project__project_name',
                     'section__section_name', 'department__name']
    inlines = [BudgetUsageRecordInline]
    readonly_fields = ['budget_code', 'available_budget', 'created_at', 'updated_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('budget_code', 'budget_name', 'budget_type', 'year')
        }),
        (_('关联信息'), {
            'fields': ('project', 'section', 'department')
        }),
        (_('预算金额'), {
            'fields': ('total_budget', 'used_budget', 'available_budget')
        }),
        (_('状态信息'), {
            'fields': ('is_active', 'created_by', 'created_at', 'updated_at')
        }),
    ]


@admin.register(BudgetUsageRecord)
class BudgetUsageRecordAdmin(admin.ModelAdmin):
    list_display = ['usage_no', 'budget_control', 'usage_type', 'amount',
                    'before_budget', 'after_budget', 'operated_by', 'created_at']
    list_filter = ['usage_type', 'created_at']
    search_fields = ['usage_no', 'budget_control__budget_name',
                     'related_section__section_name']
    readonly_fields = ['usage_no', 'created_at']
