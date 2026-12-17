from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('launching/', views.preloader_view, name='preloader'),
    path('logout/', views.logout_view, name='logout'),

    # Password Reset Flow
    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(template_name='racing/password_reset.html'),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(template_name='racing/password_reset_done.html'),
        name='password_reset_done',
    ),
    path(
        'reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(template_name='racing/password_reset_confirm.html'),
        name='password_reset_confirm',
    ),
    path(
        'reset/done/',
        auth_views.PasswordResetCompleteView.as_view(template_name='racing/password_reset_complete.html'),
        name='password_reset_complete',
    ),

    path('profile/', views.profile_view, name='profile'),
    path('garage/', views.garage_view, name='garage'),
    path('garage/unlock/<int:car_id>/', views.unlock_car_view, name='unlock_car'),
    path('garage/select/<int:car_id>/', views.select_car_view, name='select_car'),
    path('garage/upgrade/<int:car_id>/', views.upgrade_car_view, name='upgrade_car'),
    path('play/', views.solo_play_view, name='solo_play'),
    path('lobby/', views.lobby_list_view, name='lobby'),
    path('rooms/create/', views.create_room_view, name='create_room'),
    path('rooms/join/', views.join_room_view, name='join_room'),
    path('rooms/<str:code>/', views.room_detail_view, name='room_detail'),
    path('api/race/submit/', views.api_submit_race_result, name='api_submit_race'),
    path('leaderboard/', views.leaderboard_view, name='leaderboard'),
    path('friends/', views.friends_view, name='friends'),
    path('tournaments/', views.tournaments_view, name='tournaments'),
    path('tournaments/join/<slug:slug>/', views.join_tournament_view, name='join_tournament'),
    path('achievements/', views.achievements_view, name='achievements'),
    path('dashboard/', views.admin_dashboard_view, name='admin_dashboard'),
]
