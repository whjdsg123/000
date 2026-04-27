from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('apps.core.urls')),
    path('api/projects/', include('apps.projects.urls')),
    path('api/bidding/', include('apps.bidding.urls')),
    path('api/deposit/', include('apps.deposit.urls')),
    path('api/performance/', include('apps.performance.urls')),
    path('api/evaluation/', include('apps.evaluation.urls')),
    path('api/notifications/', include('apps.notification.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
