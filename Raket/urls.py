"""Root URL configuration for Raket."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('api.urls')),
    path('admin-panel/', include('adminpanel.urls')),
    path('', include('accounts.urls')),
    path('', include('jobs.urls')),
]
