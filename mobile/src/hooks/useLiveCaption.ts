/**
 * Real-time classroom caption hook — phone/tablet (ported from the working desktop implementation).
 * Browser mic → downsample to 16k mono Int16 → push to backend as binary WebSocket frames;
 * the backend pushes each transcribed sentence back via WebSocket text messages.
 * Server URL/token come from @/lib/api (same-origin deployments automatically use the current origin).
 */
import { useCallback, useEffect, useRef, useState, createContext, useContext, createElement } from 'react';
import type { ReactNode } from 'react';
import { useAuth } from '@/hooks/useAuth';
import { getServerUrl, getToken, clearToken } from '@/lib/api';
import { getMicGain } from '@/lib/settings';

export { getServerUrl, getToken };

const CID_KEY = 'eeclass_cid';
/** Client identifier: on reconnect the backend uses it to recover the same session (no lost transcription). Stored locally and kept permanently. */
export function getCid(): string {
  if (typeof window === 'undefined') return '';
  let c = localStorage.getItem(CID_KEY);
  if (!c) {
    c = Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem(CID_KEY, c);
  }
  return c;
}

export interface CaptionLine {
  id: number;
  ts: string;
  start: number;
  end: number;
  speaker: string;
  speaker_id: number;
  text: string;
  kind: 'key' | 'define' | null;
  highlight_spans?: { start: number; end: number; text: string; reason: string; category?: string; score?: number }[];
  new_para: boolean;
  aiFixed?: boolean;
  translation?: string;
  translation_status?: 'pending' | 'ready' | 'failed' | 'unavailable' | 'cancelled' | 'not_needed';
  translation_error?: string;
}

export interface SpeakerStat {
  id: number;
  name: string;
  seconds: number;
  utterances: number;
}

export interface LiveStatus {
  elapsed: number;
  level: number;
  backlog: number;
  rtf: number;
  lines: number;
  speakers: SpeakerStat[];
  dir?: string;
  active_provider?: string;
  asr_mode?: string;
  connection_health?: string;
  provider_state?: string | null;
  provider_error?: string;
  fallback_status?: string;
  fallback_notice?: string;
}

export interface AiSummary {
  summary: string;
  key_points: string[];
  formulas?: string[];
  exam_hints?: string[];
  questions?: string[];
  corrections?: string[];
}

export interface StartOptions {
  title?: string | null;
  sensitivity?: 'std' | 'high' | 'max';
  model?: 'auto' | 'whisper' | 'indicconformer' | 'sensevoice' | 'paraformer' | 'stream' | 'aliyun' | 'aliyun_wu' | 'aliyun_multi' | 'deepgram';
  cloudAuthorized?: boolean;
  aiCorrect?: boolean;
  smartSeg?: boolean;
  /** Live translation: source (Transcript) and target (Translation) language codes; off when equal */
  translateFrom?: string;
  recognitionLanguage?: string;
  translateTo?: string;
  subjects?: string[];
  appendSid?: string | null;
}

function softClip(x: number): number {
  const a = Math.abs(x);
  if (a <= 0.7) return x;
  return Math.sign(x) * (0.7 + 0.3 * Math.tanh((a - 0.7) / 0.3));
}

const SENS: Record<string, { threshold: number; exit_threshold: number; min_speech_ms: number }> = {
  std: { threshold: 0.5, exit_threshold: 0.35, min_speech_ms: 250 },
  high: { threshold: 0.35, exit_threshold: 0.22, min_speech_ms: 180 },
  max: { threshold: 0.3, exit_threshold: 0.2, min_speech_ms: 150 },
};

const EMPTY_STATUS: LiveStatus = { elapsed: 0, level: 0, backlog: 0, rtf: 0, lines: 0, speakers: [] };
const TARGET_SR = 16000;

// AudioWorklet capture processor: downsamples to 16k mono Int16 on the realtime audio thread and posts
// ~64ms chunks to the main thread. On iOS/Android this avoids the dropped buffers + latency that ScriptProcessor
// (main-thread, throttled under UI load) suffers from. Built once as a Blob module URL.
let _captureWorkletUrl: string | null = null;
function captureWorkletUrl(): string {
  if (_captureWorkletUrl) return _captureWorkletUrl;
  const code = `
function softClip(x){ const a=Math.abs(x); if(a<=0.7) return x; return Math.sign(x)*(0.7+0.3*Math.tanh((a-0.7)/0.3)); }
class DsCapture extends AudioWorkletProcessor {
  constructor(o){ super(); const p=(o&&o.processorOptions)||{}; this.ratio=sampleRate/(p.targetSr||16000); this.gain=p.gain||1; this.frac=0; this.buf=[]; }
  process(inputs){
    const channels = inputs[0];
    if(!channels || !channels.length) return true;
    const length = channels[0].length;
    const read = (i) => { let sum=0; for(let c=0;c<channels.length;c++) sum+=channels[c][i]||0; return sum/channels.length; };
    let pos=this.frac;
    for(; pos<length; pos+=this.ratio){
      const i0=Math.floor(pos), f=pos-i0;
      const s0=read(i0), s1=read(i0+1<length?i0+1:i0);
      const s=softClip((s0*(1-f)+s1*f)*this.gain);
      this.buf.push(s*32767);
    }
    this.frac=pos-length;                    // carry the fractional read position into the next block
    if(this.buf.length>=1024){
      const pcm=new Int16Array(this.buf); this.buf.length=0;
      this.port.postMessage(pcm.buffer,[pcm.buffer]);
    }
    return true;
  }
}
registerProcessor('ds-capture', DsCapture);
`;
  _captureWorkletUrl = URL.createObjectURL(new Blob([code], { type: 'application/javascript' }));
  return _captureWorkletUrl;
}

function wsOrigin(): string {
  return getServerUrl().replace(/^http/, 'ws');
}

function useLiveCaptionState(enabled: boolean) {
  const [connected, setConnected] = useState(false);
  const [authFailed, setAuthFailed] = useState(false);
  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [starting, setStarting] = useState(false);
  const [lines, setLines] = useState<CaptionLine[]>([]);
  const [partial, setPartial] = useState('');
  const [status, setStatus] = useState<LiveStatus>(EMPTY_STATUS);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [lastDir, setLastDir] = useState('');
  const [liveSid, setLiveSid] = useState('');
  const [micActive, setMicActive] = useState(false);
  const [audioStalled, setAudioStalled] = useState(false);
  const [micMuted, setMicMuted] = useState(false);
  const [micSilent, setMicSilent] = useState(false);
  const [localLevel, setLocalLevel] = useState(0);
  const [deepseekReady, setDeepseekReady] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const retryRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const aliveRef = useRef(true);
  const micRef = useRef<{ ctx: AudioContext; stream: MediaStream; node: AudioNode } | null>(null);
  const captureFormatRef = useRef({ sampleRate: TARGET_SR, channels: 1 });
  const recordingRef = useRef(false);
  const wakeLockRef = useRef<{ release: () => Promise<void> } | null>(null);
  const lastAudioRef = useRef(0);
  const lastNonZeroAudioRef = useRef(0);
  const micStartedAtRef = useRef(0);
  // control commands issued before the socket finished connecting (e.g. a fast tap on record):
  // queue them and flush on open, so 'start' is never silently dropped.
  const pendingRef = useRef<Record<string, unknown>[]>([]);

  const send = useCallback((msg: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
    else pendingRef.current.push(msg);
  }, []);

  /* ---------- Microphone capture ---------- */
  const stopMic = useCallback(() => {
    const m = micRef.current;
    if (!m) return;
    try { m.node.disconnect(); } catch { /* ignore */ }
    try { m.stream.getTracks().forEach((t) => t.stop()); } catch { /* ignore */ }
    try { void m.ctx.close(); } catch { /* ignore */ }
    micRef.current = null;
    setMicActive(false);
    setAudioStalled(false);
    setMicMuted(false);
    setMicSilent(false);
    setLocalLevel(0);
  }, []);

  const startMic = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Current browser lacks microphone access. Please use HTTPS to grant microphone permissions.');
    }
    stopMic();
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        // All browser audio processing OFF (same as the WEB build, where speaker diarization works).
        audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
    } catch {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    }
    const track = stream.getAudioTracks()[0];
    if (track) {
      setMicMuted(track.muted);
      track.addEventListener('mute', () => setMicMuted(true));
      track.addEventListener('unmute', () => {
        setMicMuted(false);
        lastNonZeroAudioRef.current = Date.now();
      });
    }
    const Ctx: typeof AudioContext =
      window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new Ctx({ sampleRate: TARGET_SR });
    const inputChannels = track?.getSettings().channelCount;
    captureFormatRef.current = {
      sampleRate: ctx.sampleRate,
      channels: typeof inputChannels === 'number' && Number.isInteger(inputChannels) ? inputChannels : 1,
    };
    if (ctx.state === 'suspended') { try { await ctx.resume(); } catch { /* iOS gesture-gate */ } }
    const src = ctx.createMediaStreamSource(stream);
    // Monitor pre-gain raw input so a muted OS/host mic (tiny ~0.001 noise amplified by 12x) is still detected as silent.
    const rawAnalyser = ctx.createAnalyser();
    rawAnalyser.fftSize = 1024;
    src.connect(rawAnalyser);
    const rawBuf = new Float32Array(rawAnalyser.fftSize);
    let lastRawCheck = 0;
    let rawSignalActive = false;
    // Anti-alias low-pass just below the 16k Nyquist: if iOS ignores the 16k context request and runs at
    // 48k, our decimation would otherwise fold >8k content back as noise and hurt recognition.
    const lp = ctx.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 7600;
    src.connect(lp);
    // Pickup gain + limiter + makeup matching desktop so quiet/distant mics reach the VAD cleanly without clipping.
    const boost = ctx.createGain();
    boost.gain.value = 6.0;
    lp.connect(boost);
    const limiter = ctx.createDynamicsCompressor();
    limiter.threshold.value = -24;
    limiter.knee.value = 24;
    limiter.ratio.value = 20;
    limiter.attack.value = 0.003;
    limiter.release.value = 0.15;
    const makeup = ctx.createGain();
    makeup.gain.value = 2.0;
    boost.connect(limiter);
    limiter.connect(makeup);
    const gain = getMicGain();               // mic sensitivity, read once at capture start
    const forwardPcm = (buf: ArrayBuffer) => {
      const now = Date.now();
      lastAudioRef.current = now;
      if (now - lastRawCheck >= 100) {
        lastRawCheck = now;
        rawAnalyser.getFloatTimeDomainData(rawBuf);
        let rawMax = 0;
        for (let i = 0; i < rawBuf.length; i++) {
          const a = Math.abs(rawBuf[i]);
          if (a > rawMax) rawMax = a;
        }
        rawSignalActive = rawMax > 0.0015;
        if (rawSignalActive) {
          lastNonZeroAudioRef.current = now;
          setMicSilent(false);
        }
      }
      const arr = new Int16Array(buf);
      let maxAbs = 0;
      for (let i = 0; i < arr.length; i++) {
        const v = Math.abs(arr[i]);
        if (v > maxAbs) maxAbs = v;
      }
      setLocalLevel(rawSignalActive ? maxAbs / 32768 : 0);
      const ws = wsRef.current;
      if (ws && ws.readyState === WebSocket.OPEN && buf.byteLength > 0) ws.send(buf);
    };
    const mute = ctx.createGain();
    mute.gain.value = 0;

    let node: AudioNode;
    try {
      // Preferred: AudioWorklet (realtime thread) — no dropped audio / added latency on iOS.
      await ctx.audioWorklet.addModule(captureWorkletUrl());
      const wnode = new AudioWorkletNode(ctx, 'ds-capture', { processorOptions: { targetSr: TARGET_SR, gain } });
      wnode.port.onmessage = (e) => forwardPcm(e.data as ArrayBuffer);
      node = wnode;
    } catch {
      // Fallback: ScriptProcessor (older WebViews without AudioWorklet).
      const sp = ctx.createScriptProcessor(4096, 1, 1);
      const ratio = ctx.sampleRate / TARGET_SR;
      let fraction = 0;
      sp.onaudioprocess = (e) => {
        const input = e.inputBuffer.getChannelData(0);
        const output: number[] = [];
        let pos = fraction;
        for (; pos < input.length; pos += ratio) {
          const i0 = Math.floor(pos);
          const offset = pos - i0;
          const s = (input[i0] * (1 - offset) + (input[i0 + 1] ?? input[i0]) * offset) * gain;
          output.push(softClip(s) * 32767);
        }
        fraction = pos - input.length;
        if (!output.length) return;
        const pcm = new Int16Array(output);
        forwardPcm(pcm.buffer);
      };
      node = sp;
    }
    makeup.connect(node);
    node.connect(mute);
    mute.connect(ctx.destination);
    micRef.current = { ctx, stream, node };
    const now = Date.now();
    lastAudioRef.current = now;
    lastNonZeroAudioRef.current = now;
    micStartedAtRef.current = now;
    setAudioStalled(false);
    setMicSilent(false);
    setMicActive(true);
  }, [stopMic]);

  const reopenMic = useCallback(() => {
    void startMic()
      .then(() => setNotice('Microphone reconnected'))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [startMic]);

  /* ---------- Keep screen awake (prevent lock-screen interruption) ---------- */
  const requestWakeLock = useCallback(async () => {
    try {
      const nav = navigator as unknown as {
        wakeLock?: { request: (t: string) => Promise<{ release: () => Promise<void> }> };
      };
      if (nav.wakeLock && document.visibilityState === 'visible' && !wakeLockRef.current) {
        wakeLockRef.current = await nav.wakeLock.request('screen');
      }
    } catch { /* ignore */ }
  }, []);
  const releaseWakeLock = useCallback(() => {
    try { void wakeLockRef.current?.release(); } catch { /* ignore */ }
    wakeLockRef.current = null;
  }, []);

  /* ---------- WebSocket ---------- */
  const connect = useCallback(() => {
    if (!aliveRef.current) return;
    const token = getToken();
    const params = new URLSearchParams();
    if (token) params.set('token', token);
    params.set('cid', getCid());
    let ws: WebSocket;
    try {
      ws = new WebSocket(wsOrigin() + '/ws?' + params.toString());
    } catch {
      retryRef.current = setTimeout(connect, 3000);
      return;
    }
    wsRef.current = ws;
    ws.binaryType = 'arraybuffer';

    ws.onopen = () => {
      setConnected(true);
      setAuthFailed(false);
      setError('');
      // flush any commands (a fast 'start') queued while the socket was still connecting
      const q = pendingRef.current; pendingRef.current = [];
      q.forEach((m) => { try { ws.send(JSON.stringify(m)); } catch { /* ignore */ } });
      fetch(getServerUrl() + '/health').then((r) => r.json())
        .then((j) => setDeepseekReady(!!j.deepseek)).catch(() => undefined);
    };
    ws.onclose = (ev) => {
      setConnected(false); setRunning(false); setStarting(false);
      pendingRef.current = [];   // drop queued commands so a stale 'start' can't fire after a reconnect
      stopMic();
      if (!ev.wasClean && ev.code === 1006 && getToken() === '') { setAuthFailed(true); clearToken(); }
      if (aliveRef.current) retryRef.current = setTimeout(connect, 3000);
    };
    ws.onerror = () => setError('Unable to connect to caption service. Please ensure the backend is running and the HTTPS connection is trusted.');

    ws.onmessage = (ev) => {
      if (typeof ev.data !== 'string') return;
      let m: Record<string, unknown> & { type?: string };
      try { m = JSON.parse(ev.data); } catch { return; }
      switch (m.type) {
        case 'hello':
          if (m.resumed) {
            setRunning(true); setStarting(false);
            if (m.sid) setLiveSid(m.sid as string);
            recordingRef.current = true;
            void startMic()
              .then(() => setNotice('Recording resumed'))
              .catch((e) => setError(e instanceof Error ? e.message : String(e)));
          } else {
            setRunning(!!m.running);
          }
          break;
        case 'started':
          recordingRef.current = true;
          setRunning(true); setStarting(false); setPaused(false);
          setLines([]); setPartial(''); setStatus(EMPTY_STATUS);
          setLastDir((m.dir as string) || '');
          setLiveSid((m.sid as string) || '');
          setNotice('Recording started');
          break;
        case 'stopped':
          recordingRef.current = false;
          setRunning(false); setPaused(false); setPartial(''); setLines([]);
          stopMic();
          setLastDir((m.dir as string) || '');
          setLiveSid((m.sid as string) || '');
          setNotice(`Saved ${(m.meta as { lines?: number })?.lines ?? 0} lines`);
          break;
        case 'line':
          setPartial('');
          setLines((prev) => [...prev, m as unknown as CaptionLine]);
          break;
        case 'line_update':
          setLines((prev) => prev.map((l) => l.id === m.id ? {
            ...l,
            ...(m.text != null ? {
              text: m.text as string, aiFixed: true,
              highlight_spans: (m.highlight_spans as CaptionLine['highlight_spans']) ?? [],
            } : {}),
            ...(m.kind !== undefined ? { kind: m.kind as 'key' | 'define' | null } : {}),
          } : l));
          break;
        case 'line_translation':
          setLines((prev) => prev.map((l) => l.id === m.id ? {
            ...l, translation: m.text as string, translation_status: 'ready',
          } : l));
          break;
        case 'line_translation_status':
          setLines((prev) => prev.map((l) => l.id === m.id ? {
            ...l,
            translation_status: m.status as CaptionLine['translation_status'],
            translation_error: m.error as string | undefined,
          } : l));
          break;
        case 'partial':
          setPartial((m.text as string) || '');
          break;
        case 'status':
          setRunning(!!m.running); setPaused(!!m.paused);
          if (m.running) {
            setStatus({
              elapsed: (m.elapsed as number) ?? 0,
              level: (m.level as number) ?? 0,
              backlog: (m.backlog as number) ?? 0,
              rtf: (m.rtf as number) ?? 0,
              lines: (m.lines as number) ?? 0,
              speakers: (m.speakers as SpeakerStat[]) ?? [],
              dir: m.dir as string,
              active_provider: m.active_provider as string,
              asr_mode: m.asr_mode as string,
              connection_health: m.connection_health as string,
              provider_state: m.provider_state as string | null,
              provider_error: m.provider_error as string,
              fallback_status: m.fallback_status as string,
              fallback_notice: m.fallback_notice as string,
            });
          }
          break;
        case 'renamed':
          setLines((prev) => prev.map((l) => l.speaker === m.old ? { ...l, speaker: m.name as string } : l));
          setNotice(`"${m.old}" renamed to "${m.name}"`);
          break;
        case 'notice': setNotice((m.msg as string) || ''); break;
        case 'error': setError((m.msg as string) || ''); setStarting(false); stopMic(); break;
      }
    };
  }, [stopMic, startMic]);

  useEffect(() => {
    if (!enabled) return;                 // only hold the socket/mic open while signed in
    aliveRef.current = true;
    connect();
    return () => {
      aliveRef.current = false;
      if (retryRef.current) clearTimeout(retryRef.current);
      stopMic();
      wsRef.current?.close();
    };
  }, [enabled, connect, stopMic]);

  useEffect(() => {
    if (running) void requestWakeLock(); else releaseWakeLock();
  }, [running, requestWakeLock, releaseWakeLock]);
  useEffect(() => {
    const onVis = () => {
      if (document.visibilityState !== 'visible' || !recordingRef.current) return;
      void requestWakeLock();
      const mic = micRef.current;
      if (mic && mic.ctx.state !== 'running') {
        void mic.ctx.resume().then(() => { lastAudioRef.current = Date.now(); }).catch(() => {});
      }
    };
    document.addEventListener('visibilitychange', onVis);
    return () => document.removeEventListener('visibilitychange', onVis);
  }, [requestWakeLock]);

  useEffect(() => {
    if (!running || paused) { setAudioStalled(false); setMicSilent(false); return; }
    let reopening = false;
    const id = window.setInterval(() => {
      const mic = micRef.current;
      if (!mic) return;
      const now = Date.now();
      const gap = now - lastAudioRef.current;
      const suspended = mic.ctx.state !== 'running';
      if (suspended) void mic.ctx.resume().catch(() => {});
      setAudioStalled(gap > 4000 || suspended);
      const track = mic.stream.getAudioTracks()[0];
      if (track) setMicMuted(track.muted);
      if (now - micStartedAtRef.current > 3500 && now - lastNonZeroAudioRef.current > 3500) {
        setMicSilent(true);
      }
      const dead = mic.stream.getAudioTracks().every((tr) => tr.readyState === 'ended' || !tr.enabled);
      if (!reopening && document.visibilityState === 'visible' && (dead || gap > 15000)) {
        reopening = true;
        void startMic()
          .then(() => setNotice('Microphone reconnected'))
          .catch(() => setNotice('Microphone disconnected'))
          .finally(() => { reopening = false; });
      }
    }, 1500);
    return () => window.clearInterval(id);
  }, [running, paused, startMic]);

  const start = useCallback(async (opts: StartOptions = {}) => {
    setStarting(true); setError(''); setLines([]); setPartial(''); setStatus(EMPTY_STATUS);
    try {
      await startMic();
    } catch (e) {
      setStarting(false); setError(e instanceof Error ? e.message : String(e)); return;
    }
    const model = opts.model ?? 'auto';
    const backend =
      model === 'stream' ? 'zipformer'
      : model === 'aliyun' ? 'whisper'
      : model === 'aliyun_wu' ? 'whisper'
      : model === 'aliyun_multi' ? 'whisper'
      : model;
    send({
      cmd: 'start',
      title: opts.title ?? null,
      device: 'browser',
      capture_sample_rate_hz: captureFormatRef.current.sampleRate,
      capture_channel_count: captureFormatRef.current.channels,
      loopback: false,
      to_word: false,
      vad: SENS[opts.sensitivity ?? 'high'],
      backend,
      streaming: model === 'stream',
      cloud_authorized: opts.cloudAuthorized === true,
      ai_correct: !!opts.aiCorrect,
      smart_seg: opts.smartSeg !== false,
      recognition_language: opts.recognitionLanguage || undefined,
      translate_from: opts.translateFrom ?? 'en',   // live translation source (Transcript)
      translate_to: opts.translateTo ?? 'hi',       // live translation target (Translation); off when equal
      subjects: opts.subjects ?? [],
      append_sid: opts.appendSid ?? null,
    });
  }, [send, startMic]);

  const stop = useCallback(() => {
    recordingRef.current = false;
    send({ cmd: 'stop' });
    stopMic();
  }, [send, stopMic]);

  const setPausedCmd = useCallback((v: boolean) => send({ cmd: 'pause', value: v }), [send]);
  const mark = useCallback(() => send({ cmd: 'mark' }), [send]);
  const rename = useCallback((id: number, name: string) => send({ cmd: 'rename', id, name }), [send]);

  const summarize = useCallback(
    async (title?: string, which?: { ts: string; speaker: string; text: string }[], sid?: string): Promise<AiSummary> => {
      const r = await fetch(getServerUrl() + '/api/summarize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Token': getToken() },
        body: JSON.stringify({ title, lines: which ?? lines, dir: lastDir || undefined, sid: sid || liveSid || undefined }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error((j as { error?: string }).error || `HTTP ${r.status}`);
      return j as AiSummary;
    },
    [lines, lastDir, liveSid]
  );

  return {
    connected, authFailed, running, paused, starting, micActive, deepseekReady,
    audioStalled, micMuted, micSilent, localLevel, reopenMic,
    lines, partial, status, notice, error, lastDir, liveSid,
    start, stop, setPaused: setPausedCmd, mark, rename, summarize,
  };
}

const LiveCaptionContext = createContext<ReturnType<typeof useLiveCaptionState> | null>(null);

export function LiveCaptionProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const state = useLiveCaptionState(!!user);
  return createElement(LiveCaptionContext.Provider, { value: state }, children);
}

export function useLiveCaption() {
  const ctx = useContext(LiveCaptionContext);
  if (!ctx) throw new Error('useLiveCaption must be used inside LiveCaptionProvider');
  return ctx;
}
