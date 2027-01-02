/**
 * Talks to the live-caption backend service (backend/).
 *
 * Two audio sources:
 *   · Local sound card —— the service opens the mic itself (can also capture system audio, for online classes). Only meaningful when sitting at this computer.
 *   · Browser microphone —— used when logging in from a phone/tablet/another computer. The page grabs getUserMedia,
 *     downsamples to 16k mono Int16, and pushes it to the service as WebSocket binary frames.
 *
 * Note: **browsers only grant mic permission over HTTPS**, so the page must be served same-origin by the service
 * (https://<intranet IP>:5901/app/...), not opened over http.
 *
 * The service address isn't hardcoded: when served by the service it uses location.origin,
 * during development (Vite on port 3000) it falls back to https://localhost:5901.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { t } from '@/lib/i18n';

/** Whether the page is served by the caption service itself (this is the case for phone access) */
const servedByService =
  typeof window !== 'undefined' && window.location.pathname.startsWith('/app');

export const SERVICE_ORIGIN =
  typeof window === 'undefined'
    ? ''
    : window.location.origin;

const TOKEN_KEY = 'live_caption_token';

/** Token: prefer the ?token= in the URL, otherwise use the one stored last time */
export function getToken(): string {
  if (typeof window === 'undefined') return '';
  const q = new URLSearchParams(window.location.search).get('token');
  if (q) {
    localStorage.setItem(TOKEN_KEY, q);
    return q;
  }
  return localStorage.getItem(TOKEN_KEY) || '';
}

export function setToken(t: string) {
  localStorage.setItem(TOKEN_KEY, t.trim());
}

let _redirecting = false;
/** Token invalid (API returns 401/403): clear the token and go back to the login page (redirect once, to prevent loops). */
export function authFailed() {
  try { localStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
  if (_redirecting || typeof window === 'undefined') return;
  if (window.location.pathname.endsWith('/login')) return;
  _redirecting = true;
  window.location.href = SERVICE_ORIGIN + '/app/login';
}

const CID_KEY = 'live_caption_cid';
const LIVE_KEY = 'live_caption_active';   // a recording is in progress; lets other pages offer a way back to it

/** Note that a recording is running, refreshing the heartbeat so a stale flag can be told apart from a live one. */
function markLive(sid: string) {
  try { localStorage.setItem(LIVE_KEY, JSON.stringify({ sid, at: Date.now() })); } catch { /* ignore */ }
}
function clearLive() {
  try { localStorage.removeItem(LIVE_KEY); } catch { /* ignore */ }
}
/**
 * The recording in progress, if any. Leaving the recording page drops the WebSocket and the server keeps
 * the session for a grace period only (server detach_grace_s), so an older heartbeat means it is finished.
 */
export function getLiveRecording(graceMs = 900_000): { sid: string; at: number } | null {
  try {
    const raw = localStorage.getItem(LIVE_KEY);
    if (!raw) return null;
    const v = JSON.parse(raw) as { sid?: string; at?: number };
    if (!v || typeof v.at !== 'number' || Date.now() - v.at > graceMs) return null;
    return { sid: v.sid || '', at: v.at };
  } catch { return null; }
}
const DEVICE_KEY = 'live_caption_device';   // remember the audio source so a full page reload can resume browser-mic streaming

function savedDevice(): string | null {
  try { return localStorage.getItem(DEVICE_KEY); } catch { return null; }
}

/** Client ID: on reconnect the server uses it to recover the same session (no lost transcription). Stored locally, fixed long-term. */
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
  highlight_spans?: {
    start: number;
    end: number;
    text: string;
    reason: string;
    category?: string;
    score?: number;
  }[];
  reasons: string[];
  new_para: boolean;
  aiFixed?: boolean;   // Modified by AI real-time correction
  translation?: string;   // Translated subtitle for a sentence (shown below it)
  translation_status?: 'pending' | 'ready' | 'failed' | 'unavailable' | 'cancelled' | 'not_needed';
  translation_error?: string;
}

export interface AudioDevice {
  id: string;
  name: string;
  api: string;
  kind: 'mic' | 'loopback';
  default: boolean;
  shaky?: boolean;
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

export interface SummaryEvidenceSection {
  first_line_id: number;
  last_line_id: number;
  evidence: { line_id: number; ts: string; start: number; quote: string }[];
}

export interface AiSummary {
  summary: string;
  key_points: string[];
  formulas?: string[];
  exam_hints?: string[];
  questions?: string[];
  corrections?: string[];
  action_items?: string[];
  revision_questions?: (string | { question: string })[];
  evidence_sections?: SummaryEvidenceSection[];
  summary_language?: string;
  summary_citations?: SummaryEvidenceSection['evidence'];
}

export interface StartOptions {
  title?: string | null;
  /** Date (yyyy-mm-dd) of the timetable lesson this recording belongs to, when started from the calendar */
  forDate?: string | null;
  device?: string | null;
  toWord?: boolean;
  onlyKey?: boolean;
  sensitivity?: 'std' | 'high' | 'max';
  courseId?: string | null;
  /** Recognition model: 'sensevoice'/'paraformer'=full-sentence; 'stream'=streaming (zipformer, words appear as you speak); 'shanghainese'=Regional dialect (wenet_ctc); 'aliyun'=Aliyun Mandarin; 'aliyun_wu'=Aliyun Shanghainese */
  model?: string;
  cloudAuthorized?: boolean;
  /** AI real-time correction: after text appears, let DeepSeek asynchronously fix homophone typos */
  aiCorrect?: boolean;
  /** AI smart sentence segmentation: let DeepSeek merge VAD fragments into complete sentences by meaning (full-sentence mode only) */
  smartSeg?: boolean;
  /** Experimental: split simultaneous speakers via the GPU separation service (full-sentence mode only; adds latency) */
  separateMulti?: boolean;
  /** Live translation subtitles: source and target language codes; off when from === to */
  translateFrom?: string;
  recognitionLanguage?: string;
  translateTo?: string;
  /** Selected subject tags (Advanced Math/College Physics…), giving the AI correction/translation subject context */
  subjects?: string[];
  /** Continue recording: keep recording onto an already-recorded class (audio/transcript continue), pass its sid */
  appendSid?: string | null;
}

/** Highest pickup gain the slider offers. Safe to sit at because of the limiter + soft clip below. */
export const MAX_GAIN = 12;

/**
 * Saturate instead of clip. Below 0.7 the sample is untouched; above it the curve bends smoothly
 * toward ±1. Hard clipping squares off the waveform and the recognizer hears distortion, which is
 * why simply raising the gain used to stop helping past ~6×.
 */
export function softClip(x: number): number {
  const a = Math.abs(x);
  if (a <= 0.7) return x;
  return Math.sign(x) * (0.7 + 0.3 * Math.tanh((a - 0.7) / 0.3));
}

/** Pickup sensitivity. The numbers were swept locally using real classroom recordings, don't casually change them. */
const SENS: Record<string, { threshold: number; exit_threshold: number; min_speech_ms: number }> = {
  std: { threshold: 0.5, exit_threshold: 0.35, min_speech_ms: 250 },
  high: { threshold: 0.35, exit_threshold: 0.22, min_speech_ms: 180 },
  max: { threshold: 0.3, exit_threshold: 0.2, min_speech_ms: 150 },
};

const EMPTY_STATUS: LiveStatus = {
  elapsed: 0, level: 0, backlog: 0, rtf: 0, lines: 0, speakers: [],
};

/** A few milliseconds of silence, looped to hold an active media session. */
const SILENT_LOOP =
  'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBAAAAABAAEAgD4AAAB9AAACABAAZGF0YQQAAAAAAAAA';

const TARGET_SR = 16000;

let _captureWorkletUrl: string | null = null;
function captureWorkletUrl(): string {
  if (_captureWorkletUrl) return _captureWorkletUrl;
  const code = `
function softClip(x){ const a=Math.abs(x); if(a<=0.7) return x; return Math.sign(x)*(0.7+0.3*Math.tanh((a-0.7)/0.3)); }
class DsCapture extends AudioWorkletProcessor {
  constructor(o){ super(); const p=(o&&o.processorOptions)||{}; this.ratio=sampleRate/(p.targetSr||16000); this.frac=0; this.buf=[]; }
  process(inputs){
    const channels = inputs[0];
    if(!channels || !channels.length) return true;
    const length = channels[0].length;
    const read = (i) => { let sum=0; for(let c=0;c<channels.length;c++) sum+=channels[c][i]||0; return sum/channels.length; };
    let pos=this.frac;
    for(; pos<length; pos+=this.ratio){
      const i0=Math.floor(pos), f=pos-i0;
      const s0=read(i0), s1=read(i0+1<length?i0+1:i0);
      const s=softClip(s0*(1-f)+s1*f);
      this.buf.push(Math.round(s*32767));
    }
    this.frac=pos-length;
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

export function useLiveCaption() {
  const [connected, setConnected] = useState(false);
  const [authFailed, setAuthFailed] = useState(false);
  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [starting, setStarting] = useState(false);
  const [devices, setDevices] = useState<AudioDevice[]>([]);
  const [defaultDevice, setDefaultDevice] = useState<string | null>(null);
  const [lines, setLines] = useState<CaptionLine[]>([]);
  const [partial, setPartial] = useState('');
  const [status, setStatus] = useState<LiveStatus>(EMPTY_STATUS);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [lastDir, setLastDir] = useState('');
  const [liveSid, setLiveSid] = useState('');
  const liveSidRef = useRef('');   // Directory name of the class being recorded, needed for blackboard shots
  // Bumped when the backend finishes its post-stop speaker re-clustering and rewrites the transcript, so the
  // page can re-fetch and the "just recorded" view matches the "reopen from history" view (no speaker divergence).
  const [reclustered, setReclustered] = useState<{ sid: string; tick: number }>({ sid: '', tick: 0 });
  const [micActive, setMicActive] = useState(false);
  // this class records through the browser mic -- so when the mic isn't open while it runs, nothing is being captured
  const [usesBrowserMic, setUsesBrowserMic] = useState(false);
  const [deepseekReady, setDeepseekReady] = useState(false);
  // Pickup gain: amplify the browser-mic signal 1×–12×, adjustable live like the meeting translator.
  // Classroom mics sit far from the lecturer, so full gain is the useful default. This resets every device
  // once (including ones that had picked a lower value) and is freely adjustable afterwards.
  const [gain, setGain] = useState<number>(() => {
    try {
      if (localStorage.getItem('rec_gain_default_v3') !== '1') {
        localStorage.setItem('rec_gain', String(MAX_GAIN));
        localStorage.setItem('rec_gain_default_v3', '1');
        return MAX_GAIN;
      }
      return Number(localStorage.getItem('rec_gain')) || MAX_GAIN;
    } catch { return MAX_GAIN; }
  });
  const gainRef = useRef(gain);
  const gainNodeRef = useRef<GainNode | null>(null);
  useEffect(() => {
    gainRef.current = gain;
    if (gainNodeRef.current) gainNodeRef.current.gain.value = gain;   // live-update the running mic node
    try { localStorage.setItem('rec_gain', String(gain)); } catch { /* ignore */ }
  }, [gain]);

  const wsRef = useRef<WebSocket | null>(null);
  const retryRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const aliveRef = useRef(true);
  const micRef = useRef<{ ctx: AudioContext; stream: MediaStream; node: AudioNode } | null>(null);
  const captureFormatRef = useRef({ sampleRate: TARGET_SR, channels: 1 });
  // Phones/tablets suspend the AudioContext when the page goes to the background or the screen locks:
  // the socket stays open, so the UI would claim it is still recording while no audio is captured at all.
  // Track when audio last actually flowed and surface a stall.
  const lastAudioRef = useRef(0);
  const lastNonZeroAudioRef = useRef(0);
  const micStartedAtRef = useRef(0);
  const [audioStalled, setAudioStalled] = useState(false);
  const [micMuted, setMicMuted] = useState(false);
  const [micSilent, setMicSilent] = useState(false);
  const [localLevel, setLocalLevel] = useState(0);
  // A silent looping track: while it plays the OS treats this page as an active media session, which keeps
  // it alive in the background far longer (and puts it in the lock-screen controls). It cannot defeat iOS's
  // rule that only native apps capture audio with the screen locked, but it covers app-switching.
  const keepAliveRef = useRef<HTMLAudioElement | null>(null);
  const startKeepAlive = useCallback(() => {
    if (keepAliveRef.current) return;
    try {
      const a = new Audio(SILENT_LOOP);
      a.loop = true;
      a.volume = 0.001;          // not 0: some browsers treat a muted element as "not playing"
      (a as HTMLAudioElement & { playsInline?: boolean }).playsInline = true;
      void a.play().catch(() => {});
      keepAliveRef.current = a;
      const ms = (navigator as Navigator & { mediaSession?: MediaSession }).mediaSession;
      if (ms && 'MediaMetadata' in window) {
        ms.metadata = new MediaMetadata({ title: 'Class recording in progress', artist: 'ClassSync' });
        ms.playbackState = 'playing';
      }
    } catch { /* keep-alive is best effort */ }
  }, []);
  const stopKeepAlive = useCallback(() => {
    const a = keepAliveRef.current;
    keepAliveRef.current = null;
    try { a?.pause(); } catch { /* ignore */ }
    const ms = (navigator as Navigator & { mediaSession?: MediaSession }).mediaSession;
    if (ms) ms.playbackState = 'none';
  }, []);
  // For reconnect recovery: whether recording, and which device (browser mic must reopen and re-stream on recovery)
  const recordingRef = useRef(false);
  const deviceRef = useRef<string | null>(null);
  const wakeLockRef = useRef<{ release: () => Promise<void> } | null>(null);

  const send = useCallback((msg: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
  }, []);

  /* ---------- Browser microphone ---------- */
  const stopMic = useCallback(() => {
    const m = micRef.current;
    if (!m) return;
    try { m.node.disconnect(); } catch { /* already disconnected */ }
    try { m.stream.getTracks().forEach((t) => t.stop()); } catch { /* ignore */ }
    try { void m.ctx.close(); } catch { /* ignore */ }
    micRef.current = null;
    gainNodeRef.current = null;
    setMicActive(false);
    setAudioStalled(false);
    setMicMuted(false);
    setMicSilent(false);
    setLocalLevel(0);
  }, []);

  // Wire a MediaStream (mic or system audio) into the downsample → WS streaming pipeline.
  const pipeStream = useCallback(async (stream: MediaStream) => {
    stopMic();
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
    // Context created after `await getUserMedia` may start suspended on some browsers -> resume immediately.
    if (ctx.state === 'suspended') {
      try { await ctx.resume(); } catch { /* ignore */ }
    }
    const src = ctx.createMediaStreamSource(stream);
    // Monitor pre-gain raw signal so OS/hardware-muted mics (tiny digital noise amplified by 24x gain)
    // still register as silent rather than resetting the silence watchdog.
    const rawAnalyser = ctx.createAnalyser();
    rawAnalyser.fftSize = 1024;
    src.connect(rawAnalyser);
    const rawBuf = new Float32Array(rawAnalyser.fftSize);
    let lastRawCheck = 0;
    let rawSignalActive = false;
    const lp = ctx.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 7600;
    src.connect(lp);
    // Pickup gain: amplify the mic before downsampling (src -> lp -> gain -> limiter -> makeup -> processor).
    const gainNode = ctx.createGain();
    gainNode.gain.value = gainRef.current;
    gainNodeRef.current = gainNode;
    const limiter = ctx.createDynamicsCompressor();
    limiter.threshold.value = -24;
    limiter.knee.value = 24;
    limiter.ratio.value = 20;
    limiter.attack.value = 0.003;
    limiter.release.value = 0.15;
    const makeup = ctx.createGain();
    makeup.gain.value = 2;
    lp.connect(gainNode);
    gainNode.connect(limiter);
    limiter.connect(makeup);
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
        const a = Math.abs(arr[i]);
        if (a > maxAbs) maxAbs = a;
      }
      setLocalLevel(rawSignalActive ? maxAbs / 32768 : 0);
      const ws = wsRef.current;
      if (ws && ws.readyState === WebSocket.OPEN && buf.byteLength > 0) ws.send(buf);
    };
    let node: AudioNode;
    try {
      await ctx.audioWorklet.addModule(captureWorkletUrl());
      const wnode = new AudioWorkletNode(ctx, 'ds-capture', { processorOptions: { targetSr: TARGET_SR } });
      wnode.port.onmessage = (e) => forwardPcm(e.data as ArrayBuffer);
      node = wnode;
    } catch {
      const spBuf = ctx.sampleRate <= 24000 ? 1024 : 2048;
      const sp = ctx.createScriptProcessor(spBuf, 1, 1);
      const ratio = ctx.sampleRate / TARGET_SR;
      let frac = 0;
      sp.onaudioprocess = (e) => {
        const input = e.inputBuffer.getChannelData(0);
        const output: number[] = [];
        let pos = frac;
        for (; pos < input.length; pos += ratio) {
          const i0 = Math.floor(pos);
          const frac = pos - i0;
          const s = input[i0] * (1 - frac) + (input[i0 + 1] ?? input[i0]) * frac;
          output.push(Math.round(softClip(s) * 32767));
        }
        frac = pos - input.length;
        if (!output.length) return;
        const pcm = new Int16Array(output);
        forwardPcm(pcm.buffer);
      };
      node = sp;
    }
    makeup.connect(node);
    // Don't connect to the speakers (would cause feedback), but some browsers won't run without a destination, so connect a muted gain
    const mute = ctx.createGain();
    mute.gain.value = 0;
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

  const startMic = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Microphone access is not available in this browser. Please ensure the page is accessed via HTTPS.');
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
    } catch {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    }
    await pipeStream(stream);
  }, [pipeStream]);

  /* ---------- This device's "system audio" (online classes/playing audio): capture audio via screen sharing ---------- */
  const startSystemAudio = useCallback(async () => {
    // Safari / iOS (both WebKit underneath): getDisplayMedia only gives video, never an audio track,
    // so system audio can't be captured. Intercept first and give a clear message, don't let the user click in vain.
    const ua = navigator.userAgent;
    const isIOS = /iPad|iPhone|iPod/.test(ua) ||
      (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    const isChromium = /Chrome|CriOS|Edg|EdgiOS|OPR/.test(ua);
    const isSafariLike = isIOS || (/Apple/.test(navigator.vendor || '') && !isChromium);
    if (isSafariLike) {
      throw new Error('Safari does not support capturing system audio. Please use Chrome or Edge on desktop, or select Microphone.');
    }
    const md = navigator.mediaDevices as (MediaDevices & {
      getDisplayMedia?: (c: MediaStreamConstraints) => Promise<MediaStream>;
    }) | undefined;
    if (!md?.getDisplayMedia) {
      throw new Error(t('this_browser_can_t_capture_system_audio_use_c'));
    }
    // Must pass video:true for the browser to offer the "share audio" option; the audio track is what we actually want.
    const stream = await md.getDisplayMedia({ video: true, audio: true });
    const audioTracks = stream.getAudioTracks();
    if (!audioTracks.length) {
      stream.getTracks().forEach((tk) => tk.stop());
      const isMac = /Mac/.test(navigator.platform) || /Mac OS X/.test(navigator.userAgent);
      throw new Error(isMac
          ? 'No system audio captured. On macOS, Chrome can only capture audio from a Chrome tab: select the tab playing audio and enable Share Tab Audio.'
          : 'No system audio captured. Please check "Share audio" when selecting the screen or tab.');
    }
    // Keep the video track ALIVE. On current Chrome the audio track belongs to the same capture session, and
    // stopping the video track tears the whole session down -- the audio dies with it, which is why sharing
    // worked but nothing was recognized. Just disable the video track to avoid wasting work on unused frames.
    stream.getVideoTracks().forEach((tk) => { tk.enabled = false; });
    // Either track firing 'ended' means the user clicked "Stop sharing" -> stop recording.
    const onShareEnded = () => {
      setNotice(t('system_audio_sharing_has_stopped'));
      stopMic();
    };
    audioTracks[0].addEventListener('ended', onShareEnded);
    stream.getVideoTracks().forEach((tk) => tk.addEventListener('ended', onShareEnded));
    await pipeStream(stream);
  }, [pipeStream, stopMic]);

  /* ---------- Keep screen awake (prevent lock-screen from interrupting recording) ---------- */
  const requestWakeLock = useCallback(async () => {
    try {
      const nav = navigator as unknown as {
        wakeLock?: { request: (t: string) => Promise<{ release: () => Promise<void> }> };
      };
      if (nav.wakeLock && document.visibilityState === 'visible' && !wakeLockRef.current) {
        wakeLockRef.current = await nav.wakeLock.request('screen');
      }
    } catch {
      /* Unsupported or denied (e.g. iOS low-power mode), ignore */
    }
  }, []);

  const releaseWakeLock = useCallback(() => {
    try { void wakeLockRef.current?.release(); } catch { /* ignore */ }
    wakeLockRef.current = null;
  }, []);

  /* ---------- Communication with the service ---------- */
  const connect = useCallback(() => {
    if (!aliveRef.current) return;
    const token = getToken();
    // No token yet -- this is the login or registration page. The session lives above the router, so it
    // is mounted there too; connecting anonymously only made the server count failed authentications and
    // eventually lock the visitor's address out of signing up. Wait for a token instead.
    if (!token) {
      retryRef.current = setTimeout(connect, 2000);
      return;
    }
    const params = new URLSearchParams();
    params.set('token', token);
    params.set('cid', getCid());       // Include the client ID so reconnects can recover the session
    const wsUrl = SERVICE_ORIGIN.replace(/^http/, 'ws') + '/ws?' + params.toString();
    let ws: WebSocket;
    try {
      ws = new WebSocket(wsUrl);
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
      fetch(SERVICE_ORIGIN + '/health')
        .then((r) => r.json())
        .then((j) => setDeepseekReady(!!j.deepseek))
        .catch(() => undefined);
    };

    ws.onclose = (ev) => {
      setConnected(false);
      setRunning(false);
      setStarting(false);
      stopMic();
      // When the token is wrong the service returns 401 outright, so the handshake never succeeded
      if (!ev.wasClean && ev.code === 1006 && getToken() === '') setAuthFailed(true);
      if (aliveRef.current) retryRef.current = setTimeout(connect, 3000);
    };

    ws.onerror = () => {
      setError('Unable to connect to caption service. Please ensure: 1. Server is running; 2. Connected to same network; 3. Valid HTTPS certificate.');
    };

    ws.onmessage = (ev) => {
      if (typeof ev.data !== 'string') return;
      let m: Record<string, unknown> & { type?: string };
      try {
        m = JSON.parse(ev.data);
      } catch {
        return;
      }
      switch (m.type) {
        case 'hello':
          setDevices((m.devices as AudioDevice[]) || []);
          setDefaultDevice((m.default_device as string) ?? null);
          if (m.resumed) {
            // Reconnected, the server's session is still recording → resume, **don't clear existing captions**
            setRunning(true);
            setStarting(false);
            if (m.sid) { setLiveSid(m.sid as string); liveSidRef.current = m.sid as string; }
            markLive((m.sid as string) || '');
            // After a FULL page reload the in-memory deviceRef is null, so fall back to the persisted
            // choice -- otherwise a browser-mic recording silently stops streaming while the UI still
            // says "Recording restored" and the rest of the class is lost.
            const dev = deviceRef.current ?? savedDevice();
            deviceRef.current = dev;
            setUsesBrowserMic(dev === 'browser');
            if (dev === 'browser') {
              // reopen the mic and re-stream; if the browser blocks getUserMedia without a fresh gesture
              // (common on iOS after a reload), tell the user honestly instead of pretending it resumed.
              startMic()
                .then(() => setNotice(t('recording_resumed')))
                .catch(() => setNotice(t('the_microphone_didn_t_reconnect_by_itself_the')));
            } else if (dev === 'browser-system') {
              // System audio needs a user gesture to reopen sharing, can't auto-resume
              setNotice(t('network_restored_but_system_audio_sharing_was'));
            } else {
              // server sound-card capture: the server records on its own, nothing to reopen in the browser
              setNotice(t('recording_resumed'));
            }
          } else {
            setRunning(!!m.running);
          }
          break;
        case 'devices':
          setDevices((m.devices as AudioDevice[]) || []);
          break;
        case 'started':
          recordingRef.current = true;
          markLive((m.sid as string) || '');
          setRunning(true);
          setStarting(false);
          setPaused(false);
          setLines([]);
          setPartial('');
          setStatus(EMPTY_STATUS);
          setLastDir((m.dir as string) || '');
          setLiveSid((m.sid as string) || '');
          liveSidRef.current = (m.sid as string) || '';
          setNotice(t('recording_started_name', { name: String(m.name) }));
          break;
        case 'stopped':
          recordingRef.current = false;
          clearLive();
          setRunning(false);
          setUsesBrowserMic(false);
          setPaused(false);
          setPartial('');
          // Don't clear the live lines: after stopping, keep showing the live lines, then seamlessly replace them once the archived full text (histLines) loads,
          // avoiding the gap delay of "content disappears first, archive shows up a moment later". viewLines auto-switches over once histLines arrives.
          stopMic();
          setLastDir((m.dir as string) || '');
          setLiveSid((m.sid as string) || '');
          setNotice(t('saved_n_sentences', { n: (m.meta as { lines?: number })?.lines ?? 0 }));
          break;
        case 'reclustered':
          // Post-stop speaker re-clustering rewrote the transcript; signal the page to re-fetch it.
          setReclustered((p) => ({ sid: (m.sid as string) || '', tick: p.tick + 1 }));
          break;
        case 'line':
          setPartial('');
          setLines((prev) => [...prev, m as unknown as CaptionLine]);
          break;
        case 'line_update':
          // AI correction fixed a sentence → replace the text; or manual marking → change kind (key/definition)
          setLines((prev) =>
            prev.map((l) =>
              l.id === m.id
                ? {
                    ...l,
                    ...(m.text != null ? {
                      text: m.text as string, aiFixed: true,
                      highlight_spans: (m.highlight_spans as CaptionLine['highlight_spans']) ?? [],
                    } : {}),
                    ...(m.kind !== undefined ? { kind: m.kind as 'key' | 'define' | null } : {}),
                  }
                : l
            )
          );
          break;
        case 'line_translation':
          setLines((prev) =>
            prev.map((l) => (l.id === m.id
              ? { ...l, translation: m.text as string, translation_status: 'ready' }
              : l))
          );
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
          setRunning(!!m.running);
          setPaused(!!m.paused);
          if (m.running) markLive((m.sid as string) || liveSidRef.current);
          else clearLive();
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
          setLines((prev) =>
            prev.map((l) => (l.speaker === m.old ? { ...l, speaker: m.name as string } : l))
          );
          setNotice(t('old_renamed_to_name', { old: String(m.old), name: String(m.name) }));
          break;
        case 'notice':
          setNotice((m.msg as string) || '');
          break;
        case 'error':
          setError((m.msg as string) || '');
          setStarting(false);
          stopMic();
          break;
      }
    };
  }, [stopMic, startMic]);

  // connect changes with callback identity (startMic etc.); store the latest in a ref so the WS effect below builds only once, not reconnecting repeatedly
  const connectRef = useRef(connect);
  useEffect(() => { connectRef.current = connect; }, [connect]);

  useEffect(() => {
    aliveRef.current = true;
    connectRef.current();
    return () => {
      aliveRef.current = false;
      if (retryRef.current) clearTimeout(retryRef.current);
      stopMic();
      wsRef.current?.close();
    };
    // Only open/close the WS on mount/unmount —— don't repeatedly close and reopen on callback identity changes; otherwise a reconnect during continue-recording
    // would blow away the start command just clicked, forcing a second click.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Keep the screen awake while recording (prevent lock-screen interruption); release on stop
  useEffect(() => {
    if (running) { void requestWakeLock(); startKeepAlive(); }
    else { releaseWakeLock(); stopKeepAlive(); }
  }, [running, requestWakeLock, releaseWakeLock, startKeepAlive, stopKeepAlive]);

  // Going to the background releases the wake lock; re-request it when returning to the foreground while still
  // recording, and resume the AudioContext the system suspended while we were away.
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

  // Watch that audio is actually flowing. Phones suspend capture in the background even though the socket
  // stays open, which would otherwise look exactly like a healthy recording.
  useEffect(() => {
    if (!running || paused) { setAudioStalled(false); setMicSilent(false); return; }
    let reopening = false;
    const id = window.setInterval(() => {
      const mic = micRef.current;
      if (!mic) return;                                   // recording the machine's own input, not a browser mic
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
      // Resuming the context is not always enough: a tab left in the background long enough has its mic
      // track ended outright, and then nothing brings the audio back on its own -- the class looks like it
      // is recording while nothing is captured. Once the page is visible again, reopen the mic.
      const dead = mic.stream.getAudioTracks().every((tr) => tr.readyState === 'ended' || !tr.enabled);
      if (!reopening && document.visibilityState === 'visible' && (dead || gap > 15000)) {
        reopening = true;
        stopMic();
        startMic()
          .then(() => setNotice(t('microphone_disconnected_automatically_reconne')))
          .catch(() => setNotice(t('the_microphone_disconnected_and_couldn_t_reco')))
          .finally(() => { reopening = false; });
      }
    }, 1500);
    return () => window.clearInterval(id);
  }, [running, paused, startMic, stopMic]);

  const start = useCallback(
    async (opts: StartOptions = {}) => {
      setStarting(true);
      setError('');
      setLines([]);        // Clear immediately, don't keep showing the previous class's captions during "starting…"
      setPartial('');
      setStatus(EMPTY_STATUS);
      const useBrowserMic = opts.device === 'browser';
      const useBrowserSystem = opts.device === 'browser-system';
      try {
        if (useBrowserMic) await startMic();
        else if (useBrowserSystem) await startSystemAudio();
      } catch (e) {
        setStarting(false);
        setError(e instanceof Error ? e.message : String(e));
        return;
      }
      const dev = devices.find((d) => d.id === opts.device);
      deviceRef.current = opts.device ?? null;   // Remember the audio source, needed to reopen the mic on reconnect recovery
      setUsesBrowserMic(opts.device === 'browser');
      try { if (opts.device) localStorage.setItem(DEVICE_KEY, opts.device); } catch { /* ignore */ }   // survive a full page reload
      // Model selection: sensevoice/paraformer=full-sentence; stream=streaming zipformer (words appear as you speak);
      // shanghainese=Regional dialect (wenet_ctc, backend auto-translates to standard captions);
      // aliyun=Cloud bilingual (aliyun_paraformer); aliyun_wu=Cloud regional (aliyun_funasr). Defaults to sensevoice.
      let rawModel = opts.model ?? 'auto';
      if (['aliyun', 'paraformer', 'shanghainese', 'aliyun_wu', 'aliyun_multi', 'sensevoice', 'indicconformer'].includes(rawModel) || !rawModel) {
        rawModel = 'whisper';
      }
      const streaming = rawModel === 'stream' || rawModel === 'sarvam' || rawModel === 'deepgram' || rawModel === 'zipformer';
      const backend = rawModel === 'stream' ? 'zipformer' : rawModel;
      const model = rawModel;
      // The socket may still be connecting (slow intranet / VPN). Wait for it to open before sending 'start',
      // so the FIRST click reliably starts instead of the command being silently dropped (the old two-click bug).
      const wsReady = await new Promise<boolean>((resolve) => {
        const t0 = Date.now();
        const tick = () => {
          const w = wsRef.current;
          if (w && w.readyState === WebSocket.OPEN) return resolve(true);
          if (Date.now() - t0 > 6000) return resolve(false);
          setTimeout(tick, 100);
        };
        tick();
      });
      if (!wsReady) {
        stopMic();
        setStarting(false);
        setError(t('not_connected_to_the_recording_service_yet_pl'));
        return;
      }
      send({
        cmd: 'start',
        title: opts.title ?? null,
        for_date: opts.forDate || null,
        device: opts.device ?? null,
        capture_sample_rate_hz: captureFormatRef.current.sampleRate,
        capture_channel_count: captureFormatRef.current.channels,
        loopback: dev ? dev.kind === 'loopback' : false,
        to_word: !!opts.toWord,
        only_key: !!opts.onlyKey,
        course_id: opts.courseId ?? null,
        vad: SENS[opts.sensitivity ?? 'high'],
        backend,
        streaming,
        cloud_authorized: opts.cloudAuthorized === true,
        ai_correct: !!opts.aiCorrect,
        smart_seg: opts.smartSeg !== false,   // AI smart sentence segmentation (on by default)
        separate_multi: !!opts.separateMulti, // experimental: split simultaneous speakers via GPU separation
        recognition_language: opts.recognitionLanguage || undefined,
        translate_from: opts.translateFrom ?? 'en',   // live translation source language
        translate_to: opts.translateTo ?? 'en',       // live translation target language; off when equal
        subjects: opts.subjects ?? [],        // Selected subject tags
        append_sid: opts.appendSid ?? null,   // Continue recording: keep recording onto this class
      });
    },
    [devices, send, startMic, startSystemAudio]
  );

  const stop = useCallback(() => {
    recordingRef.current = false;   // Deliberate stop: don't trigger reconnect recovery anymore
    send({ cmd: 'stop' });
    stopMic();
  }, [send, stopMic]);

  const setPausedCmd = useCallback((v: boolean) => send({ cmd: 'pause', value: v }), [send]);
  const mark = useCallback(() => send({ cmd: 'mark' }), [send]);
  const rename = useCallback((id: number, name: string) => send({ cmd: 'rename', id, name }), [send]);

  /** Let DeepSeek summarize this class. The key lives on the server; the browser can't get it and doesn't need to.
   *  Omit `which` to use the content recorded live this time; when viewing a past class, pass in that class's lines. */
  const summarize = useCallback(
    async (title?: string, which?: { ts: string; speaker: string; text: string }[], sid?: string,
           mat?: { fileIds?: string[]; auto?: boolean }, language = 'en'): Promise<AiSummary> => {
      const r = await fetch(SERVICE_ORIGIN + '/api/summarize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Token': getToken() },
        // sid lets the backend identify this class's blackboard shots and fold them into the summary
        body: JSON.stringify({
          title, lines: which ?? lines, dir: lastDir || undefined, sid: sid || liveSid || undefined, lang: language,
          // class material: explicit picks (manual mode) or auto-match against the hidden knowledge index
          file_ids: mat?.fileIds && mat.fileIds.length ? mat.fileIds : undefined,
          auto: mat?.auto || undefined,
        }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error((j as { error?: string }).error || `HTTP ${r.status}`);
      return j as AiSummary;
    },
    [lines, lastDir, liveSid]
  );

  // Reopen the mic from a tap (iOS only grants getUserMedia on a user gesture, so after the page was reloaded
  // in the background it can't come back by itself). Keeps recording into the same class -- no stop/start.
  const reopenMic = useCallback(() => {
    stopMic();
    startMic()
      .then(() => setNotice(t('microphone_reconnected_still_recording_this_c')))
      .catch((e) => setNotice(t('still_can_t_open_the_microphone') + (e instanceof Error ? e.message : String(e))));
  }, [startMic, stopMic]);
  // Recording, through the browser mic, but the mic isn't open: nothing is being captured.
  const micLost = running && !paused && usesBrowserMic && !micActive;

  return {
    connected, authFailed, running, paused, starting, micActive, deepseekReady,
    devices, defaultDevice, lines, partial, status, notice, error, lastDir, liveSid, reclustered,
    gain, setGain,
    start, stop, setPaused: setPausedCmd, mark, rename, summarize,
    audioStalled, micLost, micMuted, micSilent, localLevel, reopenMic,
  };
}
