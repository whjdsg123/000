from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from datetime import datetime, timedelta


class RoomCategory(models.Model):
    ROOM_TYPE_EVALUATION = 'evaluation'
    ROOM_TYPE_MONITOR = 'monitor'
    ROOM_TYPE_MEETING = 'meeting'

    ROOM_TYPE_CHOICES = [
        (ROOM_TYPE_EVALUATION, _('评标室')),
        (ROOM_TYPE_MONITOR, _('监控室')),
        (ROOM_TYPE_MEETING, _('会议室')),
    ]

    name = models.CharField(_('类别名称'), max_length=100)
    room_type = models.CharField(_('房间类型'), max_length=30, choices=ROOM_TYPE_CHOICES)
    description = models.TextField(_('类别描述'), blank=True, null=True)
    permission_level = models.IntegerField(_('权限级别'), default=1,
        help_text=_('数值越大，权限要求越高'))
    is_active = models.BooleanField(_('是否启用'), default=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('场地类别')
        verbose_name_plural = _('场地类别')
        ordering = ['permission_level']

    def __str__(self):
        return self.name


class Room(models.Model):
    STATUS_AVAILABLE = 'available'
    STATUS_OCCUPIED = 'occupied'
    STATUS_MAINTENANCE = 'maintenance'
    STATUS_RESERVED = 'reserved'

    STATUS_CHOICES = [
        (STATUS_AVAILABLE, _('可用')),
        (STATUS_OCCUPIED, _('使用中')),
        (STATUS_RESERVED, _('已预约')),
        (STATUS_MAINTENANCE, _('维护中')),
    ]

    room_code = models.CharField(_('房间编号'), max_length=50, unique=True)
    room_name = models.CharField(_('房间名称'), max_length=100)
    category = models.ForeignKey(
        RoomCategory,
        on_delete=models.PROTECT,
        related_name='rooms',
        verbose_name=_('房间类别')
    )
    floor = models.CharField(_('所在楼层'), max_length=20, blank=True, null=True)
    location = models.CharField(_('具体位置'), max_length=200, blank=True, null=True)
    capacity = models.IntegerField(_('容纳人数'), default=10)
    equipment = models.TextField(_('设备配置'), blank=True, null=True,
        help_text=_('摄像头、录音设备、投影仪等'))
    has_camera = models.BooleanField(_('是否有摄像头'), default=True)
    has_recording = models.BooleanField(_('是否有录音设备'), default=True)
    description = models.TextField(_('房间描述'), blank=True, null=True)
    status = models.CharField(_('当前状态'), max_length=30, choices=STATUS_CHOICES,
                              default=STATUS_AVAILABLE)
    qr_code = models.ImageField(_('入场二维码'), upload_to='room_qrcodes/',
                                null=True, blank=True)
    is_active = models.BooleanField(_('是否启用'), default=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('场地')
        verbose_name_plural = _('场地')
        ordering = ['room_code']

    def __str__(self):
        return f"{self.room_code} - {self.room_name}"

    def is_available(self, start_time, end_time, exclude_reservation_id=None):
        if self.status == Room.STATUS_MAINTENANCE:
            return False
        if self.status == Room.STATUS_OCCUPIED:
            return False
        
        overlapping = Reservation.objects.filter(
            room=self,
            status__in=[Reservation.STATUS_PENDING, Reservation.STATUS_CONFIRMED, Reservation.STATUS_IN_USE],
            start_time__lt=end_time,
            end_time__gt=start_time
        )
        
        if exclude_reservation_id:
            overlapping = overlapping.exclude(id=exclude_reservation_id)
        
        return not overlapping.exists()


class Reservation(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PENDING = 'pending'
    STATUS_CONFIRMED = 'confirmed'
    STATUS_IN_USE = 'in_use'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_PENDING, _('待审批')),
        (STATUS_CONFIRMED, _('已确认')),
        (STATUS_IN_USE, _('使用中')),
        (STATUS_COMPLETED, _('已完成')),
        (STATUS_CANCELLED, _('已取消')),
        (STATUS_REJECTED, _('已拒绝')),
    ]

    reservation_no = models.CharField(_('预约编号'), max_length=50, unique=True)
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name='reservations',
        verbose_name=_('预约场地')
    )
    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='room_reservations',
        verbose_name=_('关联标段')
    )
    purpose = models.CharField(_('使用目的'), max_length=200,
        help_text=_('如：第一标段评标、监督抽查等'))
    start_time = models.DateTimeField(_('开始时间'))
    end_time = models.DateTimeField(_('结束时间'))
    actual_start_time = models.DateTimeField(_('实际开始时间'), null=True, blank=True)
    actual_end_time = models.DateTimeField(_('实际结束时间'), null=True, blank=True)
    actual_duration = models.IntegerField(_('实际使用时长(分钟)'), null=True, blank=True)
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='room_reservations',
        verbose_name=_('申请人')
    )
    contact_person = models.CharField(_('联系人'), max_length=100)
    contact_phone = models.CharField(_('联系电话'), max_length=50)
    participant_count = models.IntegerField(_('参与人数'), default=1)
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='room_participations',
        blank=True,
        verbose_name=_('参与人员')
    )
    status = models.CharField(_('预约状态'), max_length=30, choices=STATUS_CHOICES,
                              default=STATUS_DRAFT)
    approval_level = models.IntegerField(_('审批级别'), default=1)
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_reservations',
        verbose_name=_('审批人')
    )
    approval_comment = models.TextField(_('审批意见'), blank=True, null=True)
    approved_at = models.DateTimeField(_('审批时间'), null=True, blank=True)
    qr_code = models.ImageField(_('入场二维码'), upload_to='reservation_qrcodes/',
                                null=True, blank=True)
    remark = models.TextField(_('备注'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('场地预约')
        verbose_name_plural = _('场地预约')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['start_time', 'end_time']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.reservation_no} - {self.room.room_name}"

    def save(self, *args, **kwargs):
        if not self.reservation_no:
            self.reservation_no = self._generate_reservation_no()
        if self.actual_start_time and self.actual_end_time:
            duration = self.actual_end_time - self.actual_start_time
            self.actual_duration = int(duration.total_seconds() / 60)
        super().save(*args, **kwargs)

    def _generate_reservation_no(self):
        today = datetime.now()
        prefix = f"RES{today.strftime('%Y%m')}"
        latest = Reservation.objects.filter(
            reservation_no__startswith=prefix
        ).order_by('-reservation_no').first()
        if latest:
            seq = int(latest.reservation_no[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"

    def can_cancel(self):
        if self.status in [Reservation.STATUS_COMPLETED, Reservation.STATUS_CANCELLED,
                           Reservation.STATUS_REJECTED, Reservation.STATUS_IN_USE]:
            return False
        return True

    def check_in(self, user):
        if self.status != Reservation.STATUS_CONFIRMED:
            return False, _('预约状态不正确')
        
        now = datetime.now()
        if now < self.start_time - timedelta(minutes=30):
            return False, _('尚未到入场时间')
        if now > self.end_time:
            return False, _('预约已过期')
        
        self.status = Reservation.STATUS_IN_USE
        self.actual_start_time = now
        self.room.status = Room.STATUS_OCCUPIED
        self.room.save()
        self.save()
        
        RoomCheckIn.objects.create(
            reservation=self,
            room=self.room,
            user=user,
            check_in_time=now,
            is_valid=True
        )
        
        return True, _('签到成功')

    def check_out(self):
        if self.status != Reservation.STATUS_IN_USE:
            return False, _('当前不是使用中状态')
        
        now = datetime.now()
        self.status = Reservation.STATUS_COMPLETED
        self.actual_end_time = now
        self.room.status = Room.STATUS_AVAILABLE
        self.room.save()
        self.save()
        
        return True, _('签退成功')


class RoomCheckIn(models.Model):
    CHECK_IN_TYPE_QR = 'qr'
    CHECK_IN_TYPE_MANUAL = 'manual'
    CHECK_IN_TYPE_CARD = 'card'

    CHECK_IN_TYPE_CHOICES = [
        (CHECK_IN_TYPE_QR, _('二维码扫码')),
        (CHECK_IN_TYPE_MANUAL, _('手工登记')),
        (CHECK_IN_TYPE_CARD, _('刷卡')),
    ]

    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name='check_ins',
        verbose_name=_('预约记录')
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name='check_ins',
        verbose_name=_('场地')
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='room_check_ins',
        verbose_name=_('签到人员')
    )
    check_in_type = models.CharField(_('签到方式'), max_length=30,
                                      choices=CHECK_IN_TYPE_CHOICES, default=CHECK_IN_TYPE_QR)
    check_in_time = models.DateTimeField(_('签到时间'))
    check_out_time = models.DateTimeField(_('签退时间'), null=True, blank=True)
    is_valid = models.BooleanField(_('是否有效'), default=True)
    invalid_reason = models.CharField(_('无效原因'), max_length=200, blank=True, null=True)
    qr_code_scan_data = models.TextField(_('二维码扫描数据'), blank=True, null=True)
    device_info = models.TextField(_('设备信息'), blank=True, null=True)
    remark = models.TextField(_('备注'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('场地签到记录')
        verbose_name_plural = _('场地签到记录')
        ordering = ['-check_in_time']

    def __str__(self):
        return f"{self.user.username} - {self.room.room_name} - {self.check_in_time}"


class RoomUsageRecord(models.Model):
    reservation = models.OneToOneField(
        Reservation,
        on_delete=models.CASCADE,
        related_name='usage_record',
        verbose_name=_('预约记录')
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name='usage_records',
        verbose_name=_('场地')
    )
    scheduled_start_time = models.DateTimeField(_('预约开始时间'))
    scheduled_end_time = models.DateTimeField(_('预约结束时间'))
    actual_start_time = models.DateTimeField(_('实际开始时间'), null=True, blank=True)
    actual_end_time = models.DateTimeField(_('实际结束时间'), null=True, blank=True)
    scheduled_duration = models.IntegerField(_('预约时长(分钟)'))
    actual_duration = models.IntegerField(_('实际时长(分钟)'), null=True, blank=True)
    participant_count = models.IntegerField(_('参与人数'), default=0)
    actual_participant_count = models.IntegerField(_('实际签到人数'), default=0)
    has_recording = models.BooleanField(_('是否有录像'), default=False)
    recording_files_count = models.IntegerField(_('录像文件数量'), default=0)
    usage_summary = models.TextField(_('使用摘要'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('场地使用记录')
        verbose_name_plural = _('场地使用记录')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.room.room_name} - {self.actual_start_time or self.scheduled_start_time}"

    def save(self, *args, **kwargs):
        if self.scheduled_start_time and self.scheduled_end_time:
            duration = self.scheduled_end_time - self.scheduled_start_time
            self.scheduled_duration = int(duration.total_seconds() / 60)
        if self.actual_start_time and self.actual_end_time:
            duration = self.actual_end_time - self.actual_start_time
            self.actual_duration = int(duration.total_seconds() / 60)
        super().save(*args, **kwargs)


class RecordingFile(models.Model):
    RECORDING_TYPE_VIDEO = 'video'
    RECORDING_TYPE_AUDIO = 'audio'

    RECORDING_TYPE_CHOICES = [
        (RECORDING_TYPE_VIDEO, _('录像')),
        (RECORDING_TYPE_AUDIO, _('录音')),
    ]

    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name='recordings',
        verbose_name=_('预约记录')
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name='recordings',
        verbose_name=_('场地')
    )
    recording_type = models.CharField(_('录制类型'), max_length=30,
                                       choices=RECORDING_TYPE_CHOICES, default=RECORDING_TYPE_VIDEO)
    file_name = models.CharField(_('文件名称'), max_length=200)
    file_path = models.FileField(_('文件路径'), upload_to='room_recordings/')
    file_size = models.BigIntegerField(_('文件大小'), default=0)
    duration = models.IntegerField(_('时长(秒)'), default=0)
    start_time = models.DateTimeField(_('开始录制时间'))
    end_time = models.DateTimeField(_('结束录制时间'), null=True, blank=True)
    camera_channel = models.CharField(_('摄像头通道'), max_length=50, blank=True, null=True)
    is_encrypted = models.BooleanField(_('是否加密'), default=True)
    encryption_key = models.CharField(_('加密密钥'), max_length=100, blank=True, null=True)
    access_count = models.IntegerField(_('访问次数'), default=0)
    last_access_at = models.DateTimeField(_('最后访问时间'), null=True, blank=True)
    last_access_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='accessed_recordings',
        verbose_name=_('最后访问人')
    )
    remark = models.TextField(_('备注'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('录像文件')
        verbose_name_plural = _('录像文件')
        ordering = ['-start_time']

    def __str__(self):
        return f"{self.file_name} - {self.room.room_name}"


class RoomAccessLog(models.Model):
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name='access_logs',
        verbose_name=_('场地')
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='room_access_logs',
        verbose_name=_('用户')
    )
    action = models.CharField(_('操作'), max_length=50)
    access_time = models.DateTimeField(_('访问时间'), auto_now_add=True)
    device_info = models.TextField(_('设备信息'), blank=True, null=True)
    ip_address = models.GenericIPAddressField(_('IP地址'), null=True, blank=True)
    is_authorized = models.BooleanField(_('是否授权'), default=True)
    unauthorized_reason = models.CharField(_('未授权原因'), max_length=200, blank=True, null=True)
    detail = models.TextField(_('详细信息'), blank=True, null=True)

    class Meta:
        verbose_name = _('场地访问日志')
        verbose_name_plural = _('场地访问日志')
        ordering = ['-access_time']

    def __str__(self):
        return f"{self.user.username} - {self.action} - {self.access_time}"
