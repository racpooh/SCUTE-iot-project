import { useState, useEffect, useRef, useCallback } from 'react';
import * as RC from 'recharts';
import {
  Activity,
  BellOff,
  BellRing,
  Check,
  CircleCheck,
  Database,
  Delete,
  DoorClosed,
  DoorOpen,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  LockOpen,
  MessageCircle,
  Network,
  Radio,
  RefreshCw,
  Ruler,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Sun,
  Thermometer,
  TriangleAlert,
  Volume2,
  VolumeX,
} from 'lucide-react';
import scuteIcon from './assets/scute-icon.png';
import NARUTO_SKELETONS from './narutoSkeletons.json';

const HAND_EDGES = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

function NarutoHandCanvas({ sign = 'TIGER', emoji = '🐯' }) {
  const cvRef = useRef(null);

  useEffect(() => {
    const cv = cvRef.current;
    if (!cv) return;
    const dpr = window.devicePixelRatio || 1;
    const W = cv.clientWidth || 640;
    const H = cv.clientHeight || 360;
    cv.width = W * dpr;
    cv.height = H * dpr;
    const ctx = cv.getContext('2d');
    ctx.scale(dpr, dpr);

    // Background & subtle grid
    ctx.fillStyle = '#141414';
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = 'rgba(255,255,255,0.05)';
    ctx.lineWidth = 1;
    const step = 32;
    for (let x = step; x < W; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, H);
      ctx.stroke();
    }
    for (let y = step; y < H; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
      ctx.stroke();
    }

    const hands = NARUTO_SKELETONS[sign] || NARUTO_SKELETONS.TIGER || [];
    const box = Math.min(W * 0.72, H * 0.78);
    const ox = (W - box) / 2;
    const oy = (H - box) / 2;

    let minX = W, maxX = 0, minY = H, maxY = 0;
    const colors = ['#ED7D27', '#F5A65B'];

    hands.forEach((lm, hIdx) => {
      const pts = lm.map(([nx, ny]) => {
        const px = ox + nx * box;
        const py = oy + ny * box;
        minX = Math.min(minX, px);
        maxX = Math.max(maxX, px);
        minY = Math.min(minY, py);
        maxY = Math.max(maxY, py);
        return [px, py];
      });

      // Bones
      ctx.strokeStyle = colors[hIdx % 2];
      ctx.lineWidth = 2.6;
      ctx.lineCap = 'round';
      for (const [a, b] of HAND_EDGES) {
        ctx.beginPath();
        ctx.moveTo(pts[a][0], pts[a][1]);
        ctx.lineTo(pts[b][0], pts[b][1]);
        ctx.stroke();
      }

      // Joints
      pts.forEach(([px, py], i) => {
        const r = [0, 4, 8, 12, 16, 20].includes(i) ? 4.5 : 3;
        ctx.beginPath();
        ctx.arc(px, py, r, 0, Math.PI * 2);
        ctx.fillStyle = '#F7F7F7';
        ctx.fill();
        ctx.strokeStyle = '#141414';
        ctx.lineWidth = 1.2;
        ctx.stroke();
      });
    });

    // Corner ROI bracket around 2-hand pose
    if (hands.length > 0) {
      const pad = 18;
      const x0 = Math.max(12, minX - pad);
      const x1 = Math.min(W - 12, maxX + pad);
      const y0 = Math.max(28, minY - pad);
      const y1 = Math.min(H - 12, maxY + pad);
      const c = 14;
      ctx.strokeStyle = '#ED7D27';
      ctx.lineWidth = 2;
      [
        [x0, y0, 1, 1],
        [x1, y0, -1, 1],
        [x0, y1, 1, -1],
        [x1, y1, -1, -1],
      ].forEach(([cx, cy, dx, dy]) => {
        ctx.beginPath();
        ctx.moveTo(cx + dx * c, cy);
        ctx.lineTo(cx, cy);
        ctx.lineTo(cx, cy + dy * c);
        ctx.stroke();
      });

      // Top ROI badge
      const label = `GUIDE / ${sign} (2-HAND)`;
      ctx.fillStyle = '#ED7D27';
      ctx.fillRect(x0, y0 - 20, 155, 20);
      ctx.fillStyle = '#141414';
      ctx.font = '600 10.5px ui-monospace, SFMono-Regular, Menlo, monospace';
      ctx.fillText(label, x0 + 6, y0 - 6);
    }
  }, [sign, emoji]);

  return <canvas ref={cvRef} className="h-full w-full block" />;
}

const LR = {
  Activity,
  BellOff,
  BellRing,
  Check,
  CircleCheck,
  Database,
  Delete,
  DoorClosed,
  DoorOpen,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  LockOpen,
  MessageCircle,
  Network,
  Radio,
  RefreshCw,
  Ruler,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Sun,
  Thermometer,
  TriangleAlert,
  Volume2,
  VolumeX,
};

function I(name, size = 16, extra = {}) {
  const Cmp = LR[name];
  if (Cmp) return <Cmp size={size} strokeWidth={1.75} {...extra} />;
  return null;
}

/* ---------- constants mirrored from backend/app/config.py ---------- */
const CFG = {
  vibration_threshold_g: 0.15,
  light_closed_threshold_pct: 10,
  parcel_distance_threshold_cm: 30,
  temp_threshold_c: 35,
  servo_lock_angle: 0,
  servo_unlock_angle: 70,
  otp_expire_seconds: 300,
  gemini_model: 'gemini-3.8-flash',
};

const T = {
  esp32: 'smartlocker/esp32/sensors',
  pi5: 'smartlocker/pi5/sensors',
  vision: 'smartlocker/vision/events',
  gesture: 'smartlocker/vision/gesture',
  cmd: 'smartlocker/esp32/actuators/cmd',
  alerts: 'smartlocker/alerts',
};

const TOPIC_META = [
  { key: 'esp32', from: 'ESP32-S3', dir: 'SUB', qos: 0, desc: 'Ultrasonic / reed / LDR / servo' },
  { key: 'pi5', from: 'Pi 5', dir: 'SUB', qos: 0, desc: 'DHT11 / MPU6050' },
  { key: 'vision', from: 'Pi Cam 3', dir: 'SUB', qos: 1, desc: 'QR / OCR scans, tamper snapshots' },
  { key: 'gesture', from: 'MediaPipe', dir: 'SUB', qos: 1, desc: 'Confirmed hand digits 0–9' },
  { key: 'cmd', from: 'FastAPI', dir: 'PUB', qos: 1, desc: 'Servo / buzzer commands' },
  { key: 'alerts', from: 'FastAPI', dir: 'PUB', qos: 1, desc: 'AlertEvent fan-out → LINE OA' },
];

/* DIGIT_MAP from gateway/pi5/hand_gesture.py — (thumb, index, middle, ring, pinky) */
const DIGIT_MAP = {
  0: [0, 0, 0, 0, 0],
  1: [0, 1, 0, 0, 0],
  2: [0, 1, 1, 0, 0],
  3: [0, 1, 1, 1, 0],
  4: [0, 1, 1, 1, 1],
  5: [1, 1, 1, 1, 1],
  6: [1, 0, 0, 0, 0],
  7: [1, 1, 0, 0, 0],
  8: [1, 1, 1, 0, 0],
  9: [1, 1, 1, 1, 0],
};

const DIGIT_HINT = [
  'Fist',
  'Index',
  'Index + middle',
  'Three, thumb in',
  'Four, thumb in',
  'Open hand',
  'Thumb only',
  'Thumb + index',
  'Thumb + 2',
  'Thumb + 3',
];

const RANGES = {
  '15m': { winLabel: '10s' },
  '1h': { winLabel: '30s' },
  '6h': { winLabel: '2m' },
  '24h': { winLabel: '10m' },
};

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const pad = (n) => String(n).padStart(2, '0');
const fmtClock = (d) => d.toLocaleTimeString('en-GB', { hour12: false, timeZone: 'Asia/Bangkok' });
const fmtMMSS = (s) => `${pad(Math.floor(s / 60))}:${pad(s % 60)}`;

function toEpochMs(isoOrMs) {
  if (!isoOrMs) return Date.now();
  if (typeof isoOrMs === 'number') return isoOrMs;
  const parsed = Date.parse(isoOrMs);
  return Number.isNaN(parsed) ? Date.now() : parsed;
}

/* ---------- small building blocks ---------- */
function Pill({ label, on, icon }) {
  return (
    <div
      className={`flex items-center gap-2 rounded-full border px-3 py-1.5 transition-colors ${
        on
          ? 'border-white/20 bg-transparent text-canvas'
          : 'border-white/15 bg-transparent text-canvas/45 line-through decoration-white/35'
      }`}
    >
      <span className={`dot ${on ? 'dot-live' : 'dot-off'}`} />
      <span className="text-canvas/70">{I(icon, 13)}</span>
      <span className="mono text-[11px] tracking-wide uppercase">{label}</span>
    </div>
  );
}

function Badge({ children, tone = 'line' }) {
  const tones = {
    line: 'border-line text-graphite bg-white',
    ink: 'border-ink bg-ink text-canvas',
    flame: 'border-flame bg-flame text-ink',
    burnt: 'border-burnt bg-burnt text-white',
    sand: 'border-sand bg-sand text-ink',
    ghost: 'border-white/25 text-white/80',
  };
  return (
    <span
      className={`mono inline-flex items-center gap-1 rounded-[3px] border px-1.5 py-[2px] text-[10px] font-semibold uppercase tracking-[.1em] ${tones[tone]}`}
    >
      {children}
    </span>
  );
}

function ModuleHead({ code, title, right, dark }) {
  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 ${
        dark ? 'border-white/10' : 'border-line'
      }`}
    >
      <div className="flex items-baseline gap-3 min-w-0">
        <span className={`mono text-[10px] tracking-[.14em] ${dark ? 'text-flame' : 'text-burnt'}`}>
          {code}
        </span>
        <h2
          className={`display text-[15px] font-bold uppercase tracking-[.04em] ${
            dark ? 'text-canvas' : 'text-ink'
          }`}
        >
          {title}
        </h2>
      </div>
      <div className="flex flex-wrap items-center gap-2">{right}</div>
    </div>
  );
}

/* ---------- KPI cards ---------- */
function Kpi({ part, title, icon, value, unit, sub, badges, hot, bar }) {
  return (
    <div
      className={`module relative flex flex-col overflow-hidden transition-colors ${
        hot ? '!border-burnt !bg-burnt text-white' : ''
      }`}
    >
      <div className="flex items-center justify-between px-3.5 pt-3">
        <span className={`label ${hot ? '!text-white/80' : ''}`}>{title}</span>
        <span className={hot ? 'text-white' : 'text-graphite'}>{I(icon, 15)}</span>
      </div>
      <div className="px-3.5 pt-2 flex items-baseline gap-1.5">
        <span className="mono text-[25px] sm:text-[30px] leading-none font-semibold tracking-tight">
          {value}
        </span>
        {unit && (
          <span className={`mono text-[13px] ${hot ? 'text-white/80' : 'text-graphite'}`}>{unit}</span>
        )}
      </div>
      <div
        className={`px-3.5 pt-1.5 mono text-[11px] ${
          hot ? 'text-white/85' : 'text-graphite'
        } min-h-[16px]`}
      >
        {sub}
      </div>
      {bar}
      <div
        className={`mt-auto flex flex-wrap items-center gap-1.5 border-t ${
          hot ? 'border-white/25' : 'border-line'
        } px-3.5 py-2`}
      >
        {badges}
        <span
          className={`ml-auto mono text-[9.5px] tracking-[.08em] uppercase ${
            hot ? 'text-white/70' : 'text-graphite/70'
          }`}
        >
          {part}
        </span>
      </div>
    </div>
  );
}

function Meter({ pct, mark, hot }) {
  return (
    <div className="px-3.5 pt-2.5 pb-3">
      <div className={`relative h-[5px] rounded-full ${hot ? 'bg-white/30' : 'bg-line'}`}>
        <div
          className={`absolute inset-y-0 left-0 rounded-full ${
            hot ? 'bg-white' : 'bg-flame'
          } transition-all duration-500`}
          style={{ width: clamp(pct, 0, 100) + '%' }}
        />
        {mark != null && (
          <div
            className={`absolute -top-1 -bottom-1 w-px ${hot ? 'bg-white' : 'bg-ink'}`}
            style={{ left: clamp(mark, 0, 100) + '%' }}
          />
        )}
      </div>
    </div>
  );
}

function FingerBits({ bits, size = 'sm', dark }) {
  const h = size === 'sm' ? [9, 13, 14, 13, 10] : [14, 20, 22, 20, 16];
  const w = size === 'sm' ? 4 : 6;
  return (
    <span className="inline-flex items-end gap-[2px]" aria-hidden="true">
      {bits.map((b, i) => (
        <span
          key={i}
          style={{ width: w, height: b ? h[i] : Math.round(h[i] * 0.35), borderRadius: 1.5 }}
          className={b ? 'bg-flame' : dark ? 'bg-white/25' : 'bg-graphite/30'}
        />
      ))}
    </span>
  );
}

/* ---------- animated 0–9 hand skeleton guide canvas ---------- */
function HandCanvas({ digit }) {
  const ref = useRef(null);
  const digitRef = useRef(digit);
  digitRef.current = digit;

  useEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const ctx = cv.getContext('2d');
    let raf;
    const t0 = performance.now();
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    function resize() {
      const r = cv.getBoundingClientRect();
      const d = window.devicePixelRatio || 1;
      cv.width = Math.round(r.width * d);
      cv.height = Math.round(r.height * d);
      ctx.setTransform(d, 0, 0, d, 0, 0);
    }
    resize();
    window.addEventListener('resize', resize);
    const ext = [0, 0, 0, 0, 0];

    function frame(now) {
      const t = (now - t0) / 1000;
      const r = cv.getBoundingClientRect();
      const W = r.width;
      const H = r.height;
      const activeDigit = digitRef.current;
      ctx.clearRect(0, 0, W, H);

      const bg = ctx.createRadialGradient(W * 0.55, H * 0.45, 10, W * 0.5, H * 0.5, Math.max(W, H) * 0.75);
      bg.addColorStop(0, '#2a2a26');
      bg.addColorStop(1, '#141414');
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, W, H);

      ctx.strokeStyle = 'rgba(236,226,210,0.05)';
      ctx.lineWidth = 1;
      for (let x = 0; x < W; x += 32) {
        ctx.beginPath();
        ctx.moveTo(x + 0.5, 0);
        ctx.lineTo(x + 0.5, H);
        ctx.stroke();
      }
      for (let y = 0; y < H; y += 32) {
        ctx.beginPath();
        ctx.moveTo(0, y + 0.5);
        ctx.lineTo(W, y + 0.5);
        ctx.stroke();
      }

      ctx.strokeStyle = 'rgba(236,226,210,0.10)';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(W * 0.06, H * 0.1, W * 0.88, H * 0.8);
      ctx.beginPath();
      ctx.moveTo(W * 0.06, H * 0.1);
      ctx.lineTo(W * 0.2, H * 0.25);
      ctx.moveTo(W * 0.94, H * 0.1);
      ctx.lineTo(W * 0.8, H * 0.25);
      ctx.moveTo(W * 0.06, H * 0.9);
      ctx.lineTo(W * 0.2, H * 0.75);
      ctx.moveTo(W * 0.94, H * 0.9);
      ctx.lineTo(W * 0.8, H * 0.75);
      ctx.stroke();
      ctx.strokeRect(W * 0.2, H * 0.25, W * 0.6, H * 0.5);

      const target = activeDigit == null ? DIGIT_MAP[7] : DIGIT_MAP[activeDigit];
      for (let i = 0; i < 5; i++) {
        ext[i] += (target[i] - ext[i]) * (reduce ? 1 : 0.18);
      }

      const s = Math.min(W, H) * 0.0042;
      const sway = reduce ? 0 : Math.sin(t * 1.3) * 4;
      const cx = W * 0.5 + sway;
      const cy = H * 0.86;
      const P = (x, y) => [cx + x * s * 10, cy - y * s * 10];
      const wrist = P(0, 0);
      const bases = [
        [-5.2, 5.5],
        [-3.0, 10.4],
        [-0.6, 11.0],
        [1.8, 10.5],
        [3.9, 9.4],
      ];
      const lens = [
        [3.4, 2.9, 2.4],
        [3.8, 2.4, 2.0],
        [4.2, 2.7, 2.2],
        [3.9, 2.5, 2.0],
        [3.1, 2.0, 1.7],
      ];
      const fingers = [];
      for (let f = 0; f < 5; f++) {
        const e = ext[f];
        const [bx, by] = bases[f];
        const base = f === 0 ? 0.9 + e * 1.5 : Math.PI / 2 + (2 - f) * 0.12;
        const step = f === 0 ? -(1 - e) * 0.55 : (1 - e) * 1.05;
        let x = bx;
        let y = by;
        let a = base;
        const chain = [P(x, y)];
        for (let k = 0; k < 3; k++) {
          a += k === 0 ? step * 0.5 : step;
          const L = lens[f][k] * (f === 0 ? 0.75 + e * 0.25 : 0.32 + e * 0.68);
          x += Math.cos(a) * L;
          y += Math.sin(a) * L;
          chain.push(P(x, y));
        }
        fingers.push(chain);
      }

      ctx.strokeStyle = 'rgba(237,125,39,0.9)';
      ctx.lineWidth = 2.2;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(...wrist);
      [1, 2, 3, 4].forEach((f) => ctx.lineTo(...fingers[f][0]));
      ctx.lineTo(...wrist);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(...wrist);
      ctx.lineTo(...fingers[0][0]);
      ctx.lineTo(...fingers[1][0]);
      ctx.stroke();

      fingers.forEach((ch, f) => {
        ctx.strokeStyle = target[f] ? '#ED7D27' : 'rgba(236,226,210,0.55)';
        ctx.beginPath();
        ctx.moveTo(...ch[0]);
        ch.slice(1).forEach((p) => ctx.lineTo(...p));
        ctx.stroke();
      });

      const all = [wrist, ...fingers.flat()];
      all.forEach((p, i) => {
        ctx.fillStyle = '#F7F7F7';
        ctx.beginPath();
        ctx.arc(p[0], p[1], i === 0 ? 4 : 3, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = '#141414';
        ctx.lineWidth = 1;
        ctx.stroke();
      });

      const xs = all.map((p) => p[0]);
      const ys = all.map((p) => p[1]);
      const x0 = Math.min(...xs) - 18;
      const x1 = Math.max(...xs) + 18;
      const y0 = Math.min(...ys) - 18;
      const y1 = Math.max(...ys) + 10;
      ctx.strokeStyle = 'rgba(237,125,39,0.85)';
      ctx.lineWidth = 1.5;
      const c = 12;
      [
        [x0, y0, 1, 1],
        [x1, y0, -1, 1],
        [x0, y1, 1, -1],
        [x1, y1, -1, -1],
      ].forEach(([x, y, dx, dy]) => {
        ctx.beginPath();
        ctx.moveTo(x + dx * c, y);
        ctx.lineTo(x, y);
        ctx.lineTo(x, y + dy * c);
        ctx.stroke();
      });
      ctx.fillStyle = '#ED7D27';
      ctx.fillRect(x0, y0 - 18, 108, 16);
      ctx.fillStyle = '#141414';
      ctx.font = '600 10px "JetBrains Mono", monospace';
      ctx.fillText(`GUIDE / DIGIT ${activeDigit ?? 7}`, x0 + 5, y0 - 6);

      if (!reduce) {
        const sy = (t * 60) % H;
        ctx.fillStyle = 'rgba(237,125,39,0.05)';
        ctx.fillRect(0, sy, W, 2);
      }
      raf = requestAnimationFrame(frame);
    }

    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', resize);
    };
  }, []);

  return (
    <canvas
      ref={ref}
      className="absolute inset-0 h-full w-full"
      aria-label="Interactive 0-9 hand gesture pose guide"
    />
  );
}

/* ---------- servo gauge ---------- */
function ServoGauge({ angle }) {
  const cx = 110;
  const cy = 104;
  const R = 86;
  const toXY = (deg, r) => {
    const a = Math.PI - (deg / 180) * Math.PI;
    return [cx + Math.cos(a) * r, cy - Math.sin(a) * r];
  };
  const [nx, ny] = toXY(angle, R - 14);
  const ticks = [];
  for (let d = 0; d <= 180; d += 15) {
    const [x1, y1] = toXY(d, R);
    const [x2, y2] = toXY(d, R - (d % 45 === 0 ? 10 : 5));
    ticks.push(
      <line key={d} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#41423A" strokeWidth={d % 45 === 0 ? 1.5 : 1} />,
    );
  }
  const arc = (a0, a1, r) => {
    const [x0, y0] = toXY(a0, r);
    const [x1, y1] = toXY(a1, r);
    return `M ${x0} ${y0} A ${r} ${r} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${x1} ${y1}`;
  };
  const [ux, uy] = toXY(70, R + 12);
  return (
    <svg
      viewBox="0 0 220 124"
      className="w-full max-w-[260px]"
      role="img"
      aria-label={`Servo at ${angle} degrees`}
    >
      <path d={arc(0, 180, R)} fill="none" stroke="#DCDAD3" strokeWidth="6" />
      {angle > 0 && <path d={arc(0, Math.max(0.5, angle), R)} fill="none" stroke="#ED7D27" strokeWidth="6" />}
      {ticks}
      <line
        x1={ux}
        y1={uy}
        x2={toXY(70, R + 2)[0]}
        y2={toXY(70, R + 2)[1]}
        stroke="#D9641E"
        strokeWidth="2"
      />
      <text x={ux + 2} y={uy - 3} fontFamily="JetBrains Mono" fontSize="8.5" fill="#D9641E">
        70° OPEN
      </text>
      <text x={cx - R - 2} y={cy + 14} fontFamily="JetBrains Mono" fontSize="9" fill="#41423A">
        0°
      </text>
      <text x={cx + R - 18} y={cy + 14} fontFamily="JetBrains Mono" fontSize="9" fill="#41423A">
        180°
      </text>
      <line
        x1={cx}
        y1={cy}
        x2={nx}
        y2={ny}
        stroke="#141414"
        strokeWidth="3"
        strokeLinecap="round"
        style={{ transition: 'all .35s cubic-bezier(.3,1.4,.5,1)' }}
      />
      <circle cx={cx} cy={cy} r="7" fill="#141414" />
      <circle cx={cx} cy={cy} r="2.5" fill="#ED7D27" />
    </svg>
  );
}

/* ---------- charts ---------- */
const AXIS = { stroke: '#DCDAD3', tickLine: false };
function fmtTick(range) {
  return (t) => {
    const d = new Date(t);
    const o = { timeZone: 'Asia/Bangkok', hour12: false, hour: '2-digit', minute: '2-digit' };
    if (range === '15m') o.second = '2-digit';
    return d.toLocaleTimeString('en-GB', o);
  };
}

function ChartCard({ code, title, unitNote, children, legend }) {
  return (
    <div className="module flex min-w-0 flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
        <div className="flex items-baseline gap-2">
          <span className="mono text-[10px] tracking-[.14em] text-burnt">{code}</span>
          <span className="display text-[13px] font-bold uppercase tracking-[.04em]">{title}</span>
        </div>
        <div className="flex items-center gap-3">{legend}</div>
      </div>
      <div className="h-[210px] px-1 pt-3 pb-1">{children}</div>
      <div className="border-t border-line px-4 py-2 mono text-[10px] text-graphite">{unitNote}</div>
    </div>
  );
}

function Key({ color, label, dashed }) {
  return (
    <span className="flex items-center gap-1.5 mono text-[10px] uppercase tracking-wider text-graphite">
      <span style={{ width: 14, height: 0, borderTop: `2px ${dashed ? 'dashed' : 'solid'} ${color}` }} />
      {label}
    </span>
  );
}

function TipBox({ active, payload, label, range }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="rounded border border-ink bg-white px-2.5 py-2 mono text-[11px] shadow-sm">
      <div className="mb-1 text-graphite">
        {new Date(label).toLocaleString('en-GB', {
          timeZone: 'Asia/Bangkok',
          hour12: false,
          month: 'short',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          second: range === '15m' ? '2-digit' : undefined,
        })}
      </div>
      {payload.map((p) => (
        <div key={p.dataKey} className="flex items-center gap-2">
          <span
            style={{ width: 8, height: 8, background: p.color, display: 'inline-block', borderRadius: 2 }}
          />
          <span className="text-graphite">{p.name}</span>
          <span className="ml-auto pl-3 font-semibold">
            {p.value}
            {p.unit || ''}
          </span>
        </div>
      ))}
    </div>
  );
}

/* ================= LIVE PRODUCTION SCUTE APP ================= */
function App() {
  const [now, setNow] = useState(new Date());
  const [wsConnected, setWsConnected] = useState(false);
  const [conn, setConn] = useState({
    mqtt: false,
    influx: false,
    gemini: false,
    line: false,
  });

  const [esp, setEsp] = useState({
    distance_cm: 0,
    parcel_present: false,
    door_open: false,
    ldr_raw: 0,
    light_pct: 0,
    lock_state: 'locked',
    servo_angle: 0,
    led_on: false,
    hasData: false,
  });

  const [pi, setPi] = useState({
    temp_c: 0,
    humidity_pct: 0,
    vibration_g: 0,
    tamper_detected: false,
    hasData: false,
  });

  const [thresholds, setThresholds] = useState({
    temp_threshold_c: CFG.temp_threshold_c,
    vibration_threshold_g: CFG.vibration_threshold_g,
    perishable_mode: false,
    fragile_mode: false,
  });

  const [buzzer, setBuzzer] = useState('off');
  const [sliderAngle, setSliderAngle] = useState(0);
  const [draggingSlider, setDraggingSlider] = useState(false);
  const [cmdBusy, setCmdBusy] = useState(false);
  const [lastCmd, setLastCmd] = useState(null);

  const [otp, setOtp] = useState({
    active: false,
    mode: 'naruto',
    required_length: 3,
    code: null,
    code_items: [],
    entered_digits: '',
    entered_items: [],
    status: 'idle',
    expires_at: null,
    last_detected_digit: null,
    last_detected_sign: null,
    last_detected_emoji: null,
    line_sent: false,
    parcel_info: '',
  });
  const [showCode, setShowCode] = useState(false);
  const [lineStatusMsg, setLineStatusMsg] = useState('');

  const [hasLiveCam, setHasLiveCam] = useState(false);
  const camImgRef = useRef(null);
  const camFpsBadgeRef = useRef(null);
  const camFpsHudRef = useRef(null);
  const lastCamSrcRef = useRef('');
  const [vision, setVision] = useState(null);
  const [camView, setCamView] = useState('live'); // 'live' | 'guide'
  const [guideDigit, setGuideDigit] = useState(7);
  const [guideSign, setGuideSign] = useState('TIGER');

  const [stats, setStats] = useState({
    esp32: 0,
    pi5: 0,
    vision: 0,
    gesture: 0,
    cmd: 0,
    alerts: 0,
  });
  const [rates, setRates] = useState({});
  const [lastMsg, setLastMsg] = useState({});
  const [flashKey, setFlashKey] = useState({});
  const rateBuf = useRef({});

  const [range, setRange] = useState('1h');
  const [historySource, setHistorySource] = useState('influxdb');
  const [histPi5, setHistPi5] = useState([]);
  const [histEsp32, setHistEsp32] = useState([]);
  const [loadingHist, setLoadingHist] = useState(false);

  const [alerts, setAlerts] = useState([]);
  const [feedFilter, setFeedFilter] = useState('all');

  const recordTopicActivity = useCallback((key, payload) => {
    const t = Date.now();
    (rateBuf.current[key] = rateBuf.current[key] || []).push(t);
    if (payload) setLastMsg((m) => ({ ...m, [key]: { payload, at: t } }));
    setFlashKey((f) => ({ ...f, [key]: (f[key] || 0) + 1 }));
  }, []);

  const applyInitState = useCallback((data) => {
    if (!data) return;
    setConn({
      mqtt: Boolean(data.mqtt_connected),
      influx: Boolean(data.influx_connected),
      gemini: Boolean(data.gemini_configured),
      line: Boolean(data.line_configured),
    });
    if (data.esp32) {
      setEsp({ ...data.esp32, hasData: true });
      setSliderAngle(data.esp32.servo_angle ?? 0);
    }
    if (data.pi5) {
      setPi({ ...data.pi5, hasData: true });
    }
    if (data.latest_vision) {
      setVision(data.latest_vision);
    }
    if (data.hand_otp) {
      setOtp(data.hand_otp);
    }
    if (data.active_thresholds) {
      setThresholds((prev) => ({ ...prev, ...data.active_thresholds }));
    }
    if (data.topic_stats) {
      setStats({
        esp32: data.topic_stats[T.esp32] || 0,
        pi5: data.topic_stats[T.pi5] || 0,
        vision: data.topic_stats[T.vision] || 0,
        gesture: data.topic_stats[T.gesture] || 0,
        cmd: data.topic_stats[T.cmd] || 0,
        alerts: data.topic_stats[T.alerts] || 0,
      });
    }
    if (Array.isArray(data.recent_alerts)) {
      setAlerts(data.recent_alerts);
    }
  }, []);

  const fetchState = useCallback(async () => {
    try {
      const res = await fetch('/api/state');
      if (res.ok) {
        const data = await res.json();
        applyInitState(data);
      }
    } catch (e) {
      console.error('fetchState error:', e);
    }
  }, [applyInitState]);

  const fetchHistory = useCallback(
    async (r = range) => {
      setLoadingHist(true);
      try {
        const res = await fetch(`/api/history?range=${r}`);
        if (res.ok) {
          const data = await res.json();
          setHistorySource(data.source || 'influxdb');
          const piRows = (data.series?.pi5 || []).map((row) => ({
            t: toEpochMs(row.time),
            temp: row.temp_c ?? null,
            hum: row.humidity_pct ?? null,
            vib: row.vibration_g ?? null,
          }));
          const espRows = (data.series?.esp32 || []).map((row) => ({
            t: toEpochMs(row.time),
            dist: row.distance_cm ?? null,
            light: row.light_pct ?? null,
          }));
          setHistPi5(piRows);
          setHistEsp32(espRows);
        }
      } catch (e) {
        console.error('fetchHistory error:', e);
      } finally {
        setLoadingHist(false);
      }
    },
    [range],
  );

  // 1-second clock + rolling 10s MQTT rate calculation
  useEffect(() => {
    const id = setInterval(() => {
      const t = Date.now();
      setNow(new Date(t));
      const nextRates = {};
      Object.keys(rateBuf.current).forEach((k) => {
        rateBuf.current[k] = rateBuf.current[k].filter((x) => t - x < 10000);
        nextRates[k] = rateBuf.current[k].length / 10;
      });
      setRates(nextRates);
    }, 1000);
    return () => clearInterval(id);
  }, []);

  // Initial fetch + periodic historical refresh
  useEffect(() => {
    fetchState();
    fetchHistory(range);
    const id = setInterval(() => fetchHistory(range), 15000);
    return () => clearInterval(id);
  }, [fetchState, fetchHistory, range]);

  // Real-time WebSocket (/ws/live)
  useEffect(() => {
    let ws;
    let reconnectTimer;
    const connect = () => {
      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
      ws = new WebSocket(`${proto}://${window.location.host}/ws/live`);
      ws.onopen = () => {
        setWsConnected(true);
        fetchState();
      };
      ws.onclose = () => {
        setWsConnected(false);
        reconnectTimer = setTimeout(connect, 2500);
      };
      ws.onerror = () => ws.close();
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === 'init') {
            applyInitState(msg.data);
          } else if (msg.type === 'esp32_sensors') {
            setEsp({ ...msg.data, hasData: true });
            setDraggingSlider((dragging) => {
              if (!dragging && msg.data.servo_angle != null) {
                setSliderAngle(msg.data.servo_angle);
              }
              return dragging;
            });
            setStats((s) => ({ ...s, esp32: s.esp32 + 1 }));
            recordTopicActivity('esp32', msg.data);
          } else if (msg.type === 'pi5_sensors') {
            setPi({ ...msg.data, hasData: true });
            setStats((s) => ({ ...s, pi5: s.pi5 + 1 }));
            recordTopicActivity('pi5', msg.data);
          } else if (msg.type === 'camera_preview') {
            const b64 = msg.data?.image_b64;
            if (b64) {
              const src = `data:image/jpeg;base64,${b64}`;
              lastCamSrcRef.current = src;
              if (camImgRef.current) {
                camImgRef.current.src = src;
              }
              const fpsVal = Number(msg.data?.fps ?? 0).toFixed(1);
              if (camFpsBadgeRef.current) {
                camFpsBadgeRef.current.textContent = `Live / ${fpsVal} FPS`;
              }
              if (camFpsHudRef.current) {
                camFpsHudRef.current.textContent = `STREAM LIVE / ${fpsVal} FPS`;
              }
              setHasLiveCam((prev) => (prev ? prev : true));
            }
          } else if (msg.type === 'vision_event') {
            setVision(msg.data);
            setStats((s) => ({ ...s, vision: s.vision + 1 }));
            recordTopicActivity('vision', {
              qr: msg.data.qr_data,
              fps: msg.data.fps,
              authorized: msg.data.authorized,
            });
            fetchState();
          } else if (msg.type === 'hand_otp') {
            setOtp(msg.data);
            setStats((s) => ({ ...s, gesture: s.gesture + 1 }));
            recordTopicActivity('gesture', {
              digit: msg.data.last_detected_digit,
              entered: msg.data.entered_digits,
              status: msg.data.status,
            });
          } else if (msg.type === 'actuator_cmd') {
            setLastCmd(msg.data);
            if (msg.data.buzzer) {
              setBuzzer(msg.data.buzzer);
              if (msg.data.buzzer !== 'off' && msg.data.buzzer !== 'alarm') {
                setTimeout(() => setBuzzer((b) => (b === msg.data.buzzer ? 'off' : b)), 2200);
              }
            }
            setStats((s) => ({ ...s, cmd: s.cmd + 1 }));
            recordTopicActivity('cmd', msg.data);
          } else if (msg.type === 'alert') {
            setAlerts((prev) => [msg.data, ...prev].slice(0, 50));
            setStats((s) => ({ ...s, alerts: s.alerts + 1 }));
            recordTopicActivity('alerts', {
              severity: msg.data.severity,
              category: msg.data.category,
              title: msg.data.title,
            });
          } else if (msg.type === 'system_status') {
            setConn((prev) => ({
              ...prev,
              mqtt: msg.data.mqtt_connected ?? prev.mqtt,
            }));
          }
        } catch (e) {
          console.error('WS parse error:', e);
        }
      };
    };
    connect();
    return () => {
      clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [applyInitState, fetchState, recordTopicActivity]);

  /* --- real backend API actions --- */
  const sendCmd = async (payload) => {
    setCmdBusy(true);
    try {
      const res = await fetch('/api/actuators', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const data = await res.json();
        setLastCmd(data.command || payload);
      }
    } finally {
      setCmdBusy(false);
    }
  };

  const genOtp = async () => {
    const res = await fetch('/api/otp/generate', { method: 'POST' });
    if (res.ok) {
      const data = await res.json();
      setOtp(data);
      setLineStatusMsg(data.line_sent ? 'OTP pushed to LINE OA!' : 'OTP generated (configure LINE keys in .env to push)');
    }
  };

  const clearDigits = async () => {
    const res = await fetch('/api/otp/clear', { method: 'POST' });
    if (res.ok) {
      const data = await res.json();
      setOtp(data);
    }
  };

  const switchOtpMode = async (newMode) => {
    const res = await fetch('/api/otp/mode', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: newMode }),
    });
    if (res.ok) {
      const data = await res.json();
      setOtp(data);
      setLineStatusMsg(
        newMode === 'naruto'
          ? 'Switched to Naruto 3-Sign Jutsu Mode (Pi 5 synced)'
          : 'Switched to 4-Digit PIN Backup Mode (Pi 5 synced)'
      );
    }
  };

  const testLine = async () => {
    setLineStatusMsg('Sending test push to LINE OA...');
    const res = await fetch('/api/line/test', { method: 'POST' });
    if (res.ok) {
      const data = await res.json();
      setLineStatusMsg(data.ok ? 'LINE OA push delivered (200 OK)!' : `LINE OA: ${data.detail}`);
    }
  };

  /* --- derived values --- */
  const locked = esp.lock_state === 'locked';
  const sealed = esp.hasData && locked && !esp.door_open && esp.light_pct < CFG.light_closed_threshold_pct;
  const occupied = esp.hasData && esp.distance_cm < CFG.parcel_distance_threshold_cm;
  const vibThreshold = thresholds.vibration_threshold_g || CFG.vibration_threshold_g;
  const tempThreshold = thresholds.temp_threshold_c || CFG.temp_threshold_c;
  const vibHot = pi.hasData && pi.vibration_g >= vibThreshold;
  const tempHot = pi.hasData && pi.temp_c >= tempThreshold;

  const remaining =
    otp.active && otp.expires_at
      ? Math.max(0, Math.floor(otp.expires_at - now.getTime() / 1000))
      : otp.status === 'idle'
        ? CFG.otp_expire_seconds
        : 0;

  const liveFps = vision?.fps ?? 0;
  const otpMode = otp.mode || 'naruto';
  const isNaruto = otpMode === 'naruto';
  const detectedDigit = otp.last_detected_digit;
  const detectedSign = otp.last_detected_sign;
  const enteredStr = otp.entered_digits || '';
  const enteredItems = otp.entered_items || [];
  const codeItems = otp.code_items || [];
  const NARUTO_LEGEND = [
    { sign: 'DRAGON', emoji: '🐉' },
    { sign: 'TIGER', emoji: '🐯' },
    { sign: 'DOG', emoji: '🐶' },
    { sign: 'RAT', emoji: '🐭' },
    { sign: 'RAM', emoji: '🐏' },
    { sign: 'HORSE', emoji: '🐴' },
    { sign: 'MONKEY', emoji: '🐒' },
    { sign: 'BIRD', emoji: '🐦' },
    { sign: 'OX', emoji: '🐂' },
    { sign: 'SERPENT', emoji: '🐍' },
    { sign: 'HARE', emoji: '🐰' },
    { sign: 'BOAR', emoji: '🐗' },
  ];

  const feedShown = alerts.filter((a) => {
    if (feedFilter === 'all') return true;
    if (feedFilter === 'line') {
      return (
        a.severity === 'critical' ||
        a.category === 'sealed_locked' ||
        a.category === 'hand_otp_verified' ||
        a.category === 'hand_otp_wrong'
      );
    }
    return a.severity !== 'info';
  });

  /* ================= RENDER ================= */
  return (
    <div className="min-h-screen">
      {/* Dark Hero Top Header */}
      <header
        className="sticky z-30 border-b border-ink bg-ink text-canvas"
        style={{ top: 'env(safe-area-inset-top, 0px)' }}
      >
        <div className="wrap mx-auto flex max-w-[1480px] flex-wrap items-center gap-x-6 gap-y-3 py-3">
          <div className="flex items-center gap-3 min-w-0">
            <img
              src={scuteIcon}
              width="44"
              height="44"
              alt="SCUTE turtle-shell logo"
              className="h-11 w-11 flex-none"
            />
            <div className="min-w-0">
              <div className="flex items-baseline gap-2">
                <span className="display text-[24px] font-extrabold leading-none tracking-[.12em]">
                  SCUTE
                </span>
                <span className="mono text-[10px] text-flame tracking-[.14em]">v1.0 / LOCKER-01</span>
              </div>
              <div className="mono mt-1 text-[10.5px] tracking-[.06em] text-canvas/60 truncate">
                Security Cube Using Touchless Entry
                <span className="ml-2 border-l border-white/25 pl-2">2110575 IoT</span>
              </div>
            </div>
          </div>

          <div className="flex flex-1 flex-wrap items-center justify-end gap-2">
            <Pill label="Live WS" icon="Radio" on={wsConnected} />
            <Pill label="MQTT Broker" icon="Network" on={conn.mqtt} />
            <Pill label="InfluxDB" icon="Database" on={conn.influx} />
            <Pill label="Gemini 3.8 AI" icon="Sparkles" on={conn.gemini} />
            <Pill label="LINE OA" icon="MessageCircle" on={conn.line} />
            <div className="hidden md:flex items-center gap-2 border-l border-white/15 pl-3 ml-1">
              <span className="mono text-[18px] font-medium tracking-wider">{fmtClock(now)}</span>
              <span className="mono text-[9.5px] text-canvas/50 leading-tight">
                ICT
                <br />
                UTC+7
              </span>
            </div>
          </div>
        </div>
      </header>

      <main className="wrap mx-auto flex max-w-[1480px] flex-col gap-4 py-4">
        {/* 6 Real-Time Telemetry KPI Cards */}
        <section
          aria-label="Real-time telemetry"
          className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6"
        >
          <Kpi
            part="MG90S / GPIO4"
            title="Lock"
            icon={locked ? 'Lock' : 'LockOpen'}
            value={esp.hasData ? (locked ? 'LOCKED' : 'UNLOCKED') : '--'}
            sub={
              esp.hasData
                ? `Servo ${esp.servo_angle}° / ${locked ? 'bolt engaged' : 'bolt retracted'}`
                : 'Waiting for ESP32-S3'
            }
            badges={
              <Badge tone={locked ? 'ink' : 'flame'}>
                {esp.hasData ? `${esp.servo_angle}°` : '--'}
              </Badge>
            }
          />

          <Kpi
            part="KY-021 REED"
            title="Door"
            icon={esp.door_open ? 'DoorOpen' : 'DoorClosed'}
            value={esp.hasData ? (esp.door_open ? 'OPEN' : 'CLOSED') : '--'}
            hot={esp.hasData && esp.door_open && locked}
            sub={
              !esp.hasData
                ? 'Waiting for ESP32-S3'
                : esp.door_open
                  ? locked
                    ? 'Opened while locked'
                    : 'Open / 30 s timeout'
                  : 'Magnet aligned'
            }
            badges={
              sealed ? (
                <Badge tone="flame">
                  {I('ShieldCheck', 11)} Sealed
                </Badge>
              ) : (
                <Badge>{esp.hasData ? 'Not sealed' : 'Offline'}</Badge>
              )
            }
          />

          <Kpi
            part="HC-SR04"
            title="Distance"
            icon="Ruler"
            value={esp.hasData ? esp.distance_cm.toFixed(1) : '--'}
            unit={esp.hasData ? 'cm' : ''}
            sub={`Threshold < ${CFG.parcel_distance_threshold_cm} cm`}
            bar={
              <Meter
                pct={esp.hasData ? (esp.distance_cm / 60) * 100 : 0}
                mark={(CFG.parcel_distance_threshold_cm / 60) * 100}
              />
            }
            badges={
              <Badge tone={occupied ? 'ink' : 'line'}>
                {esp.hasData ? (occupied ? 'Occupied' : 'Empty') : 'Waiting'}
              </Badge>
            }
          />

          <Kpi
            part="LDR / ADC1"
            title="Light"
            icon="Sun"
            value={esp.hasData ? Math.round(esp.light_pct) : '--'}
            unit={esp.hasData ? '%' : ''}
            sub={esp.hasData ? `ADC raw ${esp.ldr_raw} / 4095` : 'ESP32 GPIO1'}
            bar={<Meter pct={esp.hasData ? esp.light_pct : 0} mark={CFG.light_closed_threshold_pct} />}
            badges={
              <Badge tone={esp.light_pct < CFG.light_closed_threshold_pct ? 'line' : 'sand'}>
                {esp.hasData ? (esp.light_pct < CFG.light_closed_threshold_pct ? 'Dark < 10%' : 'Lit') : '--'}
              </Badge>
            }
          />

          <Kpi
            part="DHT11 / GPIO4"
            title="Temp / Humidity"
            icon="Thermometer"
            hot={tempHot}
            value={pi.hasData ? pi.temp_c.toFixed(1) : '--'}
            unit={pi.hasData ? '°C' : ''}
            sub={
              pi.hasData
                ? `${pi.humidity_pct.toFixed(0)} % RH / alert ≥ ${tempThreshold} °C`
                : 'Waiting for Pi 5'
            }
            bar={<Meter pct={pi.hasData ? pi.humidity_pct : 0} hot={tempHot} />}
            badges={
              <Badge tone={tempHot ? 'ink' : 'line'}>
                {pi.hasData ? (tempHot ? 'Too hot' : 'Normal') : 'Waiting'}
              </Badge>
            }
          />

          <Kpi
            part="MPU6050 / I2C 0x68"
            title="Vibration"
            icon="Activity"
            hot={vibHot}
            value={pi.hasData ? pi.vibration_g.toFixed(3) : '--'}
            unit={pi.hasData ? 'g' : ''}
            sub={`Threshold ${vibThreshold.toFixed(2)} g`}
            bar={
              <Meter
                pct={pi.hasData ? (pi.vibration_g / 0.4) * 100 : 0}
                mark={(vibThreshold / 0.4) * 100}
                hot={vibHot}
              />
            }
            badges={
              <Badge tone={vibHot ? 'ink' : 'line'}>
                {pi.hasData ? (vibHot ? 'Tamper' : 'Still') : 'Waiting'}
              </Badge>
            }
          />
        </section>

        {/* Main 2-Column Control Grid */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
          {/* Left Column: Live Camera + Gemini AI */}
          <div className="flex min-w-0 flex-col gap-4">
            {/* CAM-01 Live Pi Camera 3 Feed + Interactive 0–9 Hand Pose Guide */}
            <div className="overflow-hidden rounded-md border border-ink bg-ink text-canvas">
              <ModuleHead
                dark
                code="CAM-01"
                title={camView === 'guide' ? 'Hand Gesture 0–9 / Pose Guide' : 'Pi Camera 3 / Live Feed'}
                right={
                  <>
                    <div className="flex overflow-hidden rounded border border-white/25">
                      <button
                        type="button"
                        onClick={() => setCamView('live')}
                        className={`mono px-2.5 py-1 text-[10px] uppercase tracking-wider transition-colors ${
                          camView === 'live' ? 'bg-flame text-ink font-semibold' : 'bg-transparent text-canvas/75 hover:text-canvas'
                        }`}
                      >
                        Live Cam
                      </button>
                      <button
                        type="button"
                        onClick={() => setCamView('guide')}
                        className={`mono border-l border-white/25 px-2.5 py-1 text-[10px] uppercase tracking-wider transition-colors ${
                          camView === 'guide' ? 'bg-flame text-ink font-semibold' : 'bg-transparent text-canvas/75 hover:text-canvas'
                        }`}
                      >
                        {isNaruto ? '12-Sign Guide' : '0–9 Guide'}
                      </button>
                    </div>
                    <Badge tone={hasLiveCam ? 'flame' : 'ghost'}>
                      <span
                        className={`dot ${hasLiveCam ? 'bg-ink blink' : 'dot-off'}`}
                        style={{ width: 6, height: 6 }}
                      />
                      <span ref={camFpsBadgeRef}>
                        {hasLiveCam ? `Live / ${Number(liveFps).toFixed(1)} FPS` : 'Cam Standby'}
                      </span>
                    </Badge>
                    <Badge tone="ghost">MediaPipe Hands</Badge>
                  </>
                }
              />

              <div className="relative aspect-[4/3] sm:aspect-video w-full max-w-full bg-[#141414] flex items-center justify-center overflow-hidden">
                <img
                  ref={camImgRef}
                  src={lastCamSrcRef.current || undefined}
                  alt="Live Pi Camera 3 Feed"
                  className={`h-full w-full object-cover ${camView === 'live' && hasLiveCam ? 'block' : 'hidden'}`}
                />
                {!(camView === 'live' && hasLiveCam) && (
                  isNaruto ? (
                    <NarutoHandCanvas
                      sign={camView === 'guide' ? guideSign : (detectedSign || guideSign)}
                      emoji={
                        NARUTO_LEGEND.find((x) => x.sign === (camView === 'guide' ? guideSign : (detectedSign || guideSign)))?.emoji || '🐯'
                      }
                    />
                  ) : (
                    <HandCanvas digit={camView === 'guide' ? guideDigit : (detectedDigit ?? guideDigit)} />
                  )
                )}

                {/* HUD Top Left */}
                <div className="pointer-events-none absolute left-3 top-3 hidden sm:block rounded bg-ink/70 px-2.5 py-1.5 mono text-[10.5px] leading-[1.6] text-canvas/85 backdrop-blur-sm">
                  <div>CAM0 / IMX708 / {fmtClock(now)}</div>
                  <div ref={camFpsHudRef}>
                    {camView === 'guide'
                      ? isNaruto
                        ? 'INTERACTIVE 12-SIGN JUTSU SKELETON GUIDE'
                        : 'INTERACTIVE 0–9 POSE GUIDE'
                      : hasLiveCam
                        ? `STREAM LIVE / ${Number(liveFps).toFixed(1)} FPS`
                        : 'CAMERA STANDBY — SHOWING POSE GUIDE'}
                  </div>
                </div>

                {/* HUD Top Right */}
                <div className="pointer-events-none absolute right-3 top-3 rounded bg-ink/70 px-2.5 py-1.5 text-right mono text-[10.5px] text-canvas/85 backdrop-blur-sm">
                  <div>
                    {otp.active ? (
                      <span className="text-flame font-semibold">OTP ACTIVE / {fmtMMSS(remaining)}</span>
                    ) : (
                      'OTP IDLE / READY'
                    )}
                  </div>
                  <div>
                    {esp.door_open ? 'DOOR OPEN' : 'DOOR CLOSED'} / {locked ? 'LOCKED' : 'UNLOCKED'}
                  </div>
                </div>

                {/* HUD Bottom: Naruto 2-Hand Sign or PIN-4 Digit */}
                {isNaruto ? (() => {
                  const shownSign = camView === 'guide' ? guideSign : (detectedSign || guideSign);
                  const signObj = NARUTO_LEGEND.find((x) => x.sign === shownSign) || NARUTO_LEGEND[1];
                  return (
                    <div className="pointer-events-none absolute bottom-3 left-3 right-3 flex flex-wrap items-end justify-between gap-3">
                      <div className="rounded border border-white/15 bg-ink/80 px-3 py-2 backdrop-blur-sm">
                        <div className="mono text-[9.5px] tracking-[.14em] text-canvas/60">
                          {camView === 'guide' ? 'NARUTO SKELETON GUIDE' : 'DETECTED JUTSU'}
                        </div>
                        <div className="flex items-center gap-2.5 mt-0.5">
                          <span className="text-[28px] leading-none">{signObj.emoji}</span>
                          <div className="flex flex-col">
                            <span className="mono text-[18px] font-semibold leading-tight text-flame">
                              {signObj.sign}
                            </span>
                            <span className="mono text-[9.5px] text-canvas/70">
                              2-Hand MediaPipe MLP • hold 0.9s / 2.5s gap
                            </span>
                          </div>
                        </div>
                      </div>
                      <div className="hidden sm:block rounded bg-ink/70 px-2.5 py-1.5 mono text-[10px] text-canvas/70 text-right backdrop-blur-sm">
                        MODE: NARUTO 3-SIGN<br />
                        12 CLASSES • 99.5% ACC
                      </div>
                    </div>
                  );
                })() : (() => {
                  const shownDigit = camView === 'guide' ? guideDigit : (detectedDigit ?? guideDigit);
                  return (
                    <div className="pointer-events-none absolute bottom-3 left-3 right-3 flex flex-wrap items-end justify-between gap-3">
                      <div className="rounded border border-white/15 bg-ink/80 px-3 py-2 backdrop-blur-sm">
                        <div className="mono text-[9.5px] tracking-[.14em] text-canvas/60">
                          {camView === 'guide' ? 'GUIDE POSE' : 'HAND DIGIT'}
                        </div>
                        <div className="flex items-center gap-3 mt-0.5">
                          <span className="mono text-[34px] font-semibold leading-none text-flame">
                            {shownDigit}
                          </span>
                          <div className="flex flex-col gap-1">
                            <FingerBits bits={DIGIT_MAP[shownDigit]} size="lg" dark />
                            <span className="mono text-[9.5px] text-canvas/70">
                              {DIGIT_HINT[shownDigit]} • hold 0.9s / 2.5s gap
                            </span>
                          </div>
                        </div>
                      </div>

                      <div className="hidden sm:block rounded bg-ink/70 px-2.5 py-1.5 mono text-[10px] text-canvas/70 text-right backdrop-blur-sm">
                        T I M R P<br />
                        {DIGIT_MAP[shownDigit].join(' ')}
                      </div>
                    </div>
                  );
                })()}
              </div>

              {/* Interactive Pose Guide Bar (12 Naruto Signs or 0–9 Backup) */}
              <div className="flex flex-wrap items-center gap-1.5 border-t border-white/10 px-4 py-2.5">
                <span className="mono text-[10px] tracking-[.12em] text-canvas/60 mr-1">
                  {isNaruto ? 'JUTSU GUIDE' : 'POSE GUIDE'}
                </span>
                {isNaruto
                  ? NARUTO_LEGEND.map(({ sign, emoji }) => (
                      <button
                        key={sign}
                        type="button"
                        onClick={() => {
                          setGuideSign(sign);
                          setCamView('guide');
                        }}
                        className={`mono flex items-center gap-1 rounded border px-2 py-1 text-[10.5px] transition-colors ${
                          camView === 'guide' && guideSign === sign
                            ? 'border-flame bg-flame text-ink font-semibold'
                            : 'border-white/20 text-canvas hover:border-flame hover:text-flame'
                        }`}
                      >
                        <span>{emoji}</span>
                        <span>{sign}</span>
                      </button>
                    ))
                  : [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((d) => (
                      <button
                        key={d}
                        type="button"
                        onClick={() => {
                          setGuideDigit(d);
                          setCamView('guide');
                        }}
                        className={`mono h-8 w-8 rounded border text-[13px] transition-colors ${
                          camView === 'guide' && guideDigit === d
                            ? 'border-flame bg-flame text-ink font-semibold'
                            : 'border-white/20 text-canvas hover:border-flame hover:text-flame'
                        }`}
                      >
                        {d}
                      </button>
                    ))}
              </div>
            </div>
          </div>

          {/* Right Column: Hand Gesture OTP + Actuator Controls */}
          <div className="flex min-w-0 flex-col gap-4">
            {/* OTP-01 Hand Gesture OTP */}
            <div className="module overflow-hidden">
              <ModuleHead
                code="OTP-01"
                title={isNaruto ? 'Naruto 3-Sign Jutsu OTP' : 'Hand Gesture OTP (PIN-4 Backup)'}
                right={
                  <Badge
                    tone={
                      otp.status === 'verified'
                        ? 'ink'
                        : otp.status === 'waiting'
                          ? 'flame'
                          : otp.status === 'wrong' || otp.status === 'expired'
                            ? 'burnt'
                            : 'line'
                    }
                  >
                    {otp.status}
                  </Badge>
                }
              />

              <div className="flex flex-col gap-4 px-4 py-4">
                {/* Mode Switcher: Naruto 3-Sign (Primary) vs 4-Digit PIN (Backup) */}
                <div className="grid grid-cols-2 gap-1 rounded border border-line bg-canvas p-1">
                  <button
                    type="button"
                    onClick={() => switchOtpMode('naruto')}
                    className={`rounded px-2.5 py-1.5 mono text-[10.5px] font-semibold uppercase tracking-wider transition-colors ${
                      isNaruto ? 'bg-ink text-flame' : 'text-graphite hover:bg-sand'
                    }`}
                  >
                    🥷 Naruto 3-Sign
                  </button>
                  <button
                    type="button"
                    onClick={() => switchOtpMode('pin4')}
                    className={`rounded px-2.5 py-1.5 mono text-[10.5px] font-semibold uppercase tracking-wider transition-colors ${
                      !isNaruto ? 'bg-ink text-flame' : 'text-graphite hover:bg-sand'
                    }`}
                  >
                    🔢 PIN-4 Backup
                  </button>
                </div>

                <div className="flex items-end justify-between gap-3">
                  <div className="flex gap-2">
                    {(isNaruto ? [0, 1, 2] : [0, 1, 2, 3]).map((i) => {
                      const item = isNaruto ? enteredItems[i] : null;
                      const ch = isNaruto ? item?.emoji : enteredStr[i];
                      const subLabel = isNaruto ? item?.sign : null;
                      const filledCount = isNaruto ? enteredItems.length : enteredStr.length;
                      const isNext = otp.status === 'waiting' && i === filledCount;
                      const wrong = otp.status === 'wrong';
                      const ok = otp.status === 'verified';
                      return (
                        <div
                          key={i}
                          className={`relative flex ${isNaruto ? 'h-[68px] w-[70px] flex-col' : 'h-[64px] w-[52px]'} items-center justify-center rounded border mono font-semibold transition-colors ${
                            wrong
                              ? 'border-burnt bg-burnt text-white'
                              : ok
                                ? 'border-ink bg-ink text-flame'
                                : ch != null
                                  ? 'border-ink bg-sand text-ink'
                                  : isNext
                                    ? 'border-flame bg-white text-ink'
                                    : 'border-line bg-canvas text-graphite/40'
                          }`}
                        >
                          <span className={isNaruto ? 'text-[26px] leading-none' : 'text-[30px]'}>
                            {ch != null ? ch : isNext ? <span className="blink text-flame">_</span> : '-'}
                          </span>
                          {isNaruto && subLabel && (
                            <span className={`mt-1 mono text-[8.5px] tracking-wider ${ok || wrong ? 'text-white/80' : 'text-graphite'}`}>
                              {subLabel}
                            </span>
                          )}
                          <span
                            className={`absolute bottom-1 right-1.5 mono text-[8.5px] ${
                              ok || wrong ? 'text-white/50' : 'text-graphite/50'
                            }`}
                          >
                            {i + 1}
                          </span>
                        </div>
                      );
                    })}
                  </div>

                  <div className="text-right">
                    <div className="label">Expires in</div>
                    <div
                      className={`mono text-[30px] font-semibold leading-none ${
                        otp.active && remaining <= 60 ? 'text-burnt' : 'text-ink'
                      }`}
                    >
                      {fmtMMSS(remaining)}
                    </div>
                  </div>
                </div>

                <div className="h-[3px] w-full rounded bg-line">
                  <div
                    className="h-full rounded bg-flame transition-all duration-1000"
                    style={{ width: (otp.active ? (remaining / CFG.otp_expire_seconds) * 100 : 0) + '%' }}
                  />
                </div>

                <div className="flex items-center justify-between gap-2 rounded border border-line bg-canvas px-3 py-2">
                  <span className="mono text-[11px] text-graphite">
                    {otp.line_sent
                      ? isNaruto
                        ? 'Jutsu pushed via LINE OA'
                        : 'Code pushed via LINE OA'
                      : isNaruto
                        ? 'Active 3-Sign Jutsu'
                        : 'Active 4-Digit Code'}
                  </span>
                  <span className="flex items-center gap-2">
                    <span className={`mono font-semibold ${isNaruto ? 'text-[13px] tracking-wide' : 'text-[15px] tracking-[.3em]'}`}>
                      {otp.code
                        ? showCode
                          ? isNaruto && codeItems.length
                            ? codeItems.map((it) => `${it.emoji}${it.sign.slice(0, 3)}`).join(' › ')
                            : otp.code
                          : isNaruto
                            ? '• • •'
                            : '****'
                        : '————'}
                    </span>
                    <button
                      className="text-graphite hover:text-ink disabled:opacity-30"
                      disabled={!otp.code}
                      onClick={() => setShowCode((v) => !v)}
                      aria-label={showCode ? 'Hide code' : 'Show code'}
                    >
                      {I(showCode ? 'EyeOff' : 'Eye', 15)}
                    </button>
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <button className="btn btn-primary col-span-3 sm:col-span-1" onClick={genOtp}>
                    {I('KeyRound', 14)} {isNaruto ? 'Gen Jutsu' : 'Gen OTP'}
                  </button>
                  <button className="btn" onClick={clearDigits} disabled={isNaruto ? enteredItems.length === 0 : !enteredStr}>
                    {I('Delete', 14)} Clear
                  </button>
                  <button className="btn" onClick={testLine}>
                    {I('Send', 14)} Test LINE
                  </button>
                </div>

                {lineStatusMsg && (
                  <div className="rounded border border-line bg-sand/70 px-3 py-1.5 mono text-[10.5px] text-ink">
                    {lineStatusMsg}
                  </div>
                )}

                {isNaruto ? (
                  <div>
                    <div className="label mb-2 flex items-center justify-between">
                      <span>12 Naruto Hand Signs / 2-Hand MLP</span>
                      <span className="normal-case tracking-normal">hold 0.9 s • 2.5 s gap</span>
                    </div>
                    <div className="grid grid-cols-4 gap-px overflow-hidden rounded border border-line bg-line">
                      {NARUTO_LEGEND.map(({ sign, emoji }) => {
                        const act = (camView === 'guide' ? guideSign : detectedSign) === sign;
                        return (
                          <button
                            key={sign}
                            type="button"
                            onClick={() => {
                              setGuideSign(sign);
                              setCamView('guide');
                            }}
                            className={`flex flex-col items-center gap-0.5 py-2 transition-colors ${
                              act ? 'bg-ink text-canvas' : 'bg-white hover:bg-sand'
                            }`}
                          >
                            <span className="text-[18px] leading-none">{emoji}</span>
                            <span
                              className={`mono text-[9px] font-semibold tracking-wider ${
                                act ? 'text-flame' : 'text-graphite'
                              }`}
                            >
                              {sign}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : (
                  <div>
                    <div className="label mb-2 flex items-center justify-between">
                      <span>One-hand legend / T I M R P</span>
                      <span className="normal-case tracking-normal">hold 0.9 s • 2.5 s gap</span>
                    </div>
                    <div className="grid grid-cols-5 gap-px overflow-hidden rounded border border-line bg-line">
                      {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((d) => {
                        const act = (camView === 'guide' ? guideDigit : detectedDigit) === d;
                        return (
                          <button
                            key={d}
                            type="button"
                            onClick={() => {
                              setGuideDigit(d);
                              setCamView('guide');
                            }}
                            title={DIGIT_HINT[d]}
                            className={`flex flex-col items-center gap-1.5 py-2.5 transition-colors ${
                              act ? 'bg-ink text-canvas' : 'bg-white hover:bg-sand'
                            }`}
                          >
                            <span
                              className={`mono text-[17px] font-semibold leading-none ${act ? 'text-flame' : ''}`}
                            >
                              {d}
                            </span>
                            <FingerBits bits={DIGIT_MAP[d]} dark={act} />
                            <span
                              className={`mono text-[8.5px] leading-none ${
                                act ? 'text-canvas/60' : 'text-graphite/70'
                              }`}
                            >
                              {DIGIT_MAP[d].join('')}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* ACT-01 Actuator Controls */}
            <div className="module overflow-hidden">
              <ModuleHead
                code="ACT-01"
                title="Actuator Controls"
                right={
                  <Badge tone={buzzer === 'off' ? 'line' : 'flame'}>
                    {I(buzzer === 'off' ? 'BellOff' : 'BellRing', 11)} Buzzer {buzzer}
                  </Badge>
                }
              />

              <div className="flex flex-col gap-4 px-4 py-4">
                <div className="grid grid-cols-2 gap-2">
                  <button
                    disabled={cmdBusy}
                    className={`btn ${!locked && esp.servo_angle === 70 ? 'btn-primary' : ''}`}
                    onClick={() => {
                      setSliderAngle(70);
                      sendCmd({ servo: 'unlock', servo_angle: 70, buzzer: 'success', reason: 'Dashboard unlock 70 deg' });
                    }}
                  >
                    {I('LockOpen', 14)} Unlock (70°)
                  </button>
                  <button
                    disabled={cmdBusy}
                    className={`btn ${locked ? 'btn-dark' : ''}`}
                    onClick={() => {
                      setSliderAngle(0);
                      sendCmd({ servo: 'lock', servo_angle: 0, reason: 'Dashboard lock 0 deg' });
                    }}
                  >
                    {I('Lock', 14)} Lock (0°)
                  </button>
                  <button
                    disabled={cmdBusy}
                    className="btn"
                    onClick={() => sendCmd({ buzzer: 'alarm', reason: 'Dashboard test alarm' })}
                  >
                    {I('Volume2', 14)} Test Buzzer
                  </button>
                  <button
                    disabled={cmdBusy}
                    className="btn"
                    onClick={() => sendCmd({ buzzer: 'off', reason: 'Dashboard silence buzzer' })}
                  >
                    {I('VolumeX', 14)} Silence Buzzer
                  </button>
                </div>

                <div className="rounded border border-line bg-canvas px-3 pt-3 pb-2">
                  <div className="flex items-center justify-between">
                    <span className="label">Servo angle scale</span>
                    <span className="mono text-[20px] font-semibold">{sliderAngle}°</span>
                  </div>
                  <div className="flex justify-center">
                    <ServoGauge angle={sliderAngle} />
                  </div>
                  <input
                    id="servo"
                    type="range"
                    min="0"
                    max="180"
                    step="5"
                    value={sliderAngle}
                    className="servo"
                    style={{ '--pct': (sliderAngle / 180) * 100 + '%' }}
                    onPointerDown={() => setDraggingSlider(true)}
                    onChange={(e) => setSliderAngle(Number(e.target.value))}
                    onPointerUp={(e) => {
                      setDraggingSlider(false);
                      sendCmd({ servo_angle: Number(e.currentTarget.value), reason: `Slider -> ${e.currentTarget.value} deg` });
                    }}
                    onKeyUp={(e) =>
                      sendCmd({ servo_angle: Number(e.currentTarget.value), reason: `Slider -> ${e.currentTarget.value} deg` })
                    }
                    aria-label="Servo angle"
                  />
                  <div className="mt-1 grid grid-cols-6 gap-1.5">
                    {[0, 45, 70, 90, 135, 180].map((a) => (
                      <button
                        key={a}
                        disabled={cmdBusy}
                        onClick={() => {
                          setSliderAngle(a);
                          sendCmd({ servo_angle: a, reason: `Preset ${a} deg` });
                        }}
                        className={`mono rounded border py-1.5 text-[11px] transition-colors ${
                          sliderAngle === a ? 'border-ink bg-ink text-flame' : 'border-line bg-white hover:border-ink'
                        }`}
                      >
                        {a}°
                      </button>
                    ))}
                  </div>
                </div>

                <div className="rounded border border-line">
                  <div className="flex items-center justify-between border-b border-line px-3 py-1.5">
                    <span className="label">Last command → actuators/cmd</span>
                    <span className="mono text-[10px] text-graphite">QoS 1</span>
                  </div>
                  <pre className="mono overflow-x-auto px-3 py-2 text-[10.5px] leading-[1.55] text-graphite">
                    {lastCmd
                      ? JSON.stringify(
                          Object.fromEntries(Object.entries(lastCmd).filter(([, v]) => v != null)),
                          null,
                          0,
                        ).replace(/,"/g, ', "')
                      : 'No command sent yet in this session.'}
                  </pre>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Historical Time-Series Section (InfluxDB 2.7) */}
        <section className="module overflow-hidden">
          <ModuleHead
            code="TSDB"
            title="Historical Time-Series / InfluxDB 2.7"
            right={
              <>
                <span className="mono hidden text-[10.5px] text-graphite sm:inline">
                  source {historySource} / window {RANGES[range].winLabel} mean
                </span>
                <div role="tablist" className="flex overflow-hidden rounded border border-ink">
                  {Object.keys(RANGES).map((k) => (
                    <button
                      key={k}
                      role="tab"
                      aria-selected={range === k}
                      onClick={() => setRange(k)}
                      className={`mono px-3 py-1.5 text-[11.5px] uppercase transition-colors ${
                        range === k ? 'bg-ink text-flame' : 'bg-white hover:bg-sand'
                      } ${k !== '15m' ? 'border-l border-ink' : ''}`}
                    >
                      {k}
                    </button>
                  ))}
                </div>
                <button
                  className="btn !px-2 !py-1.5"
                  onClick={() => fetchHistory(range)}
                  aria-label="Refresh history"
                  title="Refresh"
                >
                  <span className={loadingHist ? 'animate-spin' : ''}>{I('RefreshCw', 13)}</span>
                </button>
              </>
            }
          />

          <div className="grid grid-cols-1 gap-3 p-3 lg:grid-cols-3">
            {/* Chart 1: Temp & Humidity */}
            <ChartCard
              code="DHT11"
              title="Temperature & Humidity"
              unitNote={`pi5_sensors / temp_c / humidity_pct / ${histPi5.length} points`}
              legend={
                <>
                  <Key color="#D9641E" label="°C" />
                  <Key color="#41423A" label="% RH" dashed />
                </>
              }
            >
              <RC.ResponsiveContainer width="100%" height="100%">
                <RC.ComposedChart data={histPi5} margin={{ top: 4, right: 4, left: -14, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gT" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#ED7D27" stopOpacity=".28" />
                      <stop offset="100%" stopColor="#ED7D27" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <RC.CartesianGrid stroke="#ECEAE4" vertical={false} />
                  <RC.XAxis dataKey="t" {...AXIS} tickFormatter={fmtTick(range)} minTickGap={40} />
                  <RC.YAxis yAxisId="l" {...AXIS} domain={['auto', 'auto']} width={40} />
                  <RC.YAxis yAxisId="r" orientation="right" {...AXIS} domain={[0, 100]} width={30} />
                  <RC.Tooltip content={<TipBox range={range} />} />
                  <RC.Area
                    yAxisId="l"
                    type="monotone"
                    dataKey="temp"
                    name="Temp"
                    unit=" °C"
                    stroke="#D9641E"
                    strokeWidth={2}
                    fill="url(#gT)"
                    dot={false}
                    isAnimationActive={false}
                  />
                  <RC.Line
                    yAxisId="r"
                    type="monotone"
                    dataKey="hum"
                    name="Humidity"
                    unit=" %"
                    stroke="#41423A"
                    strokeWidth={1.5}
                    strokeDasharray="4 3"
                    dot={false}
                    isAnimationActive={false}
                  />
                </RC.ComposedChart>
              </RC.ResponsiveContainer>
            </ChartCard>

            {/* Chart 2: Distance & Light */}
            <ChartCard
              code="SR04/LDR"
              title="Distance & Light"
              unitNote={`esp32_sensors / distance_cm / light_pct / ${histEsp32.length} points`}
              legend={
                <>
                  <Key color="#141414" label="cm" />
                  <Key color="#ED7D27" label="light %" />
                </>
              }
            >
              <RC.ResponsiveContainer width="100%" height="100%">
                <RC.ComposedChart data={histEsp32} margin={{ top: 4, right: 4, left: -14, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gL" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#ED7D27" stopOpacity=".35" />
                      <stop offset="100%" stopColor="#ED7D27" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <RC.CartesianGrid stroke="#ECEAE4" vertical={false} />
                  <RC.XAxis dataKey="t" {...AXIS} tickFormatter={fmtTick(range)} minTickGap={40} />
                  <RC.YAxis yAxisId="l" {...AXIS} domain={[0, 'auto']} width={40} />
                  <RC.YAxis yAxisId="r" orientation="right" {...AXIS} domain={[0, 100]} width={30} />
                  <RC.Tooltip content={<TipBox range={range} />} />
                  <RC.ReferenceLine
                    yAxisId="l"
                    y={CFG.parcel_distance_threshold_cm}
                    stroke="#41423A"
                    strokeDasharray="2 3"
                    label={{
                      value: '30 cm',
                      position: 'insideTopLeft',
                      fill: '#41423A',
                      fontSize: 9,
                      fontFamily: 'JetBrains Mono',
                    }}
                  />
                  <RC.Area
                    yAxisId="r"
                    type="stepAfter"
                    dataKey="light"
                    name="Light"
                    unit=" %"
                    stroke="#ED7D27"
                    strokeWidth={1.5}
                    fill="url(#gL)"
                    dot={false}
                    isAnimationActive={false}
                  />
                  <RC.Line
                    yAxisId="l"
                    type="stepAfter"
                    dataKey="dist"
                    name="Distance"
                    unit=" cm"
                    stroke="#141414"
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive={false}
                  />
                </RC.ComposedChart>
              </RC.ResponsiveContainer>
            </ChartCard>

            {/* Chart 3: Vibration */}
            <ChartCard
              code="MPU6050"
              title="Vibration"
              unitNote={`pi5_sensors / vibration_g / alert at ≥ ${vibThreshold} g`}
              legend={
                <>
                  <Key color="#41423A" label="g" />
                  <Key color="#D9641E" label={`${vibThreshold} g`} dashed />
                </>
              }
            >
              <RC.ResponsiveContainer width="100%" height="100%">
                <RC.ComposedChart data={histPi5} margin={{ top: 4, right: 8, left: -14, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gV" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#41423A" stopOpacity=".22" />
                      <stop offset="100%" stopColor="#41423A" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <RC.CartesianGrid stroke="#ECEAE4" vertical={false} />
                  <RC.XAxis dataKey="t" {...AXIS} tickFormatter={fmtTick(range)} minTickGap={40} />
                  <RC.YAxis
                    {...AXIS}
                    domain={[0, (dataMax) => Math.max(0.3, Number((dataMax || 0.3).toFixed(2)))]}
                    tickFormatter={(v) => Number(v).toFixed(2)}
                    width={40}
                  />
                  <RC.Tooltip content={<TipBox range={range} />} />
                  <RC.ReferenceLine
                    y={vibThreshold}
                    stroke="#D9641E"
                    strokeWidth={1.5}
                    strokeDasharray="5 3"
                    label={{
                      value: `TAMPER ${vibThreshold} g`,
                      position: 'insideTopRight',
                      fill: '#D9641E',
                      fontSize: 9,
                      fontFamily: 'JetBrains Mono',
                    }}
                  />
                  <RC.Area
                    type="monotone"
                    dataKey="vib"
                    name="Vibration"
                    unit=" g"
                    stroke="#41423A"
                    strokeWidth={1.5}
                    fill="url(#gV)"
                    dot={false}
                    isAnimationActive={false}
                    activeDot={{ r: 4, fill: '#D9641E', stroke: '#fff' }}
                  />
                </RC.ComposedChart>
              </RC.ResponsiveContainer>
            </ChartCard>
          </div>
        </section>

        {/* Bottom Row: MQTT Monitor + Alerts & LINE OA Feed */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          {/* MQTT Monitor */}
          <div className="module overflow-hidden">
            <ModuleHead
              code="MQTT"
              title="Message Queue Monitor"
              right={
                <>
                  <Badge tone={conn.mqtt ? 'ink' : 'burnt'}>
                    {conn.mqtt ? 'mosquitto:1883 / connected' : 'broker unreachable'}
                  </Badge>
                  <span className="mono text-[10.5px] text-graphite">
                    {Object.values(stats)
                      .reduce((a, b) => a + b, 0)
                      .toLocaleString('en-US')}{' '}
                    msgs
                  </span>
                </>
              }
            />
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] text-left">
                <thead>
                  <tr className="border-b border-line">
                    {['Topic', 'Dir', 'QoS', 'Msgs', 'Rate', 'Last payload'].map((h, i) => (
                      <th
                        key={h}
                        className={`label px-4 py-2 font-normal ${i >= 2 && i <= 4 ? 'text-right' : ''}`}
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {TOPIC_META.map((m) => {
                    const lm = lastMsg[m.key];
                    const rate = rates[m.key] || 0;
                    return (
                      <tr
                        key={m.key + ':' + (flashKey[m.key] || 0)}
                        className={`border-b border-line last:border-0 align-top ${flashKey[m.key] ? 'flash' : ''}`}
                      >
                        <td className="px-4 py-2.5">
                          <div className="flex items-center gap-2">
                            <span className={`dot ${conn.mqtt && rate > 0 ? 'bg-flame' : 'dot-off'}`} />
                            <span className="mono text-[12px] font-medium text-ink">{T[m.key]}</span>
                          </div>
                          <div className="mono pl-[15px] text-[10px] text-graphite/80">
                            {m.from} / {m.desc}
                          </div>
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge tone={m.dir === 'PUB' ? 'sand' : 'line'}>{m.dir}</Badge>
                        </td>
                        <td className="mono px-4 py-2.5 text-right text-[12px] text-graphite">{m.qos}</td>
                        <td className="mono px-4 py-2.5 text-right text-[13px] font-semibold">
                          {(stats[m.key] || 0).toLocaleString('en-US')}
                        </td>
                        <td className="mono px-4 py-2.5 text-right text-[11.5px] text-graphite">
                          {rate.toFixed(1)}/s
                        </td>
                        <td className="px-4 py-2.5 max-w-[260px]">
                          <div
                            className="mono truncate text-[10.5px] text-graphite"
                            title={lm ? JSON.stringify(lm.payload) : ''}
                          >
                            {lm ? JSON.stringify(lm.payload) : '—'}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Alerts & LINE OA Activity Feed */}
          <div className="module flex min-h-0 flex-col overflow-hidden">
            <ModuleHead
              code="ALRT"
              title="Alerts & LINE OA Activity"
              right={
                <div className="flex overflow-hidden rounded border border-line">
                  {[
                    ['all', 'All'],
                    ['alerts', 'Alerts'],
                    ['line', 'LINE'],
                  ].map(([k, l], i) => (
                    <button
                      key={k}
                      onClick={() => setFeedFilter(k)}
                      className={`mono px-2.5 py-1 text-[11px] uppercase ${
                        feedFilter === k ? 'bg-ink text-canvas' : 'bg-white text-graphite hover:bg-sand'
                      } ${i ? 'border-l border-line' : ''}`}
                    >
                      {l}
                    </button>
                  ))}
                </div>
              }
            />
            <ol className="scroll-y max-h-[392px] flex-1">
              {feedShown.length === 0 && (
                <li className="px-4 py-6 text-center mono text-[11px] text-graphite">
                  No alerts yet. SCUTE system nominal.
                </li>
              )}
              {feedShown.map((a) => {
                const stripe =
                  a.severity === 'critical'
                    ? 'bg-burnt'
                    : a.severity === 'warning'
                      ? 'bg-flame'
                      : 'bg-line';
                const tsMs = toEpochMs(a.timestamp);
                const ago = Math.max(0, Math.round((now.getTime() - tsMs) / 1000));
                const agoTxt =
                  ago < 60
                    ? `${ago}s ago`
                    : ago < 3600
                      ? `${Math.round(ago / 60)} min ago`
                      : `${Math.round(ago / 3600)} h ago`;
                const isLineNotified =
                  conn.line &&
                  (a.severity === 'critical' ||
                    a.category === 'sealed_locked' ||
                    a.category === 'hand_otp_verified' ||
                    a.category === 'hand_otp_wrong');
                return (
                  <li key={a.alert_id} className="relative flex gap-3 border-b border-line px-4 py-3 last:border-0">
                    <span className={`absolute left-0 top-0 bottom-0 w-[3px] ${stripe}`} />
                    <span
                      className={`mt-0.5 ${
                        a.severity === 'critical'
                          ? 'text-burnt'
                          : a.severity === 'warning'
                            ? 'text-flame'
                            : 'text-graphite'
                      }`}
                    >
                      {I(
                        a.severity === 'critical'
                          ? 'ShieldAlert'
                          : a.severity === 'warning'
                            ? 'TriangleAlert'
                            : 'CircleCheck',
                        16,
                      )}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                        <span className="text-[13px] font-semibold">{a.title}</span>
                        <span className="mono text-[10px] text-graphite">{agoTxt}</span>
                      </div>
                      <p className="mt-0.5 text-[12.5px] leading-snug text-graphite">{a.message}</p>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        <Badge>{a.category}</Badge>
                        {a.severity !== 'info' && (
                          <Badge tone={a.severity === 'critical' ? 'burnt' : 'flame'}>{a.severity}</Badge>
                        )}
                        {isLineNotified && (
                          <Badge tone="ink">
                            {I('Check', 10)} LINE OA
                          </Badge>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>
        </section>

        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 pb-6 mono text-[10.5px] text-graphite">
          <span>SCUTE / 2110575 IoT Systems / Term project 2026/1</span>
          <span>Live production console • FastAPI + Mosquitto MQTT + InfluxDB 2.7 + Gemini 3.8 + LINE OA</span>
        </footer>
      </main>
    </div>
  );
}

export default App;
