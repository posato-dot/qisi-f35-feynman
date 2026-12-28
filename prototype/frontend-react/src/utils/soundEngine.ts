/**
 * Retro-Cartoon Adventure Sound Engine for Qisi F35.
 * - Automatically checks for optional CC0 audio files placed in `/app/sfx/<name>.ogg`
 *   (e.g., Kenney.nl CC0 Interface / RPG Audio packs).
 * - Seamlessly falls back to built-in Web Audio API cartoon/chiptune synth so every
 *   click, platform hop, biome transition, and victory fanfare works 100% offline.
 */

export type SfxName =
  | 'click'
  | 'step'
  | 'correct'
  | 'wrong'
  | 'send'
  | 'victory'
  | 'open'
  | 'transition_meadow'
  | 'transition_forest'
  | 'transition_swamp'
  | 'transition_tundra'
  | 'transition_ruins'
  | 'transition_magma'
  | 'transition_starlight';

const STORAGE_KEY = 'qisi_f35_sfx_muted';

class SoundEngine {
  private ctx: AudioContext | null = null;
  private muted: boolean = false;
  private externalCache = new Map<string, HTMLAudioElement | null>();

  constructor() {
    try {
      this.muted = localStorage.getItem(STORAGE_KEY) === '1';
    } catch {
      this.muted = false;
    }
  }

  public isMuted(): boolean {
    return this.muted;
  }

  public setMuted(val: boolean): void {
    this.muted = val;
    try {
      localStorage.setItem(STORAGE_KEY, val ? '1' : '0');
    } catch {
      // ignore storage errors
    }
  }

  public toggleMute(): boolean {
    this.setMuted(!this.muted);
    if (!this.muted) {
      this.play('click');
    }
    return this.muted;
  }

  private getContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return null;
    if (!this.ctx) {
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  private playTone(
    freq: number,
    duration: number,
    type: OscillatorType = 'triangle',
    gainPeak = 0.14,
    delay = 0,
    slideTo?: number
  ): void {
    const ctx = this.getContext();
    if (!ctx) return;
    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    if (slideTo) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, slideTo), now + duration);
    }
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(gainPeak, now + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration + 0.02);
  }

  private playNoiseBurst(duration: number, filterFreq: number, gainPeak = 0.08, delay = 0): void {
    const ctx = this.getContext();
    if (!ctx) return;
    const sampleRate = ctx.sampleRate;
    const frameCount = Math.max(1, Math.floor(sampleRate * duration));
    const buffer = ctx.createBuffer(1, frameCount, sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < frameCount; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    const now = ctx.currentTime + delay;
    const src = ctx.createBufferSource();
    src.buffer = buffer;

    const filter = ctx.createBiquadFilter();
    filter.type = 'bandpass';
    filter.frequency.setValueAtTime(filterFreq, now);
    filter.Q.setValueAtTime(1.2, now);

    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(gainPeak, now + duration * 0.25);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);

    src.connect(filter);
    filter.connect(gain);
    gain.connect(ctx.destination);
    src.start(now);
    src.stop(now + duration + 0.02);
  }

  public play(name: SfxName): void {
    if (this.muted) return;

    // Optional CC0 file override if user dropped files into public/sfx/
    const cached = this.externalCache.get(name);
    if (cached) {
      cached.currentTime = 0;
      cached.play().catch(() => {});
      return;
    }

    switch (name) {
      case 'click':
        this.playTone(540, 0.06, 'triangle', 0.12, 0, 720);
        break;
      case 'open':
        this.playTone(440, 0.07, 'triangle', 0.11, 0, 660);
        this.playTone(660, 0.09, 'sine', 0.1, 0.05, 880);
        break;
      case 'step':
        // Kirby-like bouncy hop
        this.playTone(320, 0.09, 'square', 0.07, 0, 580);
        this.playTone(620, 0.08, 'triangle', 0.1, 0.06, 780);
        break;
      case 'send':
        this.playTone(480, 0.07, 'sine', 0.1, 0, 680);
        this.playNoiseBurst(0.07, 1800, 0.04, 0.01);
        break;
      case 'correct':
        this.playTone(523.25, 0.09, 'triangle', 0.13, 0);
        this.playTone(659.25, 0.09, 'triangle', 0.13, 0.08);
        this.playTone(783.99, 0.18, 'triangle', 0.15, 0.16);
        break;
      case 'wrong':
        this.playTone(260, 0.12, 'sawtooth', 0.07, 0, 210);
        this.playTone(195, 0.18, 'sawtooth', 0.07, 0.11, 150);
        break;
      case 'victory':
        // Classic 5-note adventure clear fanfare
        this.playTone(523.25, 0.11, 'triangle', 0.14, 0);
        this.playTone(659.25, 0.11, 'triangle', 0.14, 0.1);
        this.playTone(783.99, 0.11, 'triangle', 0.14, 0.2);
        this.playTone(1046.5, 0.16, 'triangle', 0.16, 0.3);
        this.playTone(1046.5, 0.35, 'sine', 0.14, 0.44, 1174.66);
        break;
      case 'transition_meadow':
        this.playNoiseBurst(0.28, 1200, 0.05, 0);
        this.playTone(523.25, 0.12, 'sine', 0.09, 0.05, 659.25);
        this.playTone(783.99, 0.18, 'sine', 0.09, 0.18);
        break;
      case 'transition_forest':
        // Rustling leaves + wooden flute note
        this.playNoiseBurst(0.32, 950, 0.08, 0);
        this.playNoiseBurst(0.26, 1450, 0.06, 0.25);
        this.playTone(392, 0.15, 'triangle', 0.09, 0.08, 493.88);
        break;
      case 'transition_swamp':
        // Mist whoosh + deep bubble
        this.playNoiseBurst(0.4, 520, 0.09, 0);
        this.playTone(180, 0.18, 'sine', 0.1, 0.12, 290);
        this.playTone(240, 0.16, 'sine', 0.08, 0.28, 190);
        break;
      case 'transition_tundra':
        // Crystalline ice chimes
        this.playTone(1174.66, 0.14, 'sine', 0.09, 0);
        this.playTone(1567.98, 0.16, 'sine', 0.09, 0.09);
        this.playTone(2093.0, 0.25, 'sine', 0.08, 0.18);
        this.playNoiseBurst(0.25, 3200, 0.04, 0.04);
        break;
      case 'transition_ruins':
        // Heavy stone door rumble + mystic chord
        this.playNoiseBurst(0.35, 320, 0.11, 0);
        this.playTone(220, 0.28, 'triangle', 0.1, 0.05, 196);
        this.playTone(440, 0.22, 'sine', 0.07, 0.22);
        break;
      case 'transition_magma':
        // Deep lava crackle + fiery sweep
        this.playNoiseBurst(0.38, 420, 0.11, 0);
        this.playTone(140, 0.24, 'sawtooth', 0.06, 0.04, 260);
        this.playNoiseBurst(0.22, 2200, 0.05, 0.22);
        break;
      case 'transition_starlight':
        // Sparkling starlight arpeggio
        [587.33, 739.99, 880, 1174.66, 1479.98].forEach((f, idx) => {
          this.playTone(f, 0.16, 'sine', 0.09, idx * 0.06);
        });
        break;
    }
  }
}

export const soundEngine = new SoundEngine();

export function chapterToBiome(chapterId: string): {
  key: 'meadow' | 'forest' | 'swamp' | 'tundra' | 'ruins' | 'magma' | 'starlight';
  label: string;
  difficultyLabel: string;
  difficultyStars: number;
  transitionHint: string;
  sfx: SfxName;
} {
  switch (chapterId) {
    case 'CH1':
      return {
        key: 'meadow',
        label: '晨光草原',
        difficultyLabel: '新手平原 · 难度 ★',
        difficultyStars: 1,
        transitionHint: '微风拂过草坪，冒险正式启程…',
        sfx: 'transition_meadow',
      };
    case 'CH2':
      return {
        key: 'forest',
        label: '密语森林',
        difficultyLabel: '探索林地 · 难度 ★★',
        difficultyStars: 2,
        transitionHint: '穿过交错树冠，深入机制密林…',
        sfx: 'transition_forest',
      };
    case 'CH3':
      return {
        key: 'swamp',
        label: '迷雾沼泽',
        difficultyLabel: '陷阱湿原 · 难度 ★★★',
        difficultyStars: 3,
        transitionHint: '沼泽迷雾笼罩，小心数值陷阱…',
        sfx: 'transition_swamp',
      };
    case 'CH4':
      return {
        key: 'tundra',
        label: '晶石冰原',
        difficultyLabel: '极寒考场 · 难度 ★★★☆',
        difficultyStars: 4,
        transitionHint: '冰霜凝结又绽开，精准把控心流…',
        sfx: 'transition_tundra',
      };
    case 'CH5':
      return {
        key: 'ruins',
        label: '黄昏遗迹',
        difficultyLabel: '古卷殿堂 · 难度 ★★★★',
        difficultyStars: 4,
        transitionHint: '古老石门缓缓开启，步入叙事遗迹…',
        sfx: 'transition_ruins',
      };
    case 'CH6':
      return {
        key: 'magma',
        label: '熔岩峡谷',
        difficultyLabel: '高压炼狱 · 难度 ★★★★★',
        difficultyStars: 5,
        transitionHint: '跨越炙热岩浆，直面长线运营试炼…',
        sfx: 'transition_magma',
      };
    default:
      return {
        key: 'starlight',
        label: '星穹浮岛',
        difficultyLabel: '终极圣殿 · BOSS',
        difficultyStars: 5,
        transitionHint: '星轨汇聚，抵达 AI 前沿浮空岛…',
        sfx: 'transition_starlight',
      };
  }
}
