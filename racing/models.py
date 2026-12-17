import random
import string

from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


def generate_room_code(length=6):
    chars = string.ascii_uppercase + string.digits
    while True:
        code = ''.join(random.choices(chars, k=length))
        if not RaceRoom.objects.filter(code=code).exists():
            return code


class Car(models.Model):
    BODY_STYLES = [
        ('sport', 'Sport Coupe'),
        ('muscle', 'Muscle GT'),
        ('hyper', 'Hypercar'),
        ('cyber', 'Cyber Prototype'),
    ]

    name = models.CharField(max_length=60)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    body_style = models.CharField(max_length=20, choices=BODY_STYLES, default='sport')
    primary_color = models.CharField(max_length=20, default='#00f3ff')
    accent_color = models.CharField(max_length=20, default='#ff007f')
    top_speed = models.PositiveIntegerField(default=75, help_text='1-100 rating')
    acceleration = models.PositiveIntegerField(default=70, help_text='1-100 rating')
    handling = models.PositiveIntegerField(default=75, help_text='1-100 rating')
    price = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['price', 'name']

    def __str__(self):
        return f'{self.name} ({self.price} coins)'


class Track(models.Model):
    THEME_CHOICES = [
        ('neon_city', 'Neon Metropolis'),
        ('midnight_highway', 'Midnight Highway'),
        ('desert_canyon', 'Desert Canyon'),
        ('cyber_circuit', 'Cyber Circuit'),
        ('arctic_aurora', 'Arctic Aurora'),
    ]
    DIFFICULTY_CHOICES = [
        ('easy', 'Easy'),
        ('medium', 'Medium'),
        ('hard', 'Hard'),
    ]

    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    theme = models.CharField(max_length=30, choices=THEME_CHOICES, default='neon_city')
    difficulty = models.CharField(max_length=20, choices=DIFFICULTY_CHOICES, default='medium')
    distance_goal = models.PositiveIntegerField(default=3000, help_text='Finish line distance in meters')
    road_color = models.CharField(max_length=20, default='#1a1d2e')
    accent_color = models.CharField(max_length=20, default='#00f3ff')
    obstacle_density = models.FloatField(default=1.0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.name} ({self.get_difficulty_display()})'


class PlayerProfile(models.Model):
    AVATAR_PRESETS = [
        ('neon_racer', 'Cyber Helmet'),
        ('turbo_skull', 'Turbo Skull'),
        ('apex_crown', 'Apex Crown'),
        ('hyper_bolt', 'Hyper Bolt'),
        ('drift_mask', 'Drift Oni'),
        ('nitro_flame', 'Nitro Flame'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    avatar_preset = models.CharField(max_length=40, choices=AVATAR_PRESETS, default='neon_racer')
    bio = models.CharField(max_length=200, blank=True)
    coins = models.PositiveIntegerField(default=250)
    total_score = models.PositiveIntegerField(default=0)
    total_wins = models.PositiveIntegerField(default=0)
    races_played = models.PositiveIntegerField(default=0)
    best_score = models.PositiveIntegerField(default=0)
    selected_car = models.ForeignKey(Car, on_delete=models.SET_NULL, null=True, blank=True, related_name='selected_by')
    selected_color = models.CharField(max_length=20, default='#00f3ff')
    unlocked_cars = models.ManyToManyField(Car, blank=True, related_name='unlocked_by')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.user.username} Profile'

    @property
    def avatar_url(self):
        if self.avatar:
            return self.avatar.url
        preset = self.avatar_preset or 'neon_racer'
        return f'/static/avatars/{preset}.svg'

    @property
    def rank_title(self):
        if self.total_score >= 25000:
            return 'Neon Legend'
        if self.total_score >= 12000:
            return 'Apex Elite'
        if self.total_score >= 4000:
            return 'Street Pro'
        return 'Rookie'

    @property
    def win_rate(self):
        if self.races_played == 0:
            return 0
        return round((self.total_wins / self.races_played) * 100)

    def ensure_starter_car(self):
        starter_cars = Car.objects.filter(price=0, is_active=True)
        for car in starter_cars:
            self.unlocked_cars.add(car)
        if not self.selected_car:
            first_car = starter_cars.first() or Car.objects.filter(is_active=True).first()
            if first_car:
                self.selected_car = first_car
                self.selected_color = first_car.primary_color
                self.save(update_fields=['selected_car', 'selected_color'])


class RaceRoom(models.Model):
    STATUS_CHOICES = [
        ('waiting', 'Waiting'),
        ('countdown', 'Countdown'),
        ('racing', 'Racing'),
        ('finished', 'Finished'),
    ]

    code = models.CharField(max_length=8, unique=True, default=generate_room_code)
    name = models.CharField(max_length=60)
    host = models.ForeignKey(User, on_delete=models.CASCADE, related_name='hosted_rooms')
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name='rooms')
    max_players = models.PositiveIntegerField(default=4)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='waiting')
    is_private = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} [{self.code}]'


class RoomParticipant(models.Model):
    room = models.ForeignKey(RaceRoom, on_delete=models.CASCADE, related_name='participants')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='room_participations')
    car = models.ForeignKey(Car, on_delete=models.SET_NULL, null=True, blank=True)
    car_color = models.CharField(max_length=20, default='#00f3ff')
    is_ready = models.BooleanField(default=False)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('room', 'user')
        ordering = ['joined_at']

    def __str__(self):
        return f'{self.user.username} in {self.room.code}'


class RaceRecord(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='race_records')
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name='race_records')
    car = models.ForeignKey(Car, on_delete=models.SET_NULL, null=True, blank=True)
    room = models.ForeignKey(RaceRoom, on_delete=models.SET_NULL, null=True, blank=True)
    is_multiplayer = models.BooleanField(default=False)
    score = models.PositiveIntegerField(default=0)
    distance = models.PositiveIntegerField(default=0)
    duration_seconds = models.FloatField(default=0.0)
    top_speed = models.PositiveIntegerField(default=0)
    position = models.PositiveIntegerField(default=1)
    total_players = models.PositiveIntegerField(default=1)
    won = models.BooleanField(default=False)
    coins_earned = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} - {self.track.name} ({self.score} pts)'


class CarUpgrade(models.Model):
    MAX_LEVEL = 5

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='car_upgrades')
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name='upgrades')
    engine_level = models.PositiveIntegerField(default=1)
    turbo_level = models.PositiveIntegerField(default=1)
    handling_level = models.PositiveIntegerField(default=1)
    nitro_level = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = ('user', 'car')

    def __str__(self):
        return f'{self.user.username} - {self.car.name} Upgrades'

    def upgrade_cost(self, current_level):
        return current_level * 120


class Friendship(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
    ]

    from_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_friend_requests')
    to_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_friend_requests')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('from_user', 'to_user')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.from_user.username} -> {self.to_user.username} ({self.status})'


class Achievement(models.Model):
    CONDITION_CHOICES = [
        ('races', 'Races Completed'),
        ('wins', 'Total Wins'),
        ('score', 'Single Race Score'),
        ('speed', 'Top Speed (km/h)'),
        ('cars', 'Cars Unlocked'),
        ('multiplayer_win', 'Multiplayer Win'),
    ]

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200)
    icon = models.CharField(max_length=10, default='🏆')
    reward_coins = models.PositiveIntegerField(default=100)
    condition_type = models.CharField(max_length=30, choices=CONDITION_CHOICES)
    threshold = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f'{self.icon} {self.name}'


class PlayerAchievement(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='achievements')
    achievement = models.ForeignKey(Achievement, on_delete=models.CASCADE)
    unlocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'achievement')
        ordering = ['-unlocked_at']

    def __str__(self):
        return f'{self.user.username} - {self.achievement.name}'


class Tournament(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name='tournaments')
    prize_coins = models.PositiveIntegerField(default=1000)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-starts_at']

    def __str__(self):
        return self.name


class TournamentEntry(models.Model):
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='entries')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tournament_entries')
    best_score = models.PositiveIntegerField(default=0)
    races_completed = models.PositiveIntegerField(default=0)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('tournament', 'user')
        ordering = ['-best_score', 'joined_at']

    def __str__(self):
        return f'{self.user.username} in {self.tournament.name}'


@receiver(post_save, sender=User)
def create_player_profile(sender, instance, created, **kwargs):
    if created:
        profile = PlayerProfile.objects.create(user=instance)
        profile.ensure_starter_car()
