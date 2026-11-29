from django.urls import path
from . import views

urlpatterns = [
    path('auth/login/', views.login, name='login'),
    path('auth/me/', views.get_current_user, name='get_current_user'),

    path('posts/my-posts/', views.get_my_posts, name='get_my_posts'),
    path('posts/<int:id>/', views.post_detail_view, name='post_detail'),
    path('posts/', views.posts_view, name='posts'),
]
