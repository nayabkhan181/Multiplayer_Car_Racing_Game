import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.db.models import Count, Max, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    AdminCarForm,
    AdminTrackForm,
    CreateRoomForm,
    JoinRoomForm,
    LoginForm,
    ProfileUpdateForm,
    RegisterForm,
)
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


def _get_profile(user):
    profile, _ = PlayerProfile.objects.get_or_create(user=user)
    profile.ensure_starter_car()
    return profile


def _get_car_stats(user, car):
    if not car:
        return {'topSpeed': 75, 'acceleration': 75, 'handling': 80, 'nitroLevel': 1, 'upgrade': None}
    upgrade, _ = CarUpgrade.objects.get_or_create(user=user, car=car)
    return {
        'topSpeed': min(125, car.top_speed + (upgrade.engine_level - 1) * 6),
        'acceleration': min(125, car.acceleration + (upgrade.turbo_level - 1) * 6),
        'handling': min(125, car.handling + (upgrade.handling_level - 1) * 6),
        'nitroLevel': upgrade.nitro_level,
        'upgrade': upgrade,
    }


def _evaluate_achievements(user, profile, score=0, top_speed=0, is_multiplayer=False, won=False):
    unlocked_ids = set(PlayerAchievement.objects.filter(user=user).values_list('achievement_id', flat=True))
    newly_unlocked = []
    for ach in Achievement.objects.exclude(id__in=unlocked_ids):
        met = False
        if ach.condition_type == 'races' and profile.races_played >= ach.threshold:
            met = True
        elif ach.condition_type == 'wins' and profile.total_wins >= ach.threshold:
            met = True
        elif ach.condition_type == 'score' and score >= ach.threshold:
            met = True
        elif ach.condition_type == 'speed' and top_speed >= ach.threshold:
            met = True
        elif ach.condition_type == 'cars' and profile.unlocked_cars.count() >= ach.threshold:
            met = True
        elif ach.condition_type == 'multiplayer_win' and is_multiplayer and won:
            met = True

        if met:
            PlayerAchievement.objects.get_or_create(user=user, achievement=ach)
            profile.coins += ach.reward_coins
            newly_unlocked.append({'name': ach.name, 'icon': ach.icon, 'reward_coins': ach.reward_coins})

    if newly_unlocked:
        profile.save(update_fields=['coins'])
    return newly_unlocked


@login_required
def home(request):
    profile = _get_profile(request.user)
    global_rank = PlayerProfile.objects.filter(total_score__gt=profile.total_score).count() + 1
    top_players = PlayerProfile.objects.select_related('user', 'selected_car').order_by('-total_score')[:5]
    recent_history = RaceRecord.objects.filter(user=request.user).select_related('track', 'car')[:5]
    tracks = Track.objects.filter(is_active=True)[:5]
    open_rooms = RaceRoom.objects.filter(status='waiting', is_private=False).select_related('host', 'track')[:4]
    recent_achievements = PlayerAchievement.objects.filter(user=request.user).select_related('achievement')[:4]
    active_tournaments = Tournament.objects.filter(is_active=True, ends_at__gte=timezone.now()).select_related('track')[:3]
    pending_requests = Friendship.objects.filter(to_user=request.user, status='pending').count()
    car_stats = _get_car_stats(request.user, profile.selected_car)
    join_form = JoinRoomForm()
    return render(request, 'racing/home.html', {
        'profile': profile,
        'global_rank': global_rank,
        'top_players': top_players,
        'recent_history': recent_history,
        'tracks': tracks,
        'open_rooms': open_rooms,
        'recent_achievements': recent_achievements,
        'active_tournaments': active_tournaments,
        'pending_requests': pending_requests,
        'car_stats': car_stats,
        'join_form': join_form,
    })


def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            _get_profile(user)
            messages.success(request, f'Account created for {user.username}! Please log in to start racing.')
            return redirect('login')
    else:
        form = RegisterForm()
    return render(request, 'racing/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            _get_profile(user)
            login(request, user)
            request.session['show_preloader'] = True
            next_url = request.GET.get('next') or reverse('home')
            request.session['post_preloader_next'] = next_url
            return redirect('preloader')
    else:
        form = LoginForm()
    return render(request, 'racing/login.html', {'form': form})


@login_required
def preloader_view(request):
    show_preloader = request.session.pop('show_preloader', False)
    next_url = request.session.pop('post_preloader_next', reverse('home'))
    if not show_preloader:
        return redirect(next_url)
    return render(request, 'racing/preloader.html', {'next_url': next_url})


def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('login')


@login_required
def profile_view(request):
    profile = _get_profile(request.user)
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            updated = form.save(commit=False)
            if not request.FILES.get('avatar') and request.POST.get('avatar_mode') == 'preset':
                updated.avatar = None
            updated.save()
            email = form.cleaned_data.get('email')
            if email is not None:
                request.user.email = email
                request.user.save(update_fields=['email'])
            messages.success(request, 'Profile and avatar updated successfully.')
            return redirect('profile')
    else:
        form = ProfileUpdateForm(instance=profile, user=request.user)

    global_rank = PlayerProfile.objects.filter(total_score__gt=profile.total_score).count() + 1
    achievements = PlayerAchievement.objects.filter(user=request.user).select_related('achievement')
    race_history = RaceRecord.objects.filter(user=request.user).select_related('track', 'car')[:25]
    return render(request, 'racing/profile.html', {
        'profile': profile,
        'global_rank': global_rank,
        'achievements': achievements,
        'avatar_presets': PlayerProfile.AVATAR_PRESETS,
        'form': form,
        'race_history': race_history,
    })


@login_required
def garage_view(request):
    profile = _get_profile(request.user)
    cars = Car.objects.filter(is_active=True)
    unlocked_ids = set(profile.unlocked_cars.values_list('id', flat=True))
    palette = ['#00f3ff', '#ff007f', '#39ff14', '#ff5e00', '#a855f7', '#ffd000', '#ffffff', '#ff2a2a']

    car_entries = []
    for car in cars:
        stats = _get_car_stats(request.user, car) if car.id in unlocked_ids else None
        car_entries.append({'car': car, 'stats': stats})

    return render(request, 'racing/garage.html', {
        'profile': profile,
        'car_entries': car_entries,
        'unlocked_ids': unlocked_ids,
        'palette': palette,
    })


@login_required
@require_POST
def upgrade_car_view(request, car_id):
    profile = _get_profile(request.user)
    car = get_object_or_404(Car, id=car_id, is_active=True)
    if not profile.unlocked_cars.filter(id=car.id).exists():
        messages.error(request, 'Unlock this car before upgrading it.')
        return redirect('garage')

    stat = request.POST.get('stat')
    field_map = {
        'engine': 'engine_level',
        'turbo': 'turbo_level',
        'handling': 'handling_level',
        'nitro': 'nitro_level',
    }
    field_name = field_map.get(stat)
    if not field_name:
        messages.error(request, 'Invalid upgrade type.')
        return redirect('garage')

    upgrade, _ = CarUpgrade.objects.get_or_create(user=request.user, car=car)
    current_level = getattr(upgrade, field_name)
    if current_level >= CarUpgrade.MAX_LEVEL:
        messages.info(request, f'{car.name} {stat.title()} is already at max level!')
        return redirect('garage')

    cost = upgrade.upgrade_cost(current_level)
    if profile.coins < cost:
        messages.error(request, f'Not enough coins! Need {cost} coins to upgrade {stat.title()}.')
        return redirect('garage')

    profile.coins -= cost
    profile.save(update_fields=['coins'])
    setattr(upgrade, field_name, current_level + 1)
    upgrade.save(update_fields=[field_name])
    messages.success(request, f'Upgraded {car.name} {stat.title()} to Level {current_level + 1}!')
    return redirect('garage')


@login_required
@require_POST
def unlock_car_view(request, car_id):
    profile = _get_profile(request.user)
    car = get_object_or_404(Car, id=car_id, is_active=True)
    if profile.unlocked_cars.filter(id=car.id).exists():
        messages.info(request, f'{car.name} is already unlocked.')
    elif profile.coins < car.price:
        messages.error(request, f'Not enough coins to unlock {car.name}. Need {car.price} coins.')
    else:
        profile.coins -= car.price
        profile.unlocked_cars.add(car)
        profile.selected_car = car
        profile.selected_color = car.primary_color
        profile.save(update_fields=['coins', 'selected_car', 'selected_color'])
        _evaluate_achievements(request.user, profile)
        messages.success(request, f'Unlocked and equipped {car.name}!')
    return redirect('garage')


@login_required
@require_POST
def select_car_view(request, car_id):
    profile = _get_profile(request.user)
    car = get_object_or_404(Car, id=car_id, is_active=True)
    if not profile.unlocked_cars.filter(id=car.id).exists():
        messages.error(request, 'You must unlock this car first.')
        return redirect('garage')
    color = request.POST.get('color') or car.primary_color
    profile.selected_car = car
    profile.selected_color = color
    profile.save(update_fields=['selected_car', 'selected_color'])
    messages.success(request, f'Selected {car.name}!')
    return redirect('garage')


@login_required
def solo_play_view(request):
    profile = _get_profile(request.user)
    tracks = Track.objects.filter(is_active=True)
    track_slug = request.GET.get('track')
    difficulty = request.GET.get('difficulty', 'medium')
    if difficulty not in ('easy', 'medium', 'hard', 'insane'):
        difficulty = 'medium'
    tournament_slug = request.GET.get('tournament') or None

    selected_track = tracks.filter(slug=track_slug).first() if track_slug else tracks.first()
    if not selected_track:
        messages.error(request, 'No active tracks available.')
        return redirect('home')

    car = profile.selected_car or Car.objects.filter(is_active=True).first()
    stats = _get_car_stats(request.user, car)
    game_config = {
        'mode': 'solo',
        'difficulty': difficulty,
        'tournamentSlug': tournament_slug,
        'roomCode': None,
        'username': request.user.username,
        'userId': request.user.id,
        'track': {
            'id': selected_track.id,
            'name': selected_track.name,
            'slug': selected_track.slug,
            'theme': selected_track.theme,
            'difficulty': selected_track.difficulty,
            'distanceGoal': selected_track.distance_goal,
            'roadColor': selected_track.road_color,
            'accentColor': selected_track.accent_color,
            'obstacleDensity': selected_track.obstacle_density,
        },
        'car': {
            'id': car.id if car else 0,
            'name': car.name if car else 'Viper Neon S1',
            'bodyStyle': car.body_style if car else 'sport',
            'color': profile.selected_color or (car.primary_color if car else '#00f3ff'),
            'accentColor': car.accent_color if car else '#ff007f',
            'topSpeed': stats['topSpeed'],
            'acceleration': stats['acceleration'],
            'handling': stats['handling'],
            'nitroLevel': stats['nitroLevel'],
        },
        'submitUrl': '/api/race/submit/',
    }
    return render(request, 'racing/solo_race.html', {
        'profile': profile,
        'tracks': tracks,
        'selected_track': selected_track,
        'difficulty': difficulty,
        'tournament_slug': tournament_slug,
        'car': car,
        'game_config_json': json.dumps(game_config),
    })


@login_required
def lobby_list_view(request):
    _get_profile(request.user)
    open_rooms = (
        RaceRoom.objects.filter(status='waiting', is_private=False)
        .select_related('host', 'track')
        .annotate(player_count=Count('participants'))
    )
    my_rooms = (
        RaceRoom.objects.filter(Q(host=request.user) | Q(participants__user=request.user))
        .distinct()
        .select_related('host', 'track')
        .annotate(player_count=Count('participants'))[:8]
    )
    create_form = CreateRoomForm()
    join_form = JoinRoomForm()
    return render(request, 'racing/lobby.html', {
        'open_rooms': open_rooms,
        'my_rooms': my_rooms,
        'create_form': create_form,
        'join_form': join_form,
    })


@login_required
def create_room_view(request):
    profile = _get_profile(request.user)
    if request.method == 'POST':
        form = CreateRoomForm(request.POST)
        if form.is_valid():
            room = form.save(commit=False)
            room.host = request.user
            room.save()
            RoomParticipant.objects.create(
                room=room,
                user=request.user,
                car=profile.selected_car,
                car_color=profile.selected_color,
                is_ready=True,
            )
            messages.success(request, f'Room "{room.name}" created! Share code: {room.code}')
            return redirect('room_detail', code=room.code)
    else:
        form = CreateRoomForm()
    return render(request, 'racing/create_room.html', {'form': form})


@login_required
def join_room_view(request):
    if request.method == 'POST':
        form = JoinRoomForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data['code']
            room = RaceRoom.objects.filter(code=code).first()
            if not room:
                messages.error(request, f'Room with code "{code}" was not found.')
                return redirect('lobby')
            return redirect('room_detail', code=room.code)
    return redirect('lobby')


@login_required
def room_detail_view(request, code):
    profile = _get_profile(request.user)
    room = get_object_or_404(RaceRoom.objects.select_related('host', 'track'), code=code.upper())

    participant = RoomParticipant.objects.filter(room=room, user=request.user).first()
    if not participant:
        if room.participants.count() >= room.max_players:
            messages.error(request, 'This room is already full.')
            return redirect('lobby')
        if room.status != 'waiting':
            messages.error(request, 'This race has already started or finished.')
            return redirect('lobby')
        participant = RoomParticipant.objects.create(
            room=room,
            user=request.user,
            car=profile.selected_car,
            car_color=profile.selected_color,
            is_ready=False,
        )
    else:
        if room.status == 'waiting':
            participant.car = profile.selected_car
            participant.car_color = profile.selected_color
            participant.save(update_fields=['car', 'car_color'])

    car = profile.selected_car or Car.objects.filter(is_active=True).first()
    stats = _get_car_stats(request.user, car)
    game_config = {
        'mode': 'multiplayer',
        'roomCode': room.code,
        'isHost': room.host_id == request.user.id,
        'username': request.user.username,
        'userId': request.user.id,
        'track': {
            'id': room.track.id,
            'name': room.track.name,
            'slug': room.track.slug,
            'theme': room.track.theme,
            'difficulty': room.track.difficulty,
            'distanceGoal': room.track.distance_goal,
            'roadColor': room.track.road_color,
            'accentColor': room.track.accent_color,
            'obstacleDensity': room.track.obstacle_density,
        },
        'car': {
            'id': car.id if car else 0,
            'name': car.name if car else 'Viper Neon S1',
            'bodyStyle': car.body_style if car else 'sport',
            'color': profile.selected_color or (car.primary_color if car else '#00f3ff'),
            'accentColor': car.accent_color if car else '#ff007f',
            'topSpeed': stats['topSpeed'],
            'acceleration': stats['acceleration'],
            'handling': stats['handling'],
            'nitroLevel': stats['nitroLevel'],
        },
        'submitUrl': '/api/race/submit/',
    }
    return render(request, 'racing/room_detail.html', {
        'room': room,
        'profile': profile,
        'is_host': room.host_id == request.user.id,
        'game_config_json': json.dumps(game_config),
    })


@login_required
@require_POST
def api_submit_race_result(request):
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON payload'}, status=400)

    profile = _get_profile(request.user)
    track = get_object_or_404(Track, id=data.get('track_id'))
    car = Car.objects.filter(id=data.get('car_id')).first() or profile.selected_car
    room_code = data.get('room_code')
    room = RaceRoom.objects.filter(code=room_code).first() if room_code else None

    score = max(0, int(data.get('score', 0)))
    distance = max(0, int(data.get('distance', 0)))
    duration_seconds = max(0.0, float(data.get('duration_seconds', 0.0)))
    top_speed = max(0, int(data.get('top_speed', 0)))
    position = max(1, int(data.get('position', 1)))
    total_players = max(1, int(data.get('total_players', 1)))
    is_multiplayer = bool(data.get('is_multiplayer', False))
    won = bool(data.get('won', position == 1 and distance >= track.distance_goal))

    coins_earned = max(20, score // 40)
    if won:
        coins_earned += 100 if is_multiplayer else 50

    RaceRecord.objects.create(
        user=request.user,
        track=track,
        car=car,
        room=room,
        is_multiplayer=is_multiplayer,
        score=score,
        distance=distance,
        duration_seconds=round(duration_seconds, 2),
        top_speed=top_speed,
        position=position,
        total_players=total_players,
        won=won,
        coins_earned=coins_earned,
    )

    profile.coins += coins_earned
    profile.total_score += score
    profile.races_played += 1
    if won:
        profile.total_wins += 1
    if score > profile.best_score:
        profile.best_score = score
    profile.save()

    tournament_slug = data.get('tournament_slug')
    if tournament_slug:
        tournament = Tournament.objects.filter(slug=tournament_slug, is_active=True).first()
        if tournament:
            entry, _ = TournamentEntry.objects.get_or_create(tournament=tournament, user=request.user)
            entry.races_completed += 1
            if score > entry.best_score:
                entry.best_score = score
            entry.save()

    new_achievements = _evaluate_achievements(
        request.user,
        profile,
        score=score,
        top_speed=top_speed,
        is_multiplayer=is_multiplayer,
        won=won,
    )

    return JsonResponse({
        'status': 'ok',
        'coins_earned': coins_earned,
        'total_coins': profile.coins,
        'total_score': profile.total_score,
        'best_score': profile.best_score,
        'total_wins': profile.total_wins,
        'new_achievements': new_achievements,
    })


@login_required
def leaderboard_view(request):
    global_leaders = (
        PlayerProfile.objects.select_related('user', 'selected_car')
        .order_by('-total_score', '-total_wins')[:25]
    )
    week_ago = timezone.now() - timedelta(days=7)
    weekly_leaders = list(
        RaceRecord.objects.filter(created_at__gte=week_ago)
        .values('user__username')
        .annotate(
            weekly_score=Sum('score'),
            weekly_wins=Count('id', filter=Q(won=True)),
            races=Count('id'),
            top_score=Max('score'),
        )
        .order_by('-weekly_score', '-weekly_wins')[:25]
    )
    usernames = [w['user__username'] for w in weekly_leaders]
    avatar_map = {
        p.user.username: p.avatar_url
        for p in PlayerProfile.objects.filter(user__username__in=usernames).select_related('user')
    }
    for w in weekly_leaders:
        w['avatar_url'] = avatar_map.get(w['user__username'], '/static/avatars/neon_racer.svg')
    return render(request, 'racing/leaderboard.html', {
        'global_leaders': global_leaders,
        'weekly_leaders': weekly_leaders,
    })


def _is_staff(user):
    return user.is_authenticated and user.is_staff


@user_passes_test(_is_staff)
def admin_dashboard_view(request):
    car_form = AdminCarForm()
    track_form = AdminTrackForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_car':
            car_form = AdminCarForm(request.POST)
            if car_form.is_valid():
                car_form.save()
                messages.success(request, 'New car added successfully.')
                return redirect('admin_dashboard')
        elif action == 'add_track':
            track_form = AdminTrackForm(request.POST)
            if track_form.is_valid():
                track_form.save()
                messages.success(request, 'New track added successfully.')
                return redirect('admin_dashboard')
        elif action == 'toggle_car':
            car = get_object_or_404(Car, id=request.POST.get('car_id'))
            car.is_active = not car.is_active
            car.save(update_fields=['is_active'])
            messages.info(request, f'{car.name} active status set to {car.is_active}.')
            return redirect('admin_dashboard')
        elif action == 'toggle_track':
            track = get_object_or_404(Track, id=request.POST.get('track_id'))
            track.is_active = not track.is_active
            track.save(update_fields=['is_active'])
            messages.info(request, f'{track.name} active status set to {track.is_active}.')
            return redirect('admin_dashboard')
        elif action == 'toggle_user':
            target_user = get_object_or_404(User, id=request.POST.get('user_id'))
            if target_user != request.user:
                target_user.is_active = not target_user.is_active
                target_user.save(update_fields=['is_active'])
                messages.info(request, f'User {target_user.username} active status set to {target_user.is_active}.')
            return redirect('admin_dashboard')

    stats = {
        'total_users': User.objects.count(),
        'total_races': RaceRecord.objects.count(),
        'active_rooms': RaceRoom.objects.filter(status__in=['waiting', 'countdown', 'racing']).count(),
        'total_cars': Car.objects.count(),
        'total_tracks': Track.objects.count(),
    }
    users = User.objects.select_related('profile').order_by('-date_joined')[:20]
    cars = Car.objects.all()
    tracks = Track.objects.all()
    recent_races = RaceRecord.objects.select_related('user', 'track', 'car')[:20]

    return render(request, 'racing/admin_dashboard.html', {
        'stats': stats,
        'users': users,
        'cars': cars,
        'tracks': tracks,
        'recent_races': recent_races,
        'car_form': car_form,
        'track_form': track_form,
    })


@login_required
def friends_view(request):
    _get_profile(request.user)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'send_request':
            target_username = (request.POST.get('username') or '').strip()
            target = User.objects.filter(username__iexact=target_username).exclude(id=request.user.id).first()
            if not target:
                messages.error(request, f'Racer "{target_username}" not found.')
            else:
                exists = Friendship.objects.filter(
                    Q(from_user=request.user, to_user=target) | Q(from_user=target, to_user=request.user)
                ).first()
                if exists:
                    messages.info(request, f'You are already connected or have a pending request with {target.username}.')
                else:
                    Friendship.objects.create(from_user=request.user, to_user=target, status='pending')
                    messages.success(request, f'Friend request sent to {target.username}!')
            return redirect('friends')

        elif action == 'accept_request':
            fr = get_object_or_404(Friendship, id=request.POST.get('request_id'), to_user=request.user, status='pending')
            fr.status = 'accepted'
            fr.save(update_fields=['status'])
            messages.success(request, f'You and {fr.from_user.username} are now racing friends!')
            return redirect('friends')

        elif action == 'decline_request':
            fr = get_object_or_404(Friendship, id=request.POST.get('request_id'), to_user=request.user, status='pending')
            fr.delete()
            messages.info(request, 'Friend request declined.')
            return redirect('friends')

        elif action == 'remove_friend':
            fr = get_object_or_404(
                Friendship,
                Q(from_user=request.user) | Q(to_user=request.user),
                id=request.POST.get('request_id'),
                status='accepted',
            )
            fr.delete()
            messages.info(request, 'Friend removed.')
            return redirect('friends')

    accepted = Friendship.objects.filter(
        Q(from_user=request.user) | Q(to_user=request.user),
        status='accepted',
    ).select_related('from_user__profile', 'to_user__profile')

    friends_list = []
    for f in accepted:
        other = f.to_user if f.from_user_id == request.user.id else f.from_user
        friends_list.append({'friendship_id': f.id, 'user': other, 'profile': _get_profile(other)})

    incoming = Friendship.objects.filter(to_user=request.user, status='pending').select_related('from_user')
    outgoing = Friendship.objects.filter(from_user=request.user, status='pending').select_related('to_user')

    query = (request.GET.get('q') or '').strip()
    search_results = []
    if query:
        search_results = User.objects.filter(username__icontains=query).exclude(id=request.user.id)[:10]

    return render(request, 'racing/friends.html', {
        'friends_list': friends_list,
        'incoming': incoming,
        'outgoing': outgoing,
        'query': query,
        'search_results': search_results,
    })


@login_required
def tournaments_view(request):
    _get_profile(request.user)
    now = timezone.now()
    tournaments = Tournament.objects.filter(is_active=True, ends_at__gte=now).select_related('track')
    tournament_cards = []
    for t in tournaments:
        entries = t.entries.select_related('user').order_by('-best_score', 'joined_at')[:10]
        joined = t.entries.filter(user=request.user).exists()
        tournament_cards.append({
            'tournament': t,
            'entries': entries,
            'joined': joined,
            'participant_count': t.entries.count(),
        })
    return render(request, 'racing/tournaments.html', {'tournament_cards': tournament_cards})


@login_required
@require_POST
def join_tournament_view(request, slug):
    _get_profile(request.user)
    tournament = get_object_or_404(Tournament, slug=slug, is_active=True)
    _, created = TournamentEntry.objects.get_or_create(tournament=tournament, user=request.user)
    if created:
        messages.success(request, f'Entered {tournament.name}! Race on {tournament.track.name} to post your score.')
    else:
        messages.info(request, f'You are already entered in {tournament.name}.')
    return redirect('tournaments')


@login_required
def achievements_view(request):
    profile = _get_profile(request.user)
    unlocked_map = {
        pa.achievement_id: pa.unlocked_at
        for pa in PlayerAchievement.objects.filter(user=request.user)
    }
    all_achievements = Achievement.objects.all()
    items = []
    for ach in all_achievements:
        items.append({
            'achievement': ach,
            'unlocked': ach.id in unlocked_map,
            'unlocked_at': unlocked_map.get(ach.id),
        })
    return render(request, 'racing/achievements.html', {
        'profile': profile,
        'items': items,
        'unlocked_count': len(unlocked_map),
        'total_count': all_achievements.count(),
    })
