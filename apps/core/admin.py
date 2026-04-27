from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _
from .models import User, Department, RolePermission


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'parent', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'code']
    ordering = ['code']


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ['username', 'email', 'phone', 'role', 'department', 'is_active', 'date_joined']
    list_filter = ['role', 'department', 'is_active', 'is_staff']
    search_fields = ['username', 'email', 'phone', 'company_name']
    ordering = ['-date_joined']

    fieldsets = UserAdmin.fieldsets + (
        (_('扩展信息'), {
            'fields': ('phone', 'role', 'department', 'id_number', 'company_name', 
                      'company_code', 'is_evaluator', 'evaluator_code')
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        (_('扩展信息'), {
            'fields': ('phone', 'role', 'department')
        }),
    )


@admin.register(RolePermission)
class RolePermissionAdmin(admin.ModelAdmin):
    list_display = ['role', 'description', 'created_at', 'updated_at']
    filter_horizontal = ['permissions']
