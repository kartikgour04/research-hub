from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'Research Hub administration'
admin.site.site_title = 'Research Hub admin'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('accounts.urls')),
    path('papers/', include('papers.urls')),
    path('projects/', include('projects.urls')),
    path('', include('insights.urls')),
    path('discover/', include('discovery.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
