import logging
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.csrf import csrf_protect, csrf_exempt
from django.contrib.auth.decorators import login_required
from django.utils.translation import gettext_lazy as _
from datetime import datetime, timedelta

from .models import Room, Reservation, RoomCheckIn, RoomUsageRecord
from .services import RoomReservationService, CheckInService, QRCodeService, RoomUsageService

logger = logging.getLogger(__name__)


@login_required
@require_GET
def get_available_rooms(request):
    try:
        start_time_str = request.GET.get('start_time')
        end_time_str = request.GET.get('end_time')
        room_type = request.GET.get('room_type')
        capacity = request.GET.get('capacity')
        
        if not start_time_str or not end_time_str:
            return JsonResponse({
                'success': False,
                'message': _('请提供开始时间和结束时间')
            }, status=400)
        
        start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
        end_time = datetime.fromisoformat(end_time_str.replace('Z', '+00:00'))
        
        capacity_int = int(capacity) if capacity else None
        
        available_rooms = RoomReservationService.get_available_rooms(
            start_time=start_time,
            end_time=end_time,
            room_type=room_type,
            capacity=capacity_int
        )
        
        data = []
        for room in available_rooms:
            data.append({
                'id': room.id,
                'room_code': room.room_code,
                'room_name': room.room_name,
                'category_id': room.category.id,
                'category_name': room.category.name,
                'category_type': room.category.room_type,
                'floor': room.floor,
                'location': room.location,
                'capacity': room.capacity,
                'equipment': room.equipment,
                'has_camera': room.has_camera,
                'has_recording': room.has_recording,
                'status': room.status,
            })
        
        return JsonResponse({
            'success': True,
            'data': data,
            'count': len(data),
        })
        
    except Exception as e:
        logger.error(f'[EvaluationViews] 查询可用场地失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def create_reservation(request):
    try:
        room_id = request.POST.get('room_id')
        start_time_str = request.POST.get('start_time')
        end_time_str = request.POST.get('end_time')
        purpose = request.POST.get('purpose')
        
        if not all([room_id, start_time_str, end_time_str, purpose]):
            return JsonResponse({
                'success': False,
                'message': _('缺少必要参数')
            }, status=400)
        
        try:
            room = Room.objects.get(id=room_id, is_active=True)
        except Room.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('场地不存在或已停用')
            }, status=404)
        
        start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
        end_time = datetime.fromisoformat(end_time_str.replace('Z', '+00:00'))
        
        data = {
            'room': room,
            'start_time': start_time,
            'end_time': end_time,
            'purpose': purpose,
            'contact_person': request.POST.get('contact_person', request.user.username),
            'contact_phone': request.POST.get('contact_phone', getattr(request.user, 'phone', '')),
            'participant_count': int(request.POST.get('participant_count', 1)),
        }
        
        section_id = request.POST.get('section_id')
        if section_id:
            from apps.projects.models import Section
            try:
                data['section'] = Section.objects.get(id=section_id)
            except Section.DoesNotExist:
                pass
        
        reservation = RoomReservationService.create_reservation(data, request.user)
        
        return JsonResponse({
            'success': True,
            'message': _('预约草稿已创建'),
            'data': {
                'reservation_id': reservation.id,
                'reservation_no': reservation.reservation_no,
                'status': reservation.status,
            }
        })
        
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f'[EvaluationViews] 创建预约失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def submit_reservation(request, reservation_id):
    try:
        try:
            reservation = Reservation.objects.get(
                id=reservation_id,
                applicant=request.user
            )
        except Reservation.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('预约不存在')
            }, status=404)
        
        reservation = RoomReservationService.submit_reservation(reservation)
        
        return JsonResponse({
            'success': True,
            'message': _('预约已提交，等待确认') if reservation.status == Reservation.STATUS_PENDING else _('预约已确认'),
            'data': {
                'reservation_id': reservation.id,
                'reservation_no': reservation.reservation_no,
                'status': reservation.status,
                'status_display': reservation.get_status_display(),
            }
        })
        
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f'[EvaluationViews] 提交预约失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_my_reservations(request):
    status = request.GET.get('status')
    include_past = request.GET.get('include_past', 'false').lower() == 'true'
    
    reservations = RoomReservationService.get_user_reservations(
        user=request.user,
        status=status,
        include_past=include_past
    )
    
    data = []
    for res in reservations:
        qr_content = None
        if res.status in [Reservation.STATUS_CONFIRMED, Reservation.STATUS_IN_USE]:
            qr_content, _ = QRCodeService.generate_reservation_qr(res)
        
        data.append({
            'id': res.id,
            'reservation_no': res.reservation_no,
            'room_id': res.room.id,
            'room_code': res.room.room_code,
            'room_name': res.room.room_name,
            'purpose': res.purpose,
            'start_time': res.start_time.isoformat(),
            'end_time': res.end_time.isoformat(),
            'actual_start_time': res.actual_start_time.isoformat() if res.actual_start_time else None,
            'actual_end_time': res.actual_end_time.isoformat() if res.actual_end_time else None,
            'actual_duration': res.actual_duration,
            'status': res.status,
            'status_display': res.get_status_display(),
            'participant_count': res.participant_count,
            'qr_code': qr_content,
            'created_at': res.created_at.isoformat(),
        })
    
    return JsonResponse({
        'success': True,
        'data': data,
        'count': len(data),
    })


@csrf_exempt
@require_POST
def checkin_by_qr(request):
    try:
        qr_code = request.POST.get('qr_code')
        ip_address = request.META.get('REMOTE_ADDR')
        device_info = request.POST.get('device_info', '')
        
        if not qr_code:
            return JsonResponse({
                'success': False,
                'message': _('缺少二维码内容')
            }, status=400)
        
        if request.user.is_authenticated:
            user = request.user
        else:
            return JsonResponse({
                'success': False,
                'message': _('请先登录')
            }, status=401)
        
        success, reservation, message = CheckInService.check_in_by_qr(
            qr_code_content=qr_code,
            user=user,
            device_info=device_info,
            ip_address=ip_address
        )
        
        if success:
            return JsonResponse({
                'success': True,
                'message': message,
                'data': {
                    'reservation_id': reservation.id,
                    'room_name': reservation.room.room_name,
                    'start_time': reservation.start_time.isoformat(),
                    'end_time': reservation.end_time.isoformat(),
                    'checkin_time': datetime.now().isoformat(),
                }
            })
        else:
            return JsonResponse({
                'success': False,
                'message': message,
            }, status=400)
            
    except Exception as e:
        logger.error(f'[EvaluationViews] 扫码签到失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def manual_checkin(request, reservation_id):
    try:
        try:
            reservation = Reservation.objects.get(id=reservation_id)
        except Reservation.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('预约不存在')
            }, status=404)
        
        user_id = request.POST.get('user_id')
        if not user_id:
            return JsonResponse({
                'success': False,
                'message': _('请指定签到用户')
            }, status=400)
        
        from apps.core.models import User
        try:
            checkin_user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('用户不存在')
            }, status=404)
        
        device_info = request.POST.get('device_info', '')
        
        success, check_in = CheckInService.manual_check_in(
            reservation=reservation,
            user=checkin_user,
            operator=request.user,
            device_info=device_info
        )
        
        if success:
            return JsonResponse({
                'success': True,
                'message': _('手工签到成功'),
                'data': {
                    'checkin_id': check_in.id,
                    'user_name': checkin_user.username,
                    'checkin_time': check_in.check_in_time.isoformat(),
                }
            })
        else:
            return JsonResponse({
                'success': False,
                'message': check_in if isinstance(check_in, str) else _('签到失败'),
            }, status=400)
            
    except Exception as e:
        logger.error(f'[EvaluationViews] 手工签到失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def checkout(request, reservation_id):
    try:
        try:
            reservation = Reservation.objects.get(id=reservation_id)
        except Reservation.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('预约不存在')
            }, status=404)
        
        ip_address = request.META.get('REMOTE_ADDR')
        device_info = request.POST.get('device_info', '')
        
        success, message = CheckInService.check_out(
            reservation=reservation,
            user=request.user,
            device_info=device_info,
            ip_address=ip_address
        )
        
        if success:
            return JsonResponse({
                'success': True,
                'message': message,
                'data': {
                    'reservation_id': reservation.id,
                    'actual_start_time': reservation.actual_start_time.isoformat() if reservation.actual_start_time else None,
                    'actual_end_time': reservation.actual_end_time.isoformat() if reservation.actual_end_time else None,
                    'actual_duration': reservation.actual_duration,
                }
            })
        else:
            return JsonResponse({
                'success': False,
                'message': message,
            }, status=400)
            
    except Exception as e:
        logger.error(f'[EvaluationViews] 签退失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_room_current_usage(request, room_id):
    try:
        room = Room.objects.get(id=room_id)
    except Room.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': _('场地不存在')
        }, status=404)
    
    usage_info = RoomUsageService.get_current_usage(room)
    
    data = {
        'room_id': room.id,
        'room_code': room.room_code,
        'room_name': room.room_name,
        'is_occupied': usage_info['is_occupied'],
    }
    
    if usage_info['is_occupied']:
        reservation = usage_info['reservation']
        data.update({
            'reservation_id': reservation.id,
            'reservation_no': reservation.reservation_no,
            'purpose': reservation.purpose,
            'applicant': reservation.applicant.username,
            'check_in_count': usage_info['check_in_count'],
            'checked_in_users': [
                {
                    'id': u.user.id,
                    'username': u.user.username,
                    'check_in_time': u.check_in_time.isoformat(),
                } for u in usage_info['checked_in_users']
            ],
        })
    else:
        next_reservation = usage_info.get('next_reservation')
        if next_reservation:
            data['next_reservation'] = {
                'id': next_reservation.id,
                'reservation_no': next_reservation.reservation_no,
                'purpose': next_reservation.purpose,
                'start_time': next_reservation.start_time.isoformat(),
            }
    
    return JsonResponse({
        'success': True,
        'data': data,
    })


@login_required
@require_GET
def get_checkin_history(request, reservation_id):
    try:
        check_ins = RoomCheckIn.objects.filter(
            reservation_id=reservation_id
        ).select_related('user').order_by('check_in_time')
        
        data = []
        for check_in in check_ins:
            data.append({
                'id': check_in.id,
                'user_id': check_in.user.id,
                'username': check_in.user.username,
                'check_in_type': check_in.check_in_type,
                'check_in_type_display': check_in.get_check_in_type_display(),
                'check_in_time': check_in.check_in_time.isoformat(),
                'check_out_time': check_in.check_out_time.isoformat() if check_in.check_out_time else None,
                'is_valid': check_in.is_valid,
            })
        
        return JsonResponse({
            'success': True,
            'data': data,
            'count': len(data),
        })
        
    except Exception as e:
        logger.error(f'[EvaluationViews] 获取签到记录失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_reservation_qr(request, reservation_id):
    try:
        reservation = Reservation.objects.get(
            id=reservation_id,
            applicant=request.user
        )
    except Reservation.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': _('预约不存在')
        }, status=404)
    
    if reservation.status not in [Reservation.STATUS_CONFIRMED, Reservation.STATUS_IN_USE]:
        return JsonResponse({
            'success': False,
            'message': _('预约状态不正确，无法生成二维码')
        }, status=400)
    
    qr_content, expire_at = QRCodeService.generate_reservation_qr(reservation)
    
    return JsonResponse({
        'success': True,
        'data': {
            'reservation_id': reservation.id,
            'reservation_no': reservation.reservation_no,
            'qr_code': qr_content,
            'expire_at': expire_at.isoformat(),
        }
    })
