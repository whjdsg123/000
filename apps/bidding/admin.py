from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from .models import (
    TenderDocument, ClarificationNotice, BidSubmission, BidDocument,
    BidOpening, BidOpeningRecord, BidEvaluation, EvaluatorAssignment,
    EvaluationScore, EvaluationReport, AwardNotice, Contract
)


class BidDocumentInline(admin.TabularInline):
    model = BidDocument
    extra = 0
    fields = ['document_name', 'document_type', 'file_size', 'is_sealed', 'uploaded_at']


class BidOpeningRecordInline(admin.TabularInline):
    model = BidOpeningRecord
    extra = 0
    fields = ['bid_submission', 'opening_order', 'bid_amount', 'is_valid', 'opened_at']


class EvaluatorAssignmentInline(admin.TabularInline):
    model = EvaluatorAssignment
    extra = 0
    fields = ['evaluator', 'is_leader', 'joined_at']


class EvaluationScoreInline(admin.TabularInline):
    model = EvaluationScore
    extra = 0
    fields = ['bid_submission', 'evaluator', 'technical_score', 'commercial_score', 
              'price_score', 'total_score', 'scored_at']


@admin.register(TenderDocument)
class TenderDocumentAdmin(admin.ModelAdmin):
    list_display = ['document_name', 'section', 'version', 'status', 'publish_date', 'created_at']
    list_filter = ['status', 'publish_date', 'created_at']
    search_fields = ['document_name', 'section__section_name']


@admin.register(ClarificationNotice)
class ClarificationNoticeAdmin(admin.ModelAdmin):
    list_display = ['title', 'section', 'is_published', 'publish_date', 'created_at']
    list_filter = ['is_published', 'publish_date', 'created_at']
    search_fields = ['title', 'section__section_name']


@admin.register(BidSubmission)
class BidSubmissionAdmin(admin.ModelAdmin):
    list_display = ['bid_code', 'section', 'bidder_company', 'bid_amount', 'status', 'submitted_at']
    list_filter = ['status', 'section', 'submitted_at']
    search_fields = ['bid_code', 'bidder_company', 'bidder__username']
    inlines = [BidDocumentInline]
    readonly_fields = ['bid_code', 'created_at', 'updated_at']


@admin.register(BidDocument)
class BidDocumentAdmin(admin.ModelAdmin):
    list_display = ['document_name', 'bid_submission', 'document_type', 'file_size', 'is_sealed', 'uploaded_at']
    list_filter = ['document_type', 'is_sealed', 'uploaded_at']
    search_fields = ['document_name', 'bid_submission__bid_code']


@admin.register(BidOpening)
class BidOpeningAdmin(admin.ModelAdmin):
    list_display = ['section', 'status', 'opening_location', 'started_at', 'completed_at']
    list_filter = ['status', 'started_at', 'completed_at']
    search_fields = ['section__section_name']
    inlines = [BidOpeningRecordInline]


@admin.register(BidOpeningRecord)
class BidOpeningRecordAdmin(admin.ModelAdmin):
    list_display = ['bid_opening', 'bid_submission', 'opening_order', 'bid_amount', 'is_valid', 'opened_at']
    list_filter = ['is_valid', 'opened_at']
    search_fields = ['bid_submission__bid_code']


@admin.register(BidEvaluation)
class BidEvaluationAdmin(admin.ModelAdmin):
    list_display = ['section', 'status', 'started_at', 'completed_at', 'created_at']
    list_filter = ['status', 'started_at', 'completed_at']
    search_fields = ['section__section_name']
    inlines = [EvaluatorAssignmentInline, EvaluationScoreInline]


@admin.register(EvaluatorAssignment)
class EvaluatorAssignmentAdmin(admin.ModelAdmin):
    list_display = ['bid_evaluation', 'evaluator', 'is_leader', 'joined_at']
    list_filter = ['is_leader', 'joined_at']
    search_fields = ['evaluator__username', 'bid_evaluation__section__section_name']


@admin.register(EvaluationScore)
class EvaluationScoreAdmin(admin.ModelAdmin):
    list_display = ['bid_submission', 'evaluator', 'technical_score', 'commercial_score', 
                    'price_score', 'total_score', 'scored_at']
    list_filter = ['scored_at']
    search_fields = ['bid_submission__bid_code', 'evaluator__username']


@admin.register(EvaluationReport)
class EvaluationReportAdmin(admin.ModelAdmin):
    list_display = ['bid_evaluation', 'recommended_winner', 'created_at']
    list_filter = ['created_at']
    search_fields = ['bid_evaluation__section__section_name']


@admin.register(AwardNotice)
class AwardNoticeAdmin(admin.ModelAdmin):
    list_display = ['section', 'awardee', 'award_amount', 'status', 'publish_date']
    list_filter = ['status', 'publish_date']
    search_fields = ['section__section_name', 'awardee__bidder_company']


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ['contract_code', 'contract_name', 'section', 'contract_amount', 
                    'status', 'signed_date']
    list_filter = ['status', 'signed_date', 'created_at']
    search_fields = ['contract_code', 'contract_name', 'section__section_name']
    readonly_fields = ['contract_code', 'created_at', 'updated_at']
