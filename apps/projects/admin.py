from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from datetime import datetime
from .models import Project, ProjectApproval, Section, SectionFile


class SectionInline(admin.TabularInline):
    model = Section
    extra = 0
    fields = ['section_code', 'section_name', 'budget', 'deposit_amount', 'status']
    readonly_fields = ['section_code']


class ProjectApprovalInline(admin.TabularInline):
    model = ProjectApproval
    extra = 0
    fields = ['approver', 'approval_level', 'status', 'comment', 'processed_at']


class SectionFileInline(admin.TabularInline):
    model = SectionFile
    extra = 0
    fields = ['file_name', 'file_type', 'uploaded_by', 'is_public', 'created_at']


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ['project_code', 'project_name', 'project_type', 'tenderer_company',
                   'total_budget', 'status', 'created_at']
    list_filter = ['status', 'project_type', 'created_at']
    search_fields = ['project_code', 'project_name', 'tenderer_company']
    inlines = [SectionInline, ProjectApprovalInline]
    readonly_fields = ['project_code', 'created_at', 'updated_at', 'approved_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('project_code', 'project_name', 'project_type', 'tenderer_company',
                      'tenderer', 'project_manager', 'total_budget')
        }),
        (_('项目详情'), {
            'fields': ('description', 'location', 'start_date', 'end_date')
        }),
        (_('状态信息'), {
            'fields': ('status', 'created_by', 'created_at', 'updated_at', 'approved_at', 'approved_by')
        }),
    ]


@admin.register(ProjectApproval)
class ProjectApprovalAdmin(admin.ModelAdmin):
    list_display = ['project', 'approver', 'approval_level', 'status', 'created_at', 'processed_at']
    list_filter = ['status', 'approval_level', 'created_at']
    search_fields = ['project__project_name', 'approver__username']


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ['section_code', 'section_name', 'project', 'budget',
                   'deposit_amount', 'status', 'tendering_end_date']
    list_filter = ['status', 'project', 'created_at']
    search_fields = ['section_code', 'section_name', 'project__project_name']
    inlines = [SectionFileInline]
    readonly_fields = ['section_code', 'created_at', 'updated_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('section_code', 'section_name', 'project', 'section_description')
        }),
        (_('预算与保证金'), {
            'fields': ('budget', 'deposit_amount')
        }),
        (_('时间安排'), {
            'fields': ('tendering_start_date', 'tendering_end_date', 'opening_date')
        }),
        (_('状态信息'), {
            'fields': ('status', 'created_by', 'created_at', 'updated_at')
        }),
    ]


@admin.register(SectionFile)
class SectionFileAdmin(admin.ModelAdmin):
    list_display = ['file_name', 'section', 'file_type', 'uploaded_by', 'is_public', 'created_at']
    list_filter = ['file_type', 'is_public', 'created_at']
    search_fields = ['file_name', 'section__section_name']
