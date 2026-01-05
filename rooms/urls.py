from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('create/', views.create_room, name='create_room'),
    path('join/', views.join_room, name='join_room'),
    path('room/<str:pin>/host/', views.host_room, name='host_room'),
    path('room/<str:pin>/play/<str:nickname>/', views.participant_room, name='participant_room'),
]