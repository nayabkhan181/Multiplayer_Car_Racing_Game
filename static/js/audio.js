(function () {
    'use strict';

    class ApexAudioEngine {
        constructor() {
            this.ctx = null;
            this.sfxEnabled = true;
            this.musicEnabled = false;
            this.musicTimer = null;
            this.stepIndex = 0;
            this.engineOsc = null;
            this.engineGain = null;
        }

        _ensureCtx() {
            if (!this.ctx) {
                const AudioCtx = window.AudioContext || window.webkitAudioContext;
                if (!AudioCtx) return null;
                this.ctx = new AudioCtx();
            }
            if (this.ctx.state === 'suspended') {
                this.ctx.resume().catch(() => {});
            }
            return this.ctx;
        }

        _tone(freq, duration, type = 'sine', volume = 0.12, slideTo = null) {
            if (!this.sfxEnabled) return;
            const ctx = this._ensureCtx();
            if (!ctx) return;

            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = type;
            osc.frequency.setValueAtTime(freq, ctx.currentTime);
            if (slideTo) {
                osc.frequency.exponentialRampToValueAtTime(slideTo, ctx.currentTime + duration);
            }
            gain.gain.setValueAtTime(volume, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duration);

            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + duration);
        }

        playCountdown(isGo = false) {
            this._tone(isGo ? 880 : 440, isGo ? 0.35 : 0.18, 'triangle', 0.16);
        }

        playCoin() {
            this._tone(987, 0.08, 'sine', 0.12);
            setTimeout(() => this._tone(1318, 0.14, 'sine', 0.12), 65);
        }

        playBoost() {
            this._tone(220, 0.35, 'sawtooth', 0.12, 720);
        }

        playCrash() {
            this._tone(150, 0.28, 'sawtooth', 0.2, 42);
        }

        playVictory() {
            const notes = [523, 659, 784, 1046];
            notes.forEach((n, idx) => {
                setTimeout(() => this._tone(n, 0.22, 'triangle', 0.15), idx * 110);
            });
        }

        updateEngine(speedRatio) {
            if (!this.sfxEnabled || speedRatio <= 0.02) {
                if (this.engineGain && this.ctx) {
                    this.engineGain.gain.setTargetAtTime(0.0001, this.ctx.currentTime, 0.05);
                }
                return;
            }
            const ctx = this._ensureCtx();
            if (!ctx) return;

            if (!this.engineOsc) {
                this.engineOsc = ctx.createOscillator();
                this.engineGain = ctx.createGain();
                this.engineOsc.type = 'sawtooth';
                this.engineGain.gain.value = 0.001;
                this.engineOsc.connect(this.engineGain);
                this.engineGain.connect(ctx.destination);
                this.engineOsc.start();
            }

            const targetFreq = 58 + speedRatio * 125;
            this.engineOsc.frequency.setTargetAtTime(targetFreq, ctx.currentTime, 0.06);
            this.engineGain.gain.setTargetAtTime(0.025 + speedRatio * 0.025, ctx.currentTime, 0.06);
        }

        stopEngine() {
            if (this.engineGain && this.ctx) {
                this.engineGain.gain.setTargetAtTime(0.0001, this.ctx.currentTime, 0.05);
            }
        }

        toggleSfx() {
            this.sfxEnabled = !this.sfxEnabled;
            if (!this.sfxEnabled) this.stopEngine();
            return this.sfxEnabled;
        }

        toggleMusic() {
            this.musicEnabled = !this.musicEnabled;
            if (this.musicEnabled) {
                this._startMusic();
            } else {
                this._stopMusic();
            }
            return this.musicEnabled;
        }

        _startMusic() {
            const ctx = this._ensureCtx();
            if (!ctx || this.musicTimer) return;
            const bassNotes = [110, 110, 130.8, 146.8, 98, 98, 123.5, 130.8];
            const leadNotes = [440, 523.2, 659.2, 523.2, 392, 493.9, 587.3, 659.2];

            this.musicTimer = setInterval(() => {
                if (!this.musicEnabled || !this.ctx) return;
                const b = bassNotes[this.stepIndex % bassNotes.length];
                const l = leadNotes[this.stepIndex % leadNotes.length];
                this._musicNote(b, 0.16, 'triangle', 0.045);
                if (this.stepIndex % 2 === 0) {
                    this._musicNote(l, 0.12, 'sine', 0.03);
                }
                this.stepIndex += 1;
            }, 190);
        }

        _musicNote(freq, dur, type, vol) {
            const ctx = this.ctx;
            if (!ctx) return;
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = type;
            osc.frequency.setValueAtTime(freq, ctx.currentTime);
            gain.gain.setValueAtTime(vol, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + dur);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + dur);
        }

        _stopMusic() {
            if (this.musicTimer) {
                clearInterval(this.musicTimer);
                this.musicTimer = null;
            }
        }
    }

    window.ApexAudioEngine = ApexAudioEngine;
})();
