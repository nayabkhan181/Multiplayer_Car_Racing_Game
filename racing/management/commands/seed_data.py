from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from racing.models import Achievement, Car, PlayerProfile, Tournament, Track


class Command(BaseCommand):
    help = 'Seed initial cars and racing tracks for Apex Neon Racing'

    def handle(self, *args, **options):
        cars_data = [
            {
                'name': 'Viper Neon S1',
                'slug': 'viper-neon-s1',
                'description': 'Balanced street-tuned coupe with responsive handling and crisp neon trim.',
                'body_style': 'sport',
                'primary_color': '#00f3ff',
                'accent_color': '#ff007f',
                'top_speed': 72,
                'acceleration': 74,
                'handling': 80,
                'price': 0,
            },
            {
                'name': 'Apex GT-R',
                'slug': 'apex-gt-r',
                'description': 'Track-focused twin-turbo coupe built for high-speed corners.',
                'body_style': 'sport',
                'primary_color': '#39ff14',
                'accent_color': '#00f3ff',
                'top_speed': 80,
                'acceleration': 78,
                'handling': 82,
                'price': 300,
            },
            {
                'name': 'Phantom V8 Muscle',
                'slug': 'phantom-v8-muscle',
                'description': 'Raw supercharged V8 torque with aggressive widebody aerodynamics.',
                'body_style': 'muscle',
                'primary_color': '#ff5e00',
                'accent_color': '#ffd000',
                'top_speed': 86,
                'acceleration': 84,
                'handling': 68,
                'price': 550,
            },
            {
                'name': 'Hyperion X-9',
                'slug': 'hyperion-x-9',
                'description': 'Lightweight carbon-fiber hypercar engineered for maximum straight-line velocity.',
                'body_style': 'hyper',
                'primary_color': '#ff007f',
                'accent_color': '#00f3ff',
                'top_speed': 94,
                'acceleration': 90,
                'handling': 86,
                'price': 900,
            },
            {
                'name': 'Cyberion Prototype',
                'slug': 'cyberion-prototype',
                'description': 'Experimental electric-plasma racer with unmatched acceleration and grip.',
                'body_style': 'cyber',
                'primary_color': '#a855f7',
                'accent_color': '#39ff14',
                'top_speed': 98,
                'acceleration': 96,
                'handling': 94,
                'price': 1500,
            },
        ]

        for data in cars_data:
            car, created = Car.objects.update_or_create(slug=data['slug'], defaults=data)
            status = 'Created' if created else 'Updated'
            self.stdout.write(f'{status} car: {car.name}')

        tracks_data = [
            {
                'name': 'Neon Metropolis',
                'slug': 'neon-metropolis',
                'description': 'High-speed downtown expressway lit by towering holographic billboards.',
                'theme': 'neon_city',
                'difficulty': 'easy',
                'distance_goal': 2500,
                'road_color': '#141829',
                'accent_color': '#00f3ff',
                'obstacle_density': 0.85,
            },
            {
                'name': 'Midnight Highway',
                'slug': 'midnight-highway',
                'description': 'Coastal night highway with fast sweeping lanes and dense traffic hazards.',
                'theme': 'midnight_highway',
                'difficulty': 'medium',
                'distance_goal': 3200,
                'road_color': '#121521',
                'accent_color': '#ff007f',
                'obstacle_density': 1.1,
            },
            {
                'name': 'Redline Canyon',
                'slug': 'redline-canyon',
                'description': 'Sun-baked desert canyon strip with tight barriers and turbo boost pads.',
                'theme': 'desert_canyon',
                'difficulty': 'medium',
                'distance_goal': 3500,
                'road_color': '#23191e',
                'accent_color': '#ff6b00',
                'obstacle_density': 1.15,
            },
            {
                'name': 'Cyber Circuit',
                'slug': 'cyber-circuit',
                'description': 'Elite synthwave proving ground with intense obstacle waves and high rewards.',
                'theme': 'cyber_circuit',
                'difficulty': 'hard',
                'distance_goal': 4200,
                'road_color': '#100e24',
                'accent_color': '#39ff14',
                'obstacle_density': 1.4,
            },
            {
                'name': 'Arctic Aurora Speedway',
                'slug': 'arctic-aurora-speedway',
                'description': 'Sub-zero ice expressway beneath glowing northern lights.',
                'theme': 'arctic_aurora',
                'difficulty': 'hard',
                'distance_goal': 4000,
                'road_color': '#0f1c2e',
                'accent_color': '#38bdf8',
                'obstacle_density': 1.25,
            },
        ]

        for data in tracks_data:
            track, created = Track.objects.update_or_create(slug=data['slug'], defaults=data)
            status = 'Created' if created else 'Updated'
            self.stdout.write(f'{status} track: {track.name}')

        achievements_data = [
            {'slug': 'first-victory', 'name': 'First Victory', 'description': 'Win your first race.', 'icon': '🏆', 'reward_coins': 100, 'condition_type': 'wins', 'threshold': 1},
            {'slug': 'veteran-racer', 'name': 'Veteran Racer', 'description': 'Complete 5 races.', 'icon': '🏁', 'reward_coins': 150, 'condition_type': 'races', 'threshold': 5},
            {'slug': 'speed-demon', 'name': 'Speed Demon', 'description': 'Reach 250 km/h in a race.', 'icon': '⚡', 'reward_coins': 150, 'condition_type': 'speed', 'threshold': 250},
            {'slug': 'high-roller', 'name': 'High Roller', 'description': 'Score 2,500+ points in a single race.', 'icon': '💎', 'reward_coins': 200, 'condition_type': 'score', 'threshold': 2500},
            {'slug': 'garage-collector', 'name': 'Garage Collector', 'description': 'Unlock 2 or more cars.', 'icon': '🚘', 'reward_coins': 180, 'condition_type': 'cars', 'threshold': 2},
            {'slug': 'multiplayer-champ', 'name': 'Multiplayer Champion', 'description': 'Win a real-time multiplayer race.', 'icon': '👑', 'reward_coins': 250, 'condition_type': 'multiplayer_win', 'threshold': 1},
        ]
        for data in achievements_data:
            Achievement.objects.update_or_create(slug=data['slug'], defaults=data)

        now = timezone.now()
        neon_track = Track.objects.filter(slug='neon-metropolis').first()
        cyber_track = Track.objects.filter(slug='cyber-circuit').first()
        if neon_track:
            Tournament.objects.update_or_create(
                slug='neon-grand-prix',
                defaults={
                    'name': 'Neon Grand Prix',
                    'description': 'Open championship on Neon Metropolis. Post your highest score before the timer expires!',
                    'track': neon_track,
                    'prize_coins': 1500,
                    'starts_at': now - timedelta(days=1),
                    'ends_at': now + timedelta(days=14),
                    'is_active': True,
                },
            )
        if cyber_track:
            Tournament.objects.update_or_create(
                slug='cyber-sprint-cup',
                defaults={
                    'name': 'Cyber Sprint Cup',
                    'description': 'High-stakes pro circuit on Cyber Circuit. Only the fastest survive.',
                    'track': cyber_track,
                    'prize_coins': 2500,
                    'starts_at': now - timedelta(days=1),
                    'ends_at': now + timedelta(days=21),
                    'is_active': True,
                },
            )

        for profile in PlayerProfile.objects.all():
            profile.ensure_starter_car()

        self.stdout.write(self.style.SUCCESS('Seed data applied successfully.'))
