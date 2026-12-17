from django.contrib import admin

from .models import (
    Achievement,
    Car,
    CarUpgrade,
    Friendship,
    PlayerAchievement,
    PlayerProfile,
    RaceRecord,
    RaceRoom,
    RoomParticipant,
    Tournament,
    TournamentEntry,
    Track,
)


@admin.register(Car)
class CarAdmin(admin.ModelAdmin):
    list_display = ('name', 'body_style', 'top_speed', 'acceleration', 'handling', 'price', 'is_active')
    list_filter = ('body_style', 'is_active')
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Track)
class TrackAdmin(admin.ModelAdmin):
    list_display = ('name', 'theme', 'difficulty', 'distance_goal', 'obstacle_density', 'is_active')
    list_filter = ('theme', 'difficulty', 'is_active')
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}


@admin.register(PlayerProfile)
class PlayerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'coins', 'total_score', 'total_wins', 'races_played', 'selected_car')
    search_fields = ('user__username',)


@admin.register(CarUpgrade)
class CarUpgradeAdmin(admin.ModelAdmin):
    list_display = ('user', 'car', 'engine_level', 'turbo_level', 'handling_level', 'nitro_level')


@admin.register(Friendship)
class FriendshipAdmin(admin.ModelAdmin):
    list_display = ('from_user', 'to_user', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = ('icon', 'name', 'condition_type', 'threshold', 'reward_coins')


@admin.register(PlayerAchievement)
class PlayerAchievementAdmin(admin.ModelAdmin):
    list_display = ('user', 'achievement', 'unlocked_at')


@admin.register(Tournament)
class TournamentAdmin(admin.ModelAdmin):
    list_display = ('name', 'track', 'prize_coins', 'starts_at', 'ends_at', 'is_active')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(TournamentEntry)
class TournamentEntryAdmin(admin.ModelAdmin):
    list_display = ('tournament', 'user', 'best_score', 'races_completed')


@admin.register(RaceRoom)
class RaceRoomAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'host', 'track', 'status', 'max_players', 'created_at')
    list_filter = ('status', 'is_private')
    search_fields = ('code', 'name', 'host__username')


@admin.register(RoomParticipant)
class RoomParticipantAdmin(admin.ModelAdmin):
    list_display = ('room', 'user', 'car', 'is_ready', 'joined_at')


@admin.register(RaceRecord)
class RaceRecordAdmin(admin.ModelAdmin):
    list_display = ('user', 'track', 'car', 'score', 'position', 'won', 'is_multiplayer', 'created_at')
    list_filter = ('is_multiplayer', 'won', 'track')
    search_fields = ('user__username',)
