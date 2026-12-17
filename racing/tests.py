import json

from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

import racing.routing
from racing.models import Car, CarUpgrade, Friendship, PlayerAchievement, PlayerProfile, RaceRecord, RaceRoom, Tournament, TournamentEntry, Track


class RacingAppTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')

    def setUp(self):
        self.user = User.objects.create_user(username='racer1', email='r1@example.com', password='Password123!')
        self.staff = User.objects.create_user(username='admin1', email='a1@example.com', password='Password123!', is_staff=True)

    def test_profile_created_with_starter_car_and_coins(self):
        profile = self.user.profile
        self.assertEqual(profile.coins, 250)
        self.assertIsNotNone(profile.selected_car)
        self.assertEqual(profile.selected_car.price, 0)

    def test_unauthenticated_redirects_to_login(self):
        for name in ('home', 'leaderboard', 'solo_play', 'lobby', 'garage', 'profile', 'preloader'):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse('login'), resp['Location'])

    def test_auth_pages_load(self):
        for name in ('login', 'register'):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200)

    def test_register_redirects_to_login_without_auto_login(self):
        resp = self.client.post(reverse('register'), {
            'username': 'newracer',
            'email': 'newracer@example.com',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertRedirects(resp, reverse('login'))
        self.assertTrue(User.objects.filter(username='newracer').exists())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_with_email_shows_preloader_then_dashboard_and_logout_redirects(self):
        resp = self.client.post(reverse('login'), {
            'identifier': 'r1@example.com',
            'password': 'Password123!',
        })
        self.assertRedirects(resp, reverse('preloader'), fetch_redirect_response=False)

        # Preloader renders once after login
        pre_resp = self.client.get(reverse('preloader'))
        self.assertEqual(pre_resp.status_code, 200)
        self.assertContains(pre_resp, 'Preparing Your Race...')

        # Refreshing preloader redirects straight to dashboard
        pre_again = self.client.get(reverse('preloader'))
        self.assertRedirects(pre_again, reverse('home'))

        # Dashboard loads for authenticated user
        dash_resp = self.client.get(reverse('home'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'racer1')

        # Logout redirects to login
        out_resp = self.client.get(reverse('logout'))
        self.assertRedirects(out_resp, reverse('login'))

    def test_garage_unlock_and_select(self):
        self.client.login(username='racer1', password='Password123!')
        expensive_car = Car.objects.filter(price__gt=0).order_by('price').first()

        # Not enough coins initially (250 < 300)
        resp = self.client.post(reverse('unlock_car', args=[expensive_car.id]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(self.user.profile.unlocked_cars.filter(id=expensive_car.id).exists())

        # Give enough coins and unlock
        self.user.profile.coins = 500
        self.user.profile.save()
        resp = self.client.post(reverse('unlock_car', args=[expensive_car.id]))
        self.assertEqual(resp.status_code, 302)
        self.user.profile.refresh_from_db()
        self.assertTrue(self.user.profile.unlocked_cars.filter(id=expensive_car.id).exists())
        # Unlocking a 2nd car also awards the Garage Collector achievement (+180 coins)
        self.assertEqual(self.user.profile.coins, 500 - expensive_car.price + 180)

        # Select with custom color
        resp = self.client.post(reverse('select_car', args=[expensive_car.id]), {'color': '#39ff14'})
        self.assertEqual(resp.status_code, 302)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.selected_color, '#39ff14')

    def test_solo_race_and_submit_result(self):
        self.client.login(username='racer1', password='Password123!')
        resp = self.client.get(reverse('solo_play'))
        self.assertEqual(resp.status_code, 200)

        track = Track.objects.first()
        car = self.user.profile.selected_car
        payload = {
            'track_id': track.id,
            'car_id': car.id,
            'is_multiplayer': False,
            'score': 1200,
            'distance': track.distance_goal,
            'duration_seconds': 35.4,
            'top_speed': 240,
            'position': 1,
            'total_players': 1,
            'won': True,
        }
        res = self.client.post(
            reverse('api_submit_race'),
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['status'], 'ok')
        self.assertGreater(data['coins_earned'], 0)
        self.assertEqual(RaceRecord.objects.filter(user=self.user).count(), 1)

    def test_create_and_join_room(self):
        self.client.login(username='racer1', password='Password123!')
        track = Track.objects.first()
        resp = self.client.post(reverse('create_room'), {
            'name': 'Test Lobby',
            'track': track.id,
            'max_players': 4,
            'is_private': True,
        })
        self.assertEqual(resp.status_code, 302)
        room = RaceRoom.objects.get(name='Test Lobby')
        self.assertEqual(room.host, self.user)

        # Second user joins by code
        User.objects.create_user(username='racer2', password='Password123!')
        self.client.logout()
        self.client.login(username='racer2', password='Password123!')
        resp = self.client.post(reverse('join_room'), {'code': room.code})
        self.assertRedirects(resp, reverse('room_detail', args=[room.code]))
        self.assertEqual(room.participants.count(), 2)

    def test_admin_dashboard_permissions(self):
        self.client.login(username='racer1', password='Password123!')
        resp = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(resp.status_code, 302)

        self.client.login(username='admin1', password='Password123!')
        resp = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(resp.status_code, 200)

    def test_car_upgrade_with_coins(self):
        self.client.login(username='racer1', password='Password123!')
        car = self.user.profile.selected_car
        resp = self.client.post(reverse('upgrade_car', args=[car.id]), {'stat': 'engine'})
        self.assertEqual(resp.status_code, 302)
        upgrade = CarUpgrade.objects.get(user=self.user, car=car)
        self.assertEqual(upgrade.engine_level, 2)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.coins, 250 - 120)

    def test_friends_request_and_accept(self):
        other = User.objects.create_user(username='racer_friend', password='Password123!')
        self.client.login(username='racer1', password='Password123!')
        self.client.post(reverse('friends'), {'action': 'send_request', 'username': 'racer_friend'})
        fr = Friendship.objects.get(from_user=self.user, to_user=other)
        self.assertEqual(fr.status, 'pending')

        self.client.logout()
        self.client.login(username='racer_friend', password='Password123!')
        self.client.post(reverse('friends'), {'action': 'accept_request', 'request_id': fr.id})
        fr.refresh_from_db()
        self.assertEqual(fr.status, 'accepted')

    def test_tournament_join_and_achievement_unlock(self):
        self.client.login(username='racer1', password='Password123!')
        tournament = Tournament.objects.first()
        self.client.post(reverse('join_tournament', args=[tournament.slug]))
        self.assertTrue(TournamentEntry.objects.filter(tournament=tournament, user=self.user).exists())

        car = self.user.profile.selected_car
        res = self.client.post(
            reverse('api_submit_race'),
            data=json.dumps({
                'track_id': tournament.track.id,
                'car_id': car.id,
                'tournament_slug': tournament.slug,
                'score': 2800,
                'distance': tournament.track.distance_goal,
                'duration_seconds': 30.0,
                'top_speed': 265,
                'position': 1,
                'total_players': 4,
                'won': True,
            }),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        entry = TournamentEntry.objects.get(tournament=tournament, user=self.user)
        self.assertEqual(entry.best_score, 2800)
        self.assertGreater(PlayerAchievement.objects.filter(user=self.user).count(), 0)

    def test_password_reset_page_loads(self):
        resp = self.client.get(reverse('password_reset'))
        self.assertEqual(resp.status_code, 200)

    def test_avatar_preset_persists_across_logout_and_login(self):
        self.client.login(username='racer1', password='Password123!')
        resp = self.client.post(reverse('profile'), {
            'avatar_preset': 'turbo_skull',
            'avatar_mode': 'preset',
            'email': 'r1@example.com',
            'bio': 'Neon racer',
        })
        self.assertRedirects(resp, reverse('profile'))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.avatar_preset, 'turbo_skull')
        self.assertEqual(self.user.profile.avatar_url, '/static/avatars/turbo_skull.svg')

        self.client.logout()
        self.client.login(username='racer1', password='Password123!')
        prof_resp = self.client.get(reverse('profile'))
        self.assertContains(prof_resp, '/static/avatars/turbo_skull.svg')
        lb_resp = self.client.get(reverse('leaderboard'))
        self.assertContains(lb_resp, '/static/avatars/turbo_skull.svg')


class MultiplayerWebsocketTests(TransactionTestCase):
    async def test_race_websocket_lobby_and_start(self):
        from asgiref.sync import sync_to_async

        await sync_to_async(call_command)('seed_data')
        host = await sync_to_async(User.objects.create_user)(username='hostuser', password='Password123!')
        track = await sync_to_async(Track.objects.first)()
        room = await sync_to_async(RaceRoom.objects.create)(
            name='WS Room',
            host=host,
            track=track,
            max_players=4,
        )

        app = URLRouter(racing.routing.websocket_urlpatterns)
        communicator = WebsocketCommunicator(app, f'/ws/race/{room.code}/')
        communicator.scope['user'] = host

        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        msg = await communicator.receive_json_from()
        self.assertEqual(msg['type'], 'lobby_state')

        await communicator.send_json_to({'type': 'start_race'})
        start_msg = await communicator.receive_json_from()
        self.assertEqual(start_msg['type'], 'race_start')
        self.assertIn('seed', start_msg)

        await communicator.send_json_to({
            'type': 'player_update',
            'x': 0.5,
            'distance': 150,
            'speed': 180,
            'score': 300,
        })
        update_msg = await communicator.receive_json_from()
        self.assertEqual(update_msg['type'], 'opponent_update')
        self.assertEqual(update_msg['username'], 'hostuser')
        self.assertEqual(update_msg['distance'], 150)

        await communicator.disconnect()
