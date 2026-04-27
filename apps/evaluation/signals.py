import logging
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _
from datetime import datetime

from .models import Reservation, RoomCheckIn
from .services import QRCodeService
from apps.notification.services import NotificationService, TodoService

logger = logging.getLogger(__name__)


@receiver(post_save, sender=Reservation)
def handle_reservation_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[EvaluationSignals] 新预约创建: 预约ID={instance.id}, 场地={instance.room.id}')

    if instance.status == Reservation.STATUS_CONFIRMED:
        _handle_reservation_confirmed(instance)
    elif instance.status == Reservation.STATUS_COMPLETED:
        _handle_reservation_completed(instance)
    elif instance.status == Reservation.STATUS_CANCELLED:
        _handle_reservation_cancelled(instance)


def _handle_reservation_confirmed(reservation):
    logger.info(f'[EvaluationSignals] 处理预约确认: 预约ID={reservation.id}')

    qr_content, expire_at = QRCodeService.generate_reservation_qr(reservation)
    logger.info(f'[EvaluationSignals] 生成预约二维码: 预约ID={reservation.id}')

    context = {
        'room_name': reservation.room.room_name,
        'room_code': reservation.room.room_code,
        'purpose': reservation.purpose,
        'start_time': reservation.start_time.strftime('%Y-%m-%d %H:%M'),
        'end_time': reservation.end_time.strftime('%Y-%m-%d %H:%M'),
    }

    NotificationService.notify_user(
        recipient=reservation.applicant,
        template_code='ROOM_RESERVATION_CONFIRMED',
        context=context,
        related_object=reservation
    )

    if reservation.participants.exists():
        for participant in reservation.participants.all():
            if participant != reservation.applicant:
                NotificationService.notify_user(
                    recipient=participant,
                    template_code='ROOM_RESERVATION_CONFIRMED',
                    context=context,
                    related_object=reservation
                )

    logger.info(f'[EvaluationSignals] 预约确认通知已发送: 预约ID={reservation.id}')


def _handle_reservation_completed(reservation):
    logger.info(f'[EvaluationSignals] 处理预约完成: 预约ID={reservation.id}')

    if reservation.actual_start_time and reservation.actual_end_time:
        duration = reservation.actual_end_time - reservation.actual_start_time
        duration_minutes = int(duration.total_seconds() / 60)
        logger.info(f'[EvaluationSignals] 实际使用时长: {duration_minutes} 分钟')


def _handle_reservation_cancelled(reservation):
    logger.info(f'[EvaluationSignals] 处理预约取消: 预约ID={reservation.id}')

    context = {
        'room_name': reservation.room.room_name,
        'room_code': reservation.room.room_code,
        'purpose': reservation.purpose,
        'start_time': reservation.start_time.strftime('%Y-%m-%d %H:%M'),
        'end_time': reservation.end_time.strftime('%Y-%m-%d %H:%M'),
        'cancelled_time': datetime.now().strftime('%Y-%m-%d %H:%M'),
    }

    NotificationService.notify_user(
        recipient=reservation.applicant,
        template_code='ROOM_RESERVATION_CONFIRMED',
        context=context,
        related_object=reservation
    )


@receiver(post_save, sender=RoomCheckIn)
def handle_checkin_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[EvaluationSignals] 新签到记录: 签到ID={instance.id}, 用户={instance.user.id}')

        if instance.check_out_time is None:
            _handle_checkin(instance)
        else:
            _handle_checkout(instance)


def _handle_checkin(check_in):
    logger.info(f'[EvaluationSignals] 处理用户签到: 签到ID={check_in.id}')

    reservation = check_in.reservation
    if reservation:
        check_in_count = RoomCheckIn.objects.filter(
            reservation=reservation,
            check_out_time__isnull=True
        ).count()

        logger.info(f'[EvaluationSignals] 当前签到人数: {check_in_count}')


def _handle_checkout(check_in):
    logger.info(f'[EvaluationSignals] 处理用户签退: 签到ID={check_in.id}')

    if check_in.check_in_time and check_in.check_out_time:
        duration = check_in.check_out_time - check_in.check_in_time
        duration_minutes = int(duration.total_seconds() / 60)
        logger.info(f'[EvaluationSignals] 用户停留时长: {duration_minutes} 分钟')
