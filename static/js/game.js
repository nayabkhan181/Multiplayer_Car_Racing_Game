(function () {
    'use strict';

    class SeededRNG {
        constructor(seed) {
            this.state = (seed || 12345) % 2147483647;
            if (this.state <= 0) this.state += 2147483646;
        }
        next() {
            this.state = (this.state * 16807) % 2147483647;
            return (this.state - 1) / 2147483646;
        }
    }

    function getCookie(name) {
        const value = `; ${document.cookie}`;
        const parts = value.split(`; ${name}=`);
        if (parts.length === 2) return parts.pop().split(';').shift();
        return '';
    }

    class ApexRacingEngine {
        constructor(config, options = {}) {
            this.config = config;
            this.onUpdateStandings = options.onUpdateStandings || (() => {});
            this.onRaceComplete = options.onRaceComplete || (() => {});
            this.sendWsUpdate = options.sendWsUpdate || null;

            this.canvas = document.getElementById('raceCanvas');
            this.ctx = this.canvas.getContext('2d');
            this.W = this.canvas.width;
            this.H = this.canvas.height;

            this.roadLeft = 110;
            this.roadRight = this.W - 110;
            this.roadWidth = this.roadRight - this.roadLeft;
            this.lanes = 4;

            this.audio = window.ApexAudioEngine ? new window.ApexAudioEngine() : null;

            // HUD elements
            this.hudSpeed = document.getElementById('hudSpeed');
            this.hudDistance = document.getElementById('hudDistance');
            this.hudTime = document.getElementById('hudTime');
            this.hudScore = document.getElementById('hudScore');
            this.hudRank = document.getElementById('hudRank');
            this.hudNitro = document.getElementById('hudNitro');
            this.countdownOverlay = document.getElementById('countdownOverlay');
            this.countdownNumber = document.getElementById('countdownNumber');
            this.pauseOverlay = document.getElementById('pauseOverlay');
            this.resultOverlay = document.getElementById('resultOverlay');

            this.keys = {};
            this.touch = { left: false, right: false, up: false, down: false, nitro: false };
            this._bindInputs();

            this.state = 'idle';
            this.opponents = new Map();
            this.aiRacers = [];
            this.particles = [];
            this.rafId = null;
            this.lastTime = 0;
            this.wsSyncTimer = 0;
            this.submitted = false;
        }

        _bindInputs() {
            window.addEventListener('keydown', (e) => {
                this.keys[e.code] = true;
                if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space'].includes(e.code)) {
                    if (this.state === 'racing' || this.state === 'countdown') {
                        e.preventDefault();
                    }
                }
                if (e.code === 'KeyP' || e.code === 'Escape') {
                    if (this.state === 'racing' || this.state === 'paused') {
                        this.togglePause();
                    }
                }
            });
            window.addEventListener('keyup', (e) => {
                this.keys[e.code] = false;
            });

            const bindTouch = (id, prop) => {
                const el = document.getElementById(id);
                if (!el) return;
                const on = (e) => { e.preventDefault(); this.touch[prop] = true; };
                const off = (e) => { e.preventDefault(); this.touch[prop] = false; };
                el.addEventListener('touchstart', on, { passive: false });
                el.addEventListener('touchend', off, { passive: false });
                el.addEventListener('mousedown', on);
                el.addEventListener('mouseup', off);
                el.addEventListener('mouseleave', off);
            };
            bindTouch('btnLeft', 'left');
            bindTouch('btnRight', 'right');
            bindTouch('btnGas', 'up');
            bindTouch('btnBrake', 'down');
            bindTouch('btnNitro', 'nitro');

            const pauseBtn = document.getElementById('pauseBtn');
            if (pauseBtn) pauseBtn.addEventListener('click', () => this.togglePause());
            const resumeBtn = document.getElementById('resumeBtn');
            if (resumeBtn) resumeBtn.addEventListener('click', () => this.togglePause());

            const sfxBtn = document.getElementById('sfxToggleBtn');
            if (sfxBtn && this.audio) {
                sfxBtn.addEventListener('click', () => {
                    const on = this.audio.toggleSfx();
                    sfxBtn.textContent = on ? '🔊 SFX: ON' : '🔇 SFX: OFF';
                });
            }
            const musicBtn = document.getElementById('musicToggleBtn');
            if (musicBtn && this.audio) {
                musicBtn.addEventListener('click', () => {
                    const on = this.audio.toggleMusic();
                    musicBtn.textContent = on ? '🎵 Music: ON' : '🎵 Music: OFF';
                });
            }
        }

        reset(seed = Date.now()) {
            this.rng = new SeededRNG(seed);
            const carStats = this.config.car;
            this.maxSpeed = 240 + (carStats.topSpeed * 1.6);
            this.accelRate = 170 + (carStats.acceleration * 1.8);
            this.steerRate = 230 + (carStats.handling * 1.9);
            this.nitroLevel = carStats.nitroLevel || 1;

            this.player = {
                x: this.W / 2,
                y: this.H - 115,
                width: 42,
                height: 76,
                speed: 0,
                distance: 0,
                score: 0,
                topSpeedReached: 0,
                invulnTimer: 0,
                boostTimer: 0,
                nitroCharge: 100,
                isBoosting: false,
                finished: false,
                finishTime: null,
            };

            this.elapsed = 0;
            this.roadScroll = 0;
            this.shakeTimer = 0;
            this.particles = [];
            this.submitted = false;
            this.obstacles = [];
            this.pickups = [];
            this.aiRacers = [];
            this._generateCourse();
            if (this.config.mode === 'solo') {
                this._spawnAIRacers();
            }

            if (this.pauseOverlay) this.pauseOverlay.classList.add('hidden');
            if (this.resultOverlay) this.resultOverlay.classList.add('hidden');
        }

        _spawnAIRacers() {
            const diffMult = {
                easy: 0.74,
                medium: 0.90,
                hard: 1.04,
                insane: 1.16,
            }[this.config.difficulty || 'medium'] || 0.90;

            const aiTemplates = [
                { username: 'Nova-AI', color: '#ff007f', style: 'hyper', lane: 0, factor: 0.96 },
                { username: 'Blaze-AI', color: '#ff9f1c', style: 'muscle', lane: 1, factor: 0.91 },
                { username: 'Shadow-AI', color: '#a855f7', style: 'cyber', lane: 3, factor: 1.01 },
            ];
            const laneWidth = this.roadWidth / this.lanes;
            aiTemplates.forEach((t, idx) => {
                this.aiRacers.push({
                    username: t.username,
                    x: this.roadLeft + t.lane * laneWidth + laneWidth / 2,
                    targetX: this.roadLeft + t.lane * laneWidth + laneWidth / 2,
                    distance: 0,
                    speed: 0,
                    maxSpeed: this.maxSpeed * diffMult * t.factor,
                    score: 0,
                    carColor: t.color,
                    bodyStyle: t.style,
                    finished: false,
                    finishTime: null,
                    laneTimer: 0.5 + idx * 0.4,
                });
            });
        }

        _generateCourse() {
            const goal = this.config.track.distanceGoal;
            const density = this.config.track.obstacleDensity || 1.0;
            const step = Math.max(95, Math.round(165 / density));
            const laneWidth = this.roadWidth / this.lanes;

            for (let d = 280; d < goal - 140; d += step) {
                const lane = Math.floor(this.rng.next() * this.lanes);
                const x = this.roadLeft + lane * laneWidth + laneWidth / 2;
                const r = this.rng.next();
                if (r < 0.55) {
                    this.obstacles.push({
                        type: 'traffic',
                        x,
                        distance: d,
                        width: 40,
                        height: 72,
                        color: ['#ff3b3b', '#ff9f1c', '#a855f7', '#38bdf8'][Math.floor(this.rng.next() * 4)],
                        speed: 75 + this.rng.next() * 55,
                    });
                } else if (r < 0.82) {
                    this.obstacles.push({
                        type: 'barrier',
                        x,
                        distance: d,
                        width: 56,
                        height: 24,
                        color: '#ff007f',
                        speed: 0,
                    });
                } else {
                    this.obstacles.push({
                        type: 'cone',
                        x,
                        distance: d,
                        width: 26,
                        height: 26,
                        color: '#ff7b00',
                        speed: 0,
                    });
                }

                if (this.rng.next() < 0.48) {
                    const pLane = (lane + 1 + Math.floor(this.rng.next() * (this.lanes - 1))) % this.lanes;
                    const px = this.roadLeft + pLane * laneWidth + laneWidth / 2;
                    this.pickups.push({
                        type: this.rng.next() < 0.38 ? 'boost' : 'coin',
                        x: px,
                        distance: d + step * 0.45,
                        collected: false,
                    });
                }
            }
        }

        startWithCountdown(seed = Date.now()) {
            this.reset(seed);
            this.state = 'countdown';
            if (this.countdownOverlay) this.countdownOverlay.classList.remove('hidden');

            let count = 3;
            this.countdownNumber.textContent = count;
            if (this.audio) this.audio.playCountdown(false);
            this.render();

            const timer = setInterval(() => {
                count -= 1;
                if (count > 0) {
                    this.countdownNumber.textContent = count;
                    if (this.audio) this.audio.playCountdown(false);
                } else if (count === 0) {
                    this.countdownNumber.textContent = 'GO!';
                    if (this.audio) this.audio.playCountdown(true);
                } else {
                    clearInterval(timer);
                    if (this.countdownOverlay) this.countdownOverlay.classList.add('hidden');
                    this.state = 'racing';
                    this.lastTime = performance.now();
                    this._loop(this.lastTime);
                }
            }, 850);
        }

        togglePause() {
            if (this.state === 'racing') {
                this.state = 'paused';
                if (this.audio) this.audio.stopEngine();
                if (this.pauseOverlay) this.pauseOverlay.classList.remove('hidden');
            } else if (this.state === 'paused') {
                this.state = 'racing';
                if (this.pauseOverlay) this.pauseOverlay.classList.add('hidden');
                this.lastTime = performance.now();
                this._loop(this.lastTime);
            }
        }

        updateOpponent(data) {
            if (data.username === this.config.username) return;
            this.opponents.set(data.username, {
                username: data.username,
                x: data.x * this.roadWidth + this.roadLeft,
                distance: data.distance || 0,
                speed: data.speed || 0,
                score: data.score || 0,
                finished: !!data.finished,
                finishTime: data.finishTime || null,
                carColor: data.carColor || '#ff007f',
                bodyStyle: data.bodyStyle || 'sport',
            });
        }

        setParticipants(participants) {
            participants.forEach((p) => {
                if (p.username !== this.config.username && !this.opponents.has(p.username)) {
                    this.opponents.set(p.username, {
                        username: p.username,
                        x: this.W / 2,
                        distance: 0,
                        speed: 0,
                        score: 0,
                        finished: false,
                        finishTime: null,
                        carColor: p.carColor || '#ff007f',
                        bodyStyle: p.bodyStyle || 'sport',
                    });
                }
            });
        }

        _loop(now) {
            if (this.state !== 'racing') return;
            const dt = Math.min(0.05, (now - this.lastTime) / 1000);
            this.lastTime = now;

            this.update(dt);
            this.render();

            if (this.state === 'racing') {
                this.rafId = requestAnimationFrame((t) => this._loop(t));
            }
        }

        update(dt) {
            const p = this.player;
            this.elapsed += dt;

            const up = this.keys['ArrowUp'] || this.keys['KeyW'] || this.touch.up;
            const down = this.keys['ArrowDown'] || this.keys['KeyS'] || this.touch.down;
            const left = this.keys['ArrowLeft'] || this.keys['KeyA'] || this.touch.left;
            const right = this.keys['ArrowRight'] || this.keys['KeyD'] || this.touch.right;
            const nitroInput = this.keys['Space'] || this.keys['ShiftLeft'] || this.keys['ShiftRight'] || this.touch.nitro;

            // Manual Nitro Boost
            const drainRate = Math.max(18, 34 - (this.nitroLevel - 1) * 3.5);
            const rechargeRate = 9 + (this.nitroLevel - 1) * 2.5;
            if (nitroInput && p.nitroCharge > 5 && p.speed > 40) {
                if (!p.isBoosting && this.audio) this.audio.playBoost();
                p.isBoosting = true;
                p.nitroCharge = Math.max(0, p.nitroCharge - drainRate * dt);
            } else {
                p.isBoosting = false;
                p.nitroCharge = Math.min(100, p.nitroCharge + rechargeRate * dt);
            }

            const isBoostActive = p.boostTimer > 0 || p.isBoosting;
            const activeMaxSpeed = isBoostActive ? this.maxSpeed * 1.28 : this.maxSpeed;

            if (up || p.isBoosting) {
                p.speed += this.accelRate * (p.isBoosting ? 1.35 : 1) * dt;
            } else if (down) {
                p.speed -= this.accelRate * 1.6 * dt;
            } else {
                p.speed -= 85 * dt;
            }

            if (p.boostTimer > 0) {
                p.boostTimer -= dt;
                p.speed = Math.max(p.speed, activeMaxSpeed * 0.85);
            }

            p.speed = Math.max(0, Math.min(activeMaxSpeed, p.speed));
            const kmh = Math.round(p.speed * 0.65);
            if (kmh > p.topSpeedReached) p.topSpeedReached = kmh;

            if (this.audio) this.audio.updateEngine(p.speed / this.maxSpeed);

            const steerFactor = Math.min(1, 0.35 + (p.speed / this.maxSpeed) * 0.85);
            if (left) p.x -= this.steerRate * steerFactor * dt;
            if (right) p.x += this.steerRate * steerFactor * dt;

            const halfW = p.width / 2;
            if (p.x - halfW < this.roadLeft) {
                p.x = this.roadLeft + halfW;
                p.speed *= 0.92;
                this._spawnParticles(p.x - halfW, p.y, '#00f3ff', 2);
            } else if (p.x + halfW > this.roadRight) {
                p.x = this.roadRight - halfW;
                p.speed *= 0.92;
                this._spawnParticles(p.x + halfW, p.y, '#00f3ff', 2);
            }

            const metersPerSec = p.speed * 0.28;
            const deltaDist = metersPerSec * dt;
            p.distance += deltaDist;
            p.score += Math.round(deltaDist * 1.5);
            this.roadScroll = (this.roadScroll + p.speed * dt * 1.5) % 80;

            if (p.invulnTimer > 0) p.invulnTimer -= dt;
            if (this.shakeTimer > 0) this.shakeTimer -= dt;

            if (p.speed > 140 && Math.random() < 0.5) {
                this._spawnParticles(
                    p.x + (Math.random() - 0.5) * 14,
                    p.y + p.height / 2,
                    isBoostActive ? '#00f3ff' : '#ff007f',
                    1
                );
            }

            // Update AI Racers
            const goal = this.config.track.distanceGoal;
            const laneWidth = this.roadWidth / this.lanes;
            for (const ai of this.aiRacers) {
                if (ai.finished) continue;
                ai.speed = Math.min(ai.maxSpeed, ai.speed + 240 * dt);
                ai.distance += ai.speed * 0.28 * dt;
                ai.score += Math.round(ai.speed * 0.28 * dt * 1.4);

                ai.laneTimer -= dt;
                if (ai.laneTimer <= 0) {
                    ai.laneTimer = 1.2 + Math.random() * 1.6;
                    const nextLane = Math.floor(Math.random() * this.lanes);
                    ai.targetX = this.roadLeft + nextLane * laneWidth + laneWidth / 2;
                }
                ai.x += (ai.targetX - ai.x) * Math.min(1, 3.2 * dt);

                if (ai.distance >= goal) {
                    ai.distance = goal;
                    ai.finished = true;
                    ai.finishTime = this.elapsed;
                }
            }

            // Obstacles & Collisions
            const pxToMeter = 2.2;
            for (const obs of this.obstacles) {
                if (obs.speed > 0) {
                    obs.distance += obs.speed * 0.28 * dt;
                }
                const relMeters = obs.distance - p.distance;
                const obsY = p.y - relMeters * pxToMeter;
                if (Math.abs(obsY - p.y) < (p.height + obs.height) * 0.42 &&
                    Math.abs(obs.x - p.x) < (p.width + obs.width) * 0.42) {
                    if (p.invulnTimer <= 0) {
                        p.speed *= 0.42;
                        p.invulnTimer = 1.1;
                        this.shakeTimer = 0.35;
                        p.score = Math.max(0, p.score - 40);
                        if (this.audio) this.audio.playCrash();
                        this._spawnParticles(p.x, p.y, '#ff3b3b', 16);
                    }
                }
            }

            // Pickups
            for (const item of this.pickups) {
                if (item.collected) continue;
                const relMeters = item.distance - p.distance;
                const itemY = p.y - relMeters * pxToMeter;
                if (Math.abs(itemY - p.y) < 38 && Math.abs(item.x - p.x) < 34) {
                    item.collected = true;
                    if (item.type === 'boost') {
                        p.boostTimer = 2.2;
                        p.nitroCharge = Math.min(100, p.nitroCharge + 30);
                        p.score += 75;
                        if (this.audio) this.audio.playBoost();
                        this._spawnParticles(p.x, p.y, '#00f3ff', 14);
                    } else {
                        p.score += 120;
                        if (this.audio) this.audio.playCoin();
                        this._spawnParticles(p.x, p.y, '#ffb800', 12);
                    }
                }
            }

            // Particles
            for (let i = this.particles.length - 1; i >= 0; i--) {
                const pt = this.particles[i];
                pt.x += pt.vx * dt;
                pt.y += pt.vy * dt;
                pt.life -= dt;
                if (pt.life <= 0) this.particles.splice(i, 1);
            }

            // Standings & HUD
            const standings = this._computeStandings();
            const myRank = standings.findIndex((s) => s.username === this.config.username) + 1;
            this.onUpdateStandings(standings, myRank);

            if (this.hudSpeed) this.hudSpeed.textContent = `${kmh} km/h`;
            if (this.hudDistance) this.hudDistance.textContent = `${Math.min(goal, Math.round(p.distance))} / ${goal}m`;
            if (this.hudTime) this.hudTime.textContent = `${this.elapsed.toFixed(1)}s`;
            if (this.hudScore) this.hudScore.textContent = p.score;
            if (this.hudRank) this.hudRank.textContent = `${myRank} / ${standings.length}`;
            if (this.hudNitro) this.hudNitro.textContent = `${Math.round(p.nitroCharge)}%`;

            // WebSocket sync
            this.wsSyncTimer += dt;
            if (this.sendWsUpdate && this.wsSyncTimer >= 0.05) {
                this.wsSyncTimer = 0;
                this.sendWsUpdate({
                    type: 'player_update',
                    x: (p.x - this.roadLeft) / this.roadWidth,
                    distance: Math.round(p.distance),
                    speed: kmh,
                    score: p.score,
                    finished: p.distance >= goal,
                    finishTime: p.finishTime,
                });
            }

            if (p.distance >= goal && !p.finished) {
                p.finished = true;
                p.finishTime = this.elapsed;
                p.score += Math.max(0, Math.round(500 - this.elapsed * 4));
                if (this.sendWsUpdate) {
                    this.sendWsUpdate({
                        type: 'player_update',
                        x: (p.x - this.roadLeft) / this.roadWidth,
                        distance: goal,
                        speed: kmh,
                        score: p.score,
                        finished: true,
                        finishTime: p.finishTime,
                    });
                }
                this._finishRace(myRank, standings.length);
            }
        }

        _computeStandings() {
            const list = [{
                username: this.config.username,
                distance: this.player.distance,
                score: this.player.score,
                finished: this.player.finished,
                finishTime: this.player.finishTime,
                isSelf: true,
            }];
            this.opponents.forEach((op) => {
                list.push({
                    username: op.username,
                    distance: op.distance,
                    score: op.score,
                    finished: op.finished,
                    finishTime: op.finishTime,
                    isSelf: false,
                });
            });
            this.aiRacers.forEach((ai) => {
                list.push({
                    username: ai.username,
                    distance: ai.distance,
                    score: ai.score,
                    finished: ai.finished,
                    finishTime: ai.finishTime,
                    isSelf: false,
                });
            });
            list.sort((a, b) => {
                if (a.finished && b.finished) return (a.finishTime || 999) - (b.finishTime || 999);
                if (a.finished) return -1;
                if (b.finished) return 1;
                return b.distance - a.distance;
            });
            return list;
        }

        async _finishRace(position, totalPlayers) {
            this.state = 'finished';
            if (this.rafId) cancelAnimationFrame(this.rafId);
            if (this.audio) {
                this.audio.stopEngine();
                if (position === 1) this.audio.playVictory();
            }

            const won = position === 1;
            const payload = {
                track_id: this.config.track.id,
                car_id: this.config.car.id,
                room_code: this.config.roomCode,
                tournament_slug: this.config.tournamentSlug || null,
                is_multiplayer: this.config.mode === 'multiplayer',
                score: this.player.score,
                distance: Math.min(this.config.track.distanceGoal, Math.round(this.player.distance)),
                duration_seconds: this.elapsed,
                top_speed: this.player.topSpeedReached,
                position,
                total_players: totalPlayers,
                won,
            };

            let rewardData = { coins_earned: 0, new_achievements: [] };
            if (!this.submitted) {
                this.submitted = true;
                try {
                    const res = await fetch(this.config.submitUrl, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-CSRFToken': getCookie('csrftoken'),
                        },
                        body: JSON.stringify(payload),
                    });
                    if (res.ok) rewardData = await res.json();
                } catch (err) {
                    console.error('Failed to submit race score:', err);
                }
            }

            if (this.resultOverlay) {
                this.resultOverlay.classList.remove('hidden');
                const titleEl = document.getElementById('resultTitle');
                const statsEl = document.getElementById('resultStats');
                if (titleEl) {
                    titleEl.textContent = won ? '🏆 VICTORY!' : `FINISHED #${position}`;
                }
                if (statsEl) {
                    const achHtml = (rewardData.new_achievements || []).map(
                        (a) => `<div style="color:var(--neon-lime); font-size:0.9rem; margin-top:0.3rem;">${a.icon} Unlocked: ${a.name} (+${a.reward_coins} 🪙)</div>`
                    ).join('');
                    statsEl.innerHTML = `
                        <p><strong>Position:</strong> #${position} / ${totalPlayers}</p>
                        <p><strong>Score:</strong> ${this.player.score} pts</p>
                        <p><strong>Time:</strong> ${this.elapsed.toFixed(2)}s</p>
                        <p><strong>Top Speed:</strong> ${this.player.topSpeedReached} km/h</p>
                        <p style="color: var(--neon-amber);"><strong>Coins Earned:</strong> +${rewardData.coins_earned || 20} 🪙</p>
                        ${achHtml}
                    `;
                }
            }
            this.onRaceComplete(payload, rewardData);
        }

        _spawnParticles(x, y, color, count) {
            for (let i = 0; i < count; i++) {
                this.particles.push({
                    x,
                    y,
                    vx: (Math.random() - 0.5) * 160,
                    vy: 60 + Math.random() * 140,
                    color,
                    size: 2 + Math.random() * 3,
                    life: 0.25 + Math.random() * 0.3,
                });
            }
        }

        render() {
            const ctx = this.ctx;
            const track = this.config.track;
            ctx.save();

            if (this.shakeTimer > 0) {
                ctx.translate((Math.random() - 0.5) * 10, (Math.random() - 0.5) * 10);
            }

            const themeBg = {
                neon_city: '#080b1a',
                midnight_highway: '#050814',
                desert_canyon: '#1c110d',
                cyber_circuit: '#0a0618',
                arctic_aurora: '#071524',
            }[track.theme] || '#080b1a';

            ctx.fillStyle = themeBg;
            ctx.fillRect(0, 0, this.W, this.H);

            // Roadside scenery
            ctx.fillStyle = track.accentColor || '#00f3ff';
            for (let y = (this.roadScroll * 1.5) % 120 - 120; y < this.H; y += 120) {
                ctx.globalAlpha = 0.25;
                ctx.fillRect(28, y, 52, 40);
                ctx.fillRect(this.W - 80, y, 52, 40);
                ctx.globalAlpha = 0.85;
                ctx.fillRect(92, y + 10, 6, 26);
                ctx.fillRect(this.W - 98, y + 10, 6, 26);
            }
            ctx.globalAlpha = 1;

            // Road Asphalt
            ctx.fillStyle = track.roadColor || '#141829';
            ctx.fillRect(this.roadLeft, 0, this.roadWidth, this.H);

            // Road borders
            ctx.fillStyle = track.accentColor || '#00f3ff';
            ctx.fillRect(this.roadLeft - 5, 0, 5, this.H);
            ctx.fillRect(this.roadRight, 0, 5, this.H);

            // Lane dividers
            const laneWidth = this.roadWidth / this.lanes;
            ctx.fillStyle = 'rgba(255, 255, 255, 0.22)';
            for (let i = 1; i < this.lanes; i++) {
                const lx = this.roadLeft + i * laneWidth;
                for (let y = this.roadScroll - 80; y < this.H; y += 80) {
                    ctx.fillRect(lx - 2, y, 4, 42);
                }
            }

            // Finish Line
            const pxToMeter = 2.2;
            const finishRel = track.distanceGoal - this.player.distance;
            const finishY = this.player.y - finishRel * pxToMeter;
            if (finishY > -60 && finishY < this.H + 60) {
                const sq = 20;
                for (let x = this.roadLeft; x < this.roadRight; x += sq) {
                    for (let row = 0; row < 2; row++) {
                        ctx.fillStyle = ((Math.floor(x / sq) + row) % 2 === 0) ? '#ffffff' : '#111111';
                        ctx.fillRect(x, finishY + row * sq, Math.min(sq, this.roadRight - x), sq);
                    }
                }
            }

            // Pickups
            for (const item of this.pickups) {
                if (item.collected) continue;
                const y = this.player.y - (item.distance - this.player.distance) * pxToMeter;
                if (y < -40 || y > this.H + 40) continue;
                ctx.save();
                ctx.translate(item.x, y);
                if (item.type === 'boost') {
                    ctx.fillStyle = '#00f3ff';
                    ctx.beginPath();
                    ctx.moveTo(0, -14);
                    ctx.lineTo(12, 8);
                    ctx.lineTo(0, 2);
                    ctx.lineTo(-12, 8);
                    ctx.closePath();
                    ctx.fill();
                } else {
                    ctx.fillStyle = '#ffb800';
                    ctx.beginPath();
                    ctx.arc(0, 0, 11, 0, Math.PI * 2);
                    ctx.fill();
                    ctx.fillStyle = '#070913';
                    ctx.font = 'bold 12px Orbitron, sans-serif';
                    ctx.textAlign = 'center';
                    ctx.textBaseline = 'middle';
                    ctx.fillText('$', 0, 1);
                }
                ctx.restore();
            }

            // Obstacles
            for (const obs of this.obstacles) {
                const y = this.player.y - (obs.distance - this.player.distance) * pxToMeter;
                if (y < -90 || y > this.H + 90) continue;
                if (obs.type === 'traffic') {
                    this._drawCar(obs.x, y, obs.width, obs.height, obs.color, '#ffffff', 'sport', false);
                } else if (obs.type === 'barrier') {
                    ctx.fillStyle = obs.color;
                    ctx.fillRect(obs.x - obs.width / 2, y - obs.height / 2, obs.width, obs.height);
                    ctx.fillStyle = '#ffffff';
                    ctx.fillRect(obs.x - obs.width / 2 + 6, y - 3, obs.width - 12, 6);
                } else {
                    ctx.fillStyle = obs.color;
                    ctx.beginPath();
                    ctx.arc(obs.x, y, 12, 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            // AI Racers (Solo Mode)
            for (const ai of this.aiRacers) {
                const y = this.player.y - (ai.distance - this.player.distance) * pxToMeter;
                if (y > -100 && y < this.H + 100) {
                    this._drawCar(ai.x, y, 42, 76, ai.carColor, '#ffffff', ai.bodyStyle, true, ai.username);
                }
            }

            // Opponents (Multiplayer)
            this.opponents.forEach((op) => {
                const y = this.player.y - (op.distance - this.player.distance) * pxToMeter;
                if (y > -100 && y < this.H + 100) {
                    this._drawCar(op.x, y, 42, 76, op.carColor, '#ffffff', op.bodyStyle, true, op.username);
                }
            });

            // Player Car
            if (this.player.invulnTimer <= 0 || Math.floor(this.player.invulnTimer * 12) % 2 === 0) {
                this._drawCar(
                    this.player.x,
                    this.player.y,
                    this.player.width,
                    this.player.height,
                    this.config.car.color,
                    this.config.car.accentColor,
                    this.config.car.bodyStyle,
                    true,
                    this.config.username,
                    this.player.boostTimer > 0 || this.player.isBoosting
                );
            }

            // Particles
            for (const pt of this.particles) {
                ctx.globalAlpha = Math.max(0, pt.life * 2);
                ctx.fillStyle = pt.color;
                ctx.fillRect(pt.x, pt.y, pt.size, pt.size);
            }
            ctx.globalAlpha = 1;
            ctx.restore();
        }

        _drawCar(x, y, w, h, primary, accent, style, hasHeadlights, label = null, boosting = false) {
            const ctx = this.ctx;
            ctx.save();
            ctx.translate(x, y);

            ctx.fillStyle = 'rgba(0,0,0,0.45)';
            ctx.fillRect(-w / 2 + 4, -h / 2 + 6, w, h);

            if (hasHeadlights) {
                const grad = ctx.createLinearGradient(0, -h / 2, 0, -h / 2 - 75);
                grad.addColorStop(0, 'rgba(255,255,230,0.28)');
                grad.addColorStop(1, 'rgba(255,255,230,0)');
                ctx.fillStyle = grad;
                ctx.beginPath();
                ctx.moveTo(-w / 3, -h / 2);
                ctx.lineTo(-w, -h / 2 - 75);
                ctx.lineTo(w, -h / 2 - 75);
                ctx.lineTo(w / 3, -h / 2);
                ctx.closePath();
                ctx.fill();
            }

            ctx.fillStyle = '#09090b';
            ctx.fillRect(-w / 2 - 3, -h / 2 + 10, 5, 16);
            ctx.fillRect(w / 2 - 2, -h / 2 + 10, 5, 16);
            ctx.fillRect(-w / 2 - 3, h / 2 - 24, 5, 16);
            ctx.fillRect(w / 2 - 2, h / 2 - 24, 5, 16);

            ctx.fillStyle = primary;
            ctx.beginPath();
            if (style === 'hyper' || style === 'cyber') {
                ctx.moveTo(0, -h / 2 - 2);
                ctx.lineTo(w / 2, -h / 4);
                ctx.lineTo(w / 2, h / 2 - 4);
                ctx.lineTo(-w / 2, h / 2 - 4);
                ctx.lineTo(-w / 2, -h / 4);
                ctx.closePath();
            } else {
                ctx.roundRect(-w / 2, -h / 2, w, h, style === 'muscle' ? 6 : 12);
            }
            ctx.fill();

            ctx.fillStyle = accent;
            ctx.fillRect(-3, -h / 2 + 4, 6, h - 8);

            ctx.fillStyle = '#0f172a';
            ctx.fillRect(-w / 2 + 6, -h / 4, w - 12, h / 3);

            if (boosting) {
                ctx.fillStyle = '#00f3ff';
                ctx.beginPath();
                ctx.moveTo(-8, h / 2);
                ctx.lineTo(0, h / 2 + 22 + Math.random() * 10);
                ctx.lineTo(8, h / 2);
                ctx.fill();
            }

            if (label) {
                ctx.fillStyle = 'rgba(7, 9, 19, 0.8)';
                ctx.fillRect(-38, -h / 2 - 22, 76, 16);
                ctx.fillStyle = '#f8fafc';
                ctx.font = '600 10px Inter, sans-serif';
                ctx.textAlign = 'center';
                ctx.fillText(label.slice(0, 12), 0, -h / 2 - 10);
            }

            ctx.restore();
        }
    }

    window.ApexRacingEngine = ApexRacingEngine;
})();
