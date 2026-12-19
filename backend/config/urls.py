from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('identity.interfaces.urls')),
    path('api/', include('conversations.interfaces.urls')),
    path('api/', include('workspace.interfaces.urls')),
    path('api/', include('catalog.interfaces.urls')),
]
