from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from datetime import datetime
from .models import (
    PerformanceCategory, ApprovedPerformance, PerformanceClaim,
    PerformanceReview, PerformanceFile, PerformanceEvaluationLink
)


class PerformanceFileInline(admin.TabularInline):
    model = PerformanceFile
    extra = 0
    fields = ['file_name', 'file_type', 'uploaded_by', 'uploaded_at']
    readonly_fields = ['uploaded_at']


class PerformanceReviewInline(admin.TabularInline):
    model = PerformanceReview
    extra = 0
    fields = ['review_level', 'reviewer', 'status', 'comment', 'reviewed_at']
    readonly_fields = ['created_at']


@admin.register(PerformanceCategory)
class PerformanceCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'parent', 'sort_order', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'code']
    ordering = ['sort_order', 'code']


@admin.register(ApprovedPerformance)
class ApprovedPerformanceAdmin(admin.ModelAdmin):
    list_display = ['project_name', 'company_name', 'employer', 'contract_amount',
                    'category', 'is_similar', 'status', 'submitted_by', 'created_at']
    list_filter = ['status', 'category', 'is_similar', 'is_duplicate', 'created_at']
    search_fields = ['project_name', 'company_name', 'employer', 'project_code']
    readonly_fields = ['created_at', 'updated_at']
    inlines = [PerformanceFileInline]
    fieldsets = [
        (_('项目基本信息'), {
            'fields': ('project_name', 'project_code', 'category', 'company_name',
                      'employer', 'project_location')
        }),
        (_('项目详情'), {
            'fields': ('project_scale', 'contract_amount', 'contract_date',
                      'start_date', 'completion_date', 'project_duration',
                      'project_manager', 'project_description')
        }),
        (_('相似度信息'), {
            'fields': ('is_similar', 'similarity_score')
        }),
        (_('查重信息'), {
            'fields': ('is_duplicate', 'duplicate_with', 'duplicate_check_result')
        }),
        (_('审核信息'), {
            'fields': ('status', 'submitted_by', 'submitted_at',
                      'reviewed_by', 'reviewed_at', 'review_comment')
        }),
        (_('时间戳'), {
            'fields': ('created_at', 'updated_at')
        }),
    ]


@admin.register(PerformanceClaim)
class PerformanceClaimAdmin(admin.ModelAdmin):
    list_display = ['claim_no', 'project_name', 'company_name', 'employer',
                    'contract_amount', 'status', 'claimant', 'created_at']
    list_filter = ['status', 'category', 'is_duplicate', 'created_at', 'submitted_at']
    search_fields = ['claim_no', 'project_name', 'company_name', 'employer']
    readonly_fields = ['claim_no', 'created_at', 'updated_at']
    filter_horizontal = ['duplicate_performances']
    inlines = [PerformanceReviewInline, PerformanceFileInline]
    fieldsets = [
        (_('基本信息'), {
            'fields': ('claim_no', 'project_name', 'project_code', 'category',
                      'company_name', 'employer', 'project_location')
        }),
        (_('项目详情'), {
            'fields': ('project_scale', 'contract_amount', 'contract_date',
                      'start_date', 'completion_date', 'project_duration',
                      'project_manager', 'project_description')
        }),
        (_('证明材料'), {
            'fields': ('contract_file', 'acceptance_file', 'other_files')
        }),
        (_('查重信息'), {
            'fields': ('is_duplicate', 'duplicate_performances', 'duplicate_check_result')
        }),
        (_('审核信息'), {
            'fields': ('claimant', 'status', 'review_level', 'current_approver',
                      'submitted_at', 'approved_at', 'approved_performance')
        }),
        (_('时间戳'), {
            'fields': ('created_at', 'updated_at')
        }),
    ]
    actions = ['approve_claims', 'reject_claims']

    def approve_claims(self, request, queryset):
        for claim in queryset.filter(status=PerformanceClaim.STATUS_APPROVING):
            perf = ApprovedPerformance.objects.create(
                project_name=claim.project_name,
                project_code=claim.project_code,
                category=claim.category,
                company_name=claim.company_name,
                employer=claim.employer,
                project_location=claim.project_location,
                project_scale=claim.project_scale,
                contract_amount=claim.contract_amount,
                contract_date=claim.contract_date,
                start_date=claim.start_date,
                completion_date=claim.completion_date,
                project_duration=claim.project_duration,
                project_manager=claim.project_manager,
                project_description=claim.project_description,
                status=ApprovedPerformance.STATUS_APPROVED,
                submitted_by=claim.claimant,
                submitted_at=claim.submitted_at,
                reviewed_by=request.user,
                reviewed_at=datetime.now()
            )
            claim.status = PerformanceClaim.STATUS_APPROVED
            claim.approved_at = datetime.now()
            claim.approved_performance = perf
            claim.save()
        self.message_user(request, _('已批量审核通过选定的业绩认领'))
    approve_claims.short_description = _('批量审核通过')

    def reject_claims(self, request, queryset):
        queryset.filter(status=PerformanceClaim.STATUS_APPROVING).update(
            status=PerformanceClaim.STATUS_REJECTED
        )
        self.message_user(request, _('已批量驳回选定的业绩认领'))
    reject_claims.short_description = _('批量驳回')


@admin.register(PerformanceReview)
class PerformanceReviewAdmin(admin.ModelAdmin):
    list_display = ['performance_claim', 'review_level', 'reviewer',
                    'status', 'reviewed_at', 'created_at']
    list_filter = ['status', 'review_level', 'reviewed_at', 'created_at']
    search_fields = ['performance_claim__claim_no', 'performance_claim__project_name',
                     'reviewer__username']


@admin.register(PerformanceFile)
class PerformanceFileAdmin(admin.ModelAdmin):
    list_display = ['file_name', 'performance', 'claim', 'file_type',
                    'file_size', 'uploaded_by', 'uploaded_at']
    list_filter = ['file_type', 'uploaded_at']
    search_fields = ['file_name', 'performance__project_name',
                     'claim__project_name']


@admin.register(PerformanceEvaluationLink)
class PerformanceEvaluationLinkAdmin(admin.ModelAdmin):
    list_display = ['performance', 'section', 'bid_submission',
                    'is_used_in_bid', 'similarity_score', 'created_at']
    list_filter = ['is_used_in_bid', 'created_at']
    search_fields = ['performance__project_name', 'section__section_name',
                     'bid_submission__bid_code']
