import logging
import json
import hashlib
import base64
from datetime import datetime, timedelta
from decimal import Decimal
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from .models import (
    RoomCategory, Room, Reservation, RoomCheckIn, RoomUsageRecord,
    RecordingFile, RoomAccessLog
)

logger = logging.getLogger(__name__)


class QRCodeService:
    QR_TYPE_ROOM = 'room'
    QR_TYPE_RESERVATION = 'reservation'
    QR_TYPE_CHECKIN = 'checkin'

    @staticmethod
    def generate_qr_code_content(qr_type, identifier, expire_minutes=60):
        created_at = datetime.now()
        expire_at = created_at + timedelta(minutes=expire_minutes)

        payload = {
            'type': qr_type,
            'id': str(identifier),
            'created_at': created_at.isoformat(),
            'expire_at': expire_at.isoformat(),
        }

        json_str = json.dumps(payload, sort_keys=True)
        signature = QRCodeService._sign_payload(json_str)
        payload['signature'] = signature

        final_payload = json.dumps(payload)
        encoded = base64.urlsafe_b64encode(final_payload.encode('utf-8')).decode('utf-8')

        return encoded, expire_at

    @staticmethod
    def _sign_payload(payload_str, secret_key='bidding-system-secret-2024'):
        combined = f"{payload_str}{secret_key}"
        return hashlib.sha256(combined.encode('utf-8')).hexdigest()[:16]

    @staticmethod
    def validate_qr_code(qr_code_content):
        try:
            decoded = base64.urlsafe_b64decode(qr_code_content.encode('utf-8')).decode('utf-8')
            payload = json.loads(decoded)

            signature = payload.pop('signature', None)
            if not signature:
                return False, None, _('无效的二维码：缺少签名')

            json_str = json.dumps(payload, sort_keys=True)
            expected_signature = QRCodeService._sign_payload(json_str)

            if signature != expected_signature:
                return False, None, _('无效的二维码：签名验证失败')

            expire_at = datetime.fromisoformat(payload['expire_at'])
            if datetime.now() > expire_at:
                return False, payload, _('二维码已过期')

            return True, payload, _('验证通过')

        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.error(f'[QRCodeService] 二维码解析失败: {str(e)}')
            return False, None, _('无效的二维码格式')

    @staticmethod
    def generate_room_qr(room):
        qr_content, expire_at = QRCodeService.generate_qr_code_content(
            QRCodeService.QR_TYPE_ROOM,
            room.id,
            expire_minutes=1440
        )
        return qr_content, expire_at

    @staticmethod
    def generate_reservation_qr(reservation):
        qr_content, expire_at = QRCodeService.generate_qr_code_content(
            QRCodeService.QR_TYPE_RESERVATION,
            reservation.id,
            expire_minutes=60
        )
        return qr_content, expire_at


class RoomReservationService:
    @staticmethod
    @transaction.atomic
    def create_reservation(data, applicant):
        room = data.get('room')
        start_time = data.get('start_time')
        end_time = data.get('end_time')

        if start_time >= end_time:
            raise ValueError(_('开始时间必须早于结束时间'))

        if start_time < datetime.now():
            raise ValueError(_('预约时间不能早于当前时间'))

        if not room.is_available(start_time, end_time):
            raise ValueError(_('该时间段场地已被预约'))

        reservation = Reservation.objects.create(
            room=room,
            section=data.get('section'),
            purpose=data.get('purpose', ''),
            start_time=start_time,
            end_time=end_time,
            applicant=applicant,
            contact_person=data.get('contact_person', applicant.username),
            contact_phone=data.get('contact_phone', ''),
            participant_count=data.get('participant_count', 1),
            status=Reservation.STATUS_DRAFT,
            approval_level=data.get('approval_level', 1)
        )

        if data.get('participants'):
            reservation.participants.set(data.get('participants'))

        logger.info(f'[RoomReservationService] 创建预约草稿: 预约ID={reservation.id}')
        return reservation

    @staticmethod
    @transaction.atomic
    def submit_reservation(reservation):
        if reservation.status != Reservation.STATUS_DRAFT:
            raise ValueError(_('只有草稿状态的预约可以提交'))

        room = reservation.room
        if not room.is_available(reservation.start_time, reservation.end_time, exclude_reservation_id=reservation.id):
            raise ValueError(_('该时间段场地已被其他预约占用'))

        if room.category.permission_level > 1:
            reservation.status = Reservation.STATUS_PENDING
        else:
            reservation.status = Reservation.STATUS_CONFIRMED

        reservation.save()

        if reservation.status == Reservation.STATUS_CONFIRMED:
            room.status = Room.STATUS_RESERVED
            room.save()

        logger.info(f'[RoomReservationService] 提交预约: 预约ID={reservation.id}, 状态={reservation.status}')
        return reservation

    @staticmethod
    @transaction.atomic
    def approve_reservation(reservation, approver, is_approved, comment=None):
        if reservation.status != Reservation.STATUS_PENDING:
            raise ValueError(_('当前状态不允许审批'))

        if is_approved:
            reservation.status = Reservation.STATUS_CONFIRMED
            reservation.approver = approver
            reservation.approval_comment = comment
            reservation.approved_at = datetime.now()
            reservation.save()

            room = reservation.room
            room.status = Room.STATUS_RESERVED
            room.save()

            logger.info(f'[RoomReservationService] 预约审批通过: 预约ID={reservation.id}')
        else:
            reservation.status = Reservation.STATUS_REJECTED
            reservation.approver = approver
            reservation.approval_comment = comment
            reservation.approved_at = datetime.now()
            reservation.save()

            logger.info(f'[RoomReservationService] 预约审批驳回: 预约ID={reservation.id}')

        return reservation

    @staticmethod
    @transaction.atomic
    def cancel_reservation(reservation, operator, reason=None):
        if not reservation.can_cancel():
            raise ValueError(_('当前状态不允许取消预约'))

        old_status = reservation.status
        reservation.status = Reservation.STATUS_CANCELLED
        reservation.save()

        if old_status == Reservation.STATUS_CONFIRMED:
            room = reservation.room
            other_confirmed = Reservation.objects.filter(
                room=room,
                status=Reservation.STATUS_CONFIRMED
            ).exclude(id=reservation.id).exists()

            if not other_confirmed:
                room.status = Room.STATUS_AVAILABLE
                room.save()

        logger.info(f'[RoomReservationService] 取消预约: 预约ID={reservation.id}')
        return reservation

    @staticmethod
    def get_available_rooms(start_time, end_time, room_type=None, capacity=None):
        queryset = Room.objects.filter(
            is_active=True,
            status__in=[Room.STATUS_AVAILABLE, Room.STATUS_RESERVED]
        )

        if room_type:
            queryset = queryset.filter(category__room_type=room_type)

        if capacity:
            queryset = queryset.filter(capacity__gte=capacity)

        available_rooms = []
        for room in queryset:
            if room.is_available(start_time, end_time):
                available_rooms.append(room)

        return available_rooms

    @staticmethod
    def get_user_reservations(user, status=None, include_past=True):
        queryset = Reservation.objects.filter(applicant=user)

        if status:
            queryset = queryset.filter(status=status)

        if not include_past:
            queryset = queryset.filter(end_time__gte=datetime.now())

        return queryset.select_related('room', 'room__category', 'section').order_by('-start_time')


class CheckInService:
    @staticmethod
    @transaction.atomic
    def check_in_by_qr(qr_code_content, user, device_info=None, ip_address=None):
        is_valid, payload, message = QRCodeService.validate_qr_code(qr_code_content)

        if not is_valid:
            RoomAccessLog.objects.create(
                room=None,
                user=user,
                action='checkin_attempt',
                device_info=device_info,
                ip_address=ip_address,
                is_authorized=False,
                unauthorized_reason=message,
                detail=f'QR: {qr_code_content[:50]}...'
            )
            return False, None, message

        qr_type = payload.get('type')
        identifier = payload.get('id')

        if qr_type == QRCodeService.QR_TYPE_RESERVATION:
            return CheckInService._check_in_by_reservation(
                int(identifier), user, device_info, ip_address
            )
        elif qr_type == QRCodeService.QR_TYPE_ROOM:
            return CheckInService._check_in_by_room(
                int(identifier), user, device_info, ip_address
            )
        else:
            return False, None, _('不支持的二维码类型')

    @staticmethod
    def _check_in_by_reservation(reservation_id, user, device_info, ip_address):
        try:
            reservation = Reservation.objects.select_related('room').get(id=reservation_id)
        except Reservation.DoesNotExist:
            return False, None, _('预约不存在')

        now = datetime.now()
        check_in_window_start = reservation.start_time - timedelta(minutes=30)
        check_in_window_end = reservation.end_time

        if now < check_in_window_start:
            return False, reservation, _('尚未到入场时间，最早可提前30分钟入场')

        if now > check_in_window_end:
            return False, reservation, _('预约已过期')

        if reservation.status == Reservation.STATUS_PENDING:
            return False, reservation, _('预约尚未确认')

        if reservation.status in [Reservation.STATUS_CANCELLED, Reservation.STATUS_REJECTED]:
            return False, reservation, _('预约已取消或被拒绝')

        if reservation.status == Reservation.STATUS_COMPLETED:
            return False, reservation, _('预约已完成')

        is_authorized = CheckInService._verify_user_authorization(reservation, user)
        if not is_authorized:
            RoomAccessLog.objects.create(
                room=reservation.room,
                user=user,
                action='checkin_attempt',
                device_info=device_info,
                ip_address=ip_address,
                is_authorized=False,
                unauthorized_reason=_('用户不在预约名单中'),
                detail=f'Reservation: {reservation_id}'
            )
            return False, reservation, _('您不在该预约的参与人员名单中')

        return CheckInService._process_check_in(reservation, user, device_info, ip_address)

    @staticmethod
    def _check_in_by_room(room_id, user, device_info, ip_address):
        try:
            room = Room.objects.select_related('category').get(id=room_id)
        except Room.DoesNotExist:
            return False, None, _('场地不存在')

        now = datetime.now()

        active_reservations = Reservation.objects.filter(
            room=room,
            status__in=[Reservation.STATUS_CONFIRMED, Reservation.STATUS_IN_USE],
            start_time__lte=now + timedelta(minutes=30),
            end_time__gte=now
        ).select_related('applicant')

        if not active_reservations.exists():
            RoomAccessLog.objects.create(
                room=room,
                user=user,
                action='checkin_attempt',
                device_info=device_info,
                ip_address=ip_address,
                is_authorized=False,
                unauthorized_reason=_('当前时间该场地无有效预约'),
            )
            return False, None, _('当前时间该场地无有效预约')

        for reservation in active_reservations:
            is_authorized = CheckInService._verify_user_authorization(reservation, user)
            if is_authorized:
                return CheckInService._process_check_in(reservation, user, device_info, ip_address)

        RoomAccessLog.objects.create(
            room=room,
            user=user,
            action='checkin_attempt',
            device_info=device_info,
            ip_address=ip_address,
            is_authorized=False,
            unauthorized_reason=_('用户不在该时间段的任何预约名单中'),
        )
        return False, active_reservations.first(), _('您不在该时间段的预约名单中')

    @staticmethod
    def _verify_user_authorization(reservation, user):
        if reservation.applicant == user:
            return True

        if reservation.participants.filter(id=user.id).exists():
            return True

        if user.role in ['admin', 'monitor']:
            return True

        return False

    @staticmethod
    @transaction.atomic
    def _process_check_in(reservation, user, device_info, ip_address):
        now = datetime.now()

        if reservation.status == Reservation.STATUS_CONFIRMED:
            reservation.status = Reservation.STATUS_IN_USE
            reservation.actual_start_time = now
            reservation.save()

            room = reservation.room
            room.status = Room.STATUS_OCCUPIED
            room.save()

            RoomUsageRecord.objects.create(
                reservation=reservation,
                room=reservation.room,
                scheduled_start_time=reservation.start_time,
                scheduled_end_time=reservation.end_time,
                actual_start_time=now,
                participant_count=reservation.participant_count,
            )

        existing_checkin = RoomCheckIn.objects.filter(
            reservation=reservation,
            user=user,
            check_out_time__isnull=True
        ).first()

        if existing_checkin:
            return True, reservation, _('您已签到，请勿重复操作')

        check_in = RoomCheckIn.objects.create(
            reservation=reservation,
            room=reservation.room,
            user=user,
            check_in_type=RoomCheckIn.CHECK_IN_TYPE_QR,
            check_in_time=now,
            is_valid=True,
            qr_code_scan_data=f'QR verified at {now}',
            device_info=device_info
        )

        RoomAccessLog.objects.create(
            room=reservation.room,
            user=user,
            action='checkin',
            device_info=device_info,
            ip_address=ip_address,
            is_authorized=True,
            detail=f'Reservation: {reservation.id}, CheckIn: {check_in.id}'
        )

        logger.info(f'[CheckInService] 签到成功: 预约ID={reservation.id}, 用户={user.id}')
        return True, reservation, _('签到成功')

    @staticmethod
    @transaction.atomic
    def check_out(reservation, user, device_info=None, ip_address=None):
        if reservation.status != Reservation.STATUS_IN_USE:
            return False, _('当前状态不允许签退')

        now = datetime.now()

        check_ins = RoomCheckIn.objects.filter(
            reservation=reservation,
            check_out_time__isnull=True
        )

        for check_in in check_ins:
            check_in.check_out_time = now
            check_in.save()

        reservation.status = Reservation.STATUS_COMPLETED
        reservation.actual_end_time = now
        reservation.save()

        try:
            usage_record = RoomUsageRecord.objects.get(reservation=reservation)
            usage_record.actual_end_time = now
            usage_record.actual_participant_count = check_ins.count()
            usage_record.save()
        except RoomUsageRecord.DoesNotExist:
            pass

        room = reservation.room
        room.status = Room.STATUS_AVAILABLE
        room.save()

        RoomAccessLog.objects.create(
            room=room,
            user=user,
            action='checkout',
            device_info=device_info,
            ip_address=ip_address,
            is_authorized=True
        )

        logger.info(f'[CheckInService] 签退成功: 预约ID={reservation.id}')
        return True, _('签退成功')

    @staticmethod
    @transaction.atomic
    def manual_check_in(reservation, user, operator, device_info=None):
        if reservation.status not in [Reservation.STATUS_CONFIRMED, Reservation.STATUS_IN_USE]:
            return False, _('预约状态不正确')

        now = datetime.now()

        if reservation.status == Reservation.STATUS_CONFIRMED:
            reservation.status = Reservation.STATUS_IN_USE
            reservation.actual_start_time = now
            reservation.save()

            room = reservation.room
            room.status = Room.STATUS_OCCUPIED
            room.save()

        check_in = RoomCheckIn.objects.create(
            reservation=reservation,
            room=reservation.room,
            user=user,
            check_in_type=RoomCheckIn.CHECK_IN_TYPE_MANUAL,
            check_in_time=now,
            is_valid=True,
            device_info=device_info,
            remark=f'由操作员 {operator.username} 手工登记'
        )

        logger.info(f'[CheckInService] 手工签到: 预约ID={reservation.id}, 用户={user.id}')
        return True, check_in


class RoomUsageService:
    @staticmethod
    def get_usage_statistics(room, start_date=None, end_date=None):
        queryset = RoomUsageRecord.objects.filter(room=room)

        if start_date:
            queryset = queryset.filter(scheduled_start_time__date__gte=start_date)
        if end_date:
            queryset = queryset.filter(scheduled_start_time__date__lte=end_date)

        total_reservations = queryset.count()
        completed_reservations = queryset.filter(actual_start_time__isnull=False).count()

        total_scheduled_duration = 0
        total_actual_duration = 0

        for record in queryset:
            total_scheduled_duration += record.scheduled_duration or 0
            total_actual_duration += record.actual_duration or 0

        return {
            'room': room,
            'period_start': start_date,
            'period_end': end_date,
            'total_reservations': total_reservations,
            'completed_reservations': completed_reservations,
            'total_scheduled_duration_minutes': total_scheduled_duration,
            'total_actual_duration_minutes': total_actual_duration,
            'utilization_rate': (total_actual_duration / total_scheduled_duration * 100) 
            if total_scheduled_duration > 0 else 0
        }

    @staticmethod
    def get_current_usage(room):
        now = datetime.now()

        active_reservation = Reservation.objects.filter(
            room=room,
            status=Reservation.STATUS_IN_USE
        ).select_related('applicant').first()

        if active_reservation:
            check_ins = RoomCheckIn.objects.filter(
                reservation=active_reservation,
                check_out_time__isnull=True
            ).select_related('user')

            return {
                'is_occupied': True,
                'reservation': active_reservation,
                'check_in_count': check_ins.count(),
                'checked_in_users': list(check_ins),
            }
        else:
            next_reservation = Reservation.objects.filter(
                room=room,
                status=Reservation.STATUS_CONFIRMED,
                start_time__gte=now
            ).order_by('start_time').first()

            return {
                'is_occupied': False,
                'next_reservation': next_reservation,
            }


class RecordingService:
    @staticmethod
    @transaction.atomic
    def create_recording(reservation, file_name, file_path, file_size, duration,
                        start_time, end_time, camera_channel=None):
        recording = RecordingFile.objects.create(
            reservation=reservation,
            room=reservation.room,
            recording_type=RecordingFile.RECORDING_TYPE_VIDEO,
            file_name=file_name,
            file_path=file_path,
            file_size=file_size,
            duration=duration,
            start_time=start_time,
            end_time=end_time,
            camera_channel=camera_channel,
            is_encrypted=True
        )

        try:
            usage_record = RoomUsageRecord.objects.get(reservation=reservation)
            usage_record.has_recording = True
            usage_record.recording_files_count += 1
            usage_record.save()
        except RoomUsageRecord.DoesNotExist:
            pass

        logger.info(f'[RecordingService] 创建录像记录: 预约ID={reservation.id}, 文件={file_name}')
        return recording

    @staticmethod
    def get_recordings_for_reservation(reservation):
        return RecordingFile.objects.filter(
            reservation=reservation
        ).order_by('start_time')

    @staticmethod
    def log_recording_access(recording, user, ip_address=None):
        recording.access_count += 1
        recording.last_access_at = datetime.now()
        recording.last_access_by = user
        recording.save(update_fields=['access_count', 'last_access_at', 'last_access_by'])

        RoomAccessLog.objects.create(
            room=recording.room,
            user=user,
            action='recording_access',
            ip_address=ip_address,
            is_authorized=True,
            detail=f'Recording: {recording.id}, File: {recording.file_name}'
        )

        logger.info(f'[RecordingService] 录像访问: 录像ID={recording.id}, 用户={user.id}')
