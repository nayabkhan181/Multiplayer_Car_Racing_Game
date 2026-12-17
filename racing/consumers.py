import json
import random

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from .models import RaceRoom, RoomParticipant


class RaceConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_code = self.scope['url_route']['kwargs']['room_code'].upper()
        self.group_name = f'race_{self.room_code}'
        self.user = self.scope.get('user')

        if not self.user or not self.user.is_authenticated:
            await self.close(code=4001)
            return

        room_exists = await self._room_exists()
        if not room_exists:
            await self.close(code=4004)
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        lobby_state = await self._get_lobby_state()
        await self.channel_layer.group_send(
            self.group_name,
            {
                'type': 'broadcast_event',
                'payload': {
                    'type': 'lobby_state',
                    **lobby_state,
                },
            },
        )

    async def disconnect(self, close_code):
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        msg_type = data.get('type')

        if msg_type == 'toggle_ready':
            await self._toggle_ready()
            lobby_state = await self._get_lobby_state()
            await self.channel_layer.group_send(
                self.group_name,
                {'type': 'broadcast_event', 'payload': {'type': 'lobby_state', **lobby_state}},
            )

        elif msg_type == 'start_race':
            started = await self._start_race_if_host()
            if started:
                lobby_state = await self._get_lobby_state()
                seed = random.randint(1000, 999999)
                await self.channel_layer.group_send(
                    self.group_name,
                    {
                        'type': 'broadcast_event',
                        'payload': {
                            'type': 'race_start',
                            'seed': seed,
                            'participants': lobby_state['participants'],
                        },
                    },
                )

        elif msg_type == 'reset_room':
            reset = await self._reset_room_if_host()
            if reset:
                lobby_state = await self._get_lobby_state()
                await self.channel_layer.group_send(
                    self.group_name,
                    {'type': 'broadcast_event', 'payload': {'type': 'room_reset', **lobby_state}},
                )

        elif msg_type == 'player_update':
            await self.channel_layer.group_send(
                self.group_name,
                {
                    'type': 'broadcast_event',
                    'payload': {
                        'type': 'opponent_update',
                        'username': self.user.username,
                        'x': data.get('x', 0.5),
                        'distance': data.get('distance', 0),
                        'speed': data.get('speed', 0),
                        'score': data.get('score', 0),
                        'finished': bool(data.get('finished', False)),
                        'finishTime': data.get('finishTime'),
                        'crashed': bool(data.get('crashed', False)),
                    },
                },
            )

        elif msg_type == 'chat_message':
            text = str(data.get('message', '')).strip()[:200]
            if text:
                await self.channel_layer.group_send(
                    self.group_name,
                    {
                        'type': 'broadcast_event',
                        'payload': {
                            'type': 'chat_message',
                            'username': self.user.username,
                            'message': text,
                        },
                    },
                )

    async def broadcast_event(self, event):
        await self.send(text_data=json.dumps(event['payload']))

    @database_sync_to_async
    def _room_exists(self):
        return RaceRoom.objects.filter(code=self.room_code).exists()

    @database_sync_to_async
    def _get_lobby_state(self):
        room = RaceRoom.objects.select_related('host', 'track').get(code=self.room_code)
        participants = []
        for p in room.participants.select_related('user', 'car').all():
            participants.append({
                'username': p.user.username,
                'isHost': p.user_id == room.host_id,
                'isReady': p.is_ready,
                'carName': p.car.name if p.car else 'Viper Neon S1',
                'carColor': p.car_color,
                'bodyStyle': p.car.body_style if p.car else 'sport',
            })
        return {
            'roomStatus': room.status,
            'hostUsername': room.host.username,
            'participants': participants,
        }

    @database_sync_to_async
    def _toggle_ready(self):
        room = RaceRoom.objects.get(code=self.room_code)
        participant = RoomParticipant.objects.filter(room=room, user=self.user).first()
        if participant and room.status == 'waiting':
            participant.is_ready = not participant.is_ready
            participant.save(update_fields=['is_ready'])

    @database_sync_to_async
    def _start_race_if_host(self):
        room = RaceRoom.objects.get(code=self.room_code)
        if room.host_id == self.user.id and room.status in ('waiting', 'finished'):
            room.status = 'racing'
            room.save(update_fields=['status'])
            return True
        return False

    @database_sync_to_async
    def _reset_room_if_host(self):
        room = RaceRoom.objects.get(code=self.room_code)
        if room.host_id == self.user.id:
            room.status = 'waiting'
            room.save(update_fields=['status'])
            room.participants.exclude(user=room.host).update(is_ready=False)
            return True
        return False
