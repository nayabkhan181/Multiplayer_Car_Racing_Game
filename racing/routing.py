from django.urls import re_path

from . import consumers

websocket_urlpatterns = [
    re_path(r'^ws/race/(?P<room_code>[A-Za-z0-9]+)/$', consumers.RaceConsumer.as_asgi()),
]
