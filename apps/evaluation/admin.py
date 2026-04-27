from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from datetime import datetime
from .models import (
    RoomCategory, Room, Reservation, RoomCheckIn, RoomUsageRecord,
    RecordingFile, RoomAccessLog
)


class ReservationInline(admin.TabularInline):
    model = Reservation
    extra = 0
    fields = ['reservation_no', 'purpose', 'start_time', 'end_time', 'applicant', 'status']
    readonly_fields = ['reservation_no']


class RoomCheckInInline(admin.TabularInline):
    model = RoomCheckIn
    extra = 0
    fields = ['user', 'check_in_type', 'check_in_time', 'check_out_time', 'is_valid']
    readonly_fields = ['check_in_time']


class RecordingFileInline(admin.TabularInline):
    model = RecordingFile
    extra = 0
    fields = ['file_name', 'recording_type', 'file_size', 'duration', 'start_time']
    readonly_fields = ['start_time']


@admin.register(RoomCategory)
class RoomCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'room_type', 'permission_level', 'is_active', 'created_at']
    list_filter = ['room_type', 'is_active', 'created_at']
    search_fields = ['name']
    ordering = ['permission_level']


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ['room_code', 'room_name', 'category', 'floor', 'capacity',
                    'has_camera', 'has_recording', 'status', 'is_active']
    list_filter = ['category', 'status', 'is_active', 'has_camera', 'has_recording']
    search_fields = ['room_code', 'room_name', 'floor', 'location']
    inlines = [ReservationInline]
    readonly_fields = ['created_at', 'updated_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('room_code', 'room_name', 'category', 'floor', 'location', 'capacity')
        }),
        (_('设备配置'), {
            'fields': ('equipment', 'has_camera', 'has_recording')
        }),
        (_('状态信息'), {
            'fields': ('status', 'qr_code', 'is_active', 'description')
        }),
        (_('时间戳'), {
            'fields': ('created_at', 'updated_at')
        }),
    ]


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ['reservation_no', 'room', 'purpose', 'start_time', 'end_time',
                    'applicant', 'status', 'created_at']
    list_filter = ['status', 'room', 'start_time', 'end_time', 'created_at']
    search_fields = ['reservation_no', 'purpose', 'applicant__username',
                     'contact_person', 'contact_phone']
    readonly_fields = ['reservation_no', 'created_at', 'updated_at']
    filter_horizontal = ['participants']
    inlines = [RoomCheckInInline, RecordingFileInline]
    fieldsets = [
        (_('基本信息'), {
            'fields': ('reservation_no', 'room', 'section', 'purpose')
        }),
        (_('时间安排'), {
            'fields': ('start_time', 'end_time', 'actual_start_time',
                      'actual_end_time', 'actual_duration')
        }),
        (_('申请人信息'), {
            'fields': ('applicant', 'contact_person', 'contact_phone',
                      'participant_count', 'participants')
        }),
        (_('审批信息'), {
            'fields': ('status', 'approval_level', 'approver', 'approval_comment', 'approved_at')
        }),
        (_('其他信息'), {
            'fields': ('qr_code', 'remark')
        }),
        (_('时间戳'), {
            'fields': ('created_at', 'updated_at')
        }),
    ]
    actions = ['confirm_reservations', 'cancel_reservations', 'complete_reservations']

    def confirm_reservations(self, request, queryset):
        queryset.filter(status=Reservation.STATUS_PENDING).update(
            status=Reservation.STATUS_CONFIRMED,
            approver=request.user,
            approved_at=datetime.now()
        )
        self.message_user(request, _('已批量确认预约'))
    confirm_reservations.short_description = _('批量确认预约')

    def cancel_reservations(self, request, queryset):
        for res in queryset.filter(status__in=[Reservation.STATUS_PENDING, Reservation.STATUS_CONFIRMED]):
            if res.can_cancel():
                res.status = Reservation.STATUS_CANCELLED
                res.save()
        self.message_user(request, _('已批量取消预约'))
    cancel_reservations.short_description = _('批量取消预约')

    def complete_reservations(self, request, queryset):
        queryset.filter(status=Reservation.STATUS_IN_USE).update(
            status=Reservation.STATUS_COMPLETED,
            actual_end_time=datetime.now()
        )
        self.message_user(request, _('已批量完成预约'))
    complete_reservations.short_description = _('批量完成预约')


@admin.register(RoomCheckIn)
class RoomCheckInAdmin(admin.ModelAdmin):
    list_display = ['reservation', 'room', 'user', 'check_in_type',
                    'check_in_time', 'check_out_time', 'is_valid']
    list_filter = ['check_in_type', 'is_valid', 'check_in_time']
    search_fields = ['user__username', 'reservation__reservation_no', 'room__room_name']
    readonly_fields = ['check_in_time', 'created_at']


@admin.register(RoomUsageRecord)
class RoomUsageRecordAdmin(admin.ModelAdmin):
    list_display = ['room', 'reservation', 'scheduled_start_time', 'scheduled_duration',
                    'actual_start_time', 'actual_duration', 'participant_count',
                    'actual_participant_count', 'has_recording']
    list_filter = ['room', 'has_recording', 'scheduled_start_time']
    search_fields = ['room__room_name', 'reservation__reservation_no']
    readonly_fields = ['scheduled_duration', 'actual_duration', 'created_at', 'updated_at']


@admin.register(RecordingFile)
class RecordingFileAdmin(admin.ModelAdmin):
    list_display = ['file_name', 'reservation', 'room', 'recording_type',
                    'file_size', 'duration', 'start_time', 'is_encrypted', 'access_count']
    list_filter = ['recording_type', 'is_encrypted', 'start_time', 'room']
    search_fields = ['file_name', 'reservation__reservation_no', 'room__room_name']
    readonly_fields = ['access_count', 'last_access_at', 'created_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('file_name', 'recording_type', 'room', 'reservation')
        }),
        (_('文件信息'), {
            'fields': ('file_path', 'file_size', 'duration')
        }),
        (_('录制时间'), {
            'fields': ('start_time', 'end_time', 'camera_channel')
        }),
        (_('安全信息'), {
            'fields': ('is_encrypted', 'encryption_key')
        }),
        (_('访问信息'), {
            'fields': ('access_count', 'last_access_at', 'last_access_by')
        }),
        (_('其他信息'), {
            'fields': ('remark', 'created_at')
        }),
    ]


@admin.register(RoomAccessLog)
class RoomAccessLogAdmin(admin.ModelAdmin):
    list_display = ['room', 'user', 'action', 'access_time',
                    'ip_address', 'is_authorized']
    list_filter = ['action', 'is_authorized', 'access_time', 'room']
    search_fields = ['user__username', 'room__room_name', 'action', 'ip_address']
    readonly_fields = ['access_time']
    fieldsets = [
        (_('访问信息'), {
            'fields': ('room', 'user', 'action', 'access_time')
        }),
        (_('设备信息'), {
            'fields': ('device_info', 'ip_address')
        }),
        (_('授权信息'), {
            'fields': ('is_authorized', 'unauthorized_reason', 'detail')
        }),
    ]
