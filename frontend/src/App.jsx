import React, { useEffect, useState, useCallback } from 'react'
import {
  Lock,
  Unlock,
  Lightbulb,
  Volume2,
  Package,
  DoorOpen,
  DoorClosed,
  Thermometer,
  Droplets,
  Activity,
  Sun,
  Camera,
  Sparkles,
  AlertTriangle,
  Wifi,
  Database,
  RefreshCw,
  Plus,
  Trash2,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Radio,
} from 'lucide-react'
import {
  ResponsiveContainer,
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  Legend,
} from 'recharts'

const TOPIC_META = [
  {
    topic: 'smartlocker/esp32/sensors',
    source: 'ESP32-S3 Sensor Node',
    purpose: 'HC-SR04 Ultrasonic, KY-021 Reed Switch, LDR Light telemetry',
  },
  {
    topic: 'smartlocker/pi5/sensors',
    source: 'Raspberry Pi 5 Gateway',
    purpose: 'MPU6050 (I2C 0x68) vibration/tamper & DHT11 temp/humidity',
  },
  {
    topic: 'smartlocker/vision/events',
    source: 'Pi Camera 3 + OpenCV/OCR',
    purpose: 'QR code, OCR label text, FPS, confidence & snapshot image',
  },
  {
    topic: 'smartlocker/esp32/actuators/cmd',
    source: 'Cloud Server / Dashboard',
    purpose: 'Downlink commands for MG90S Servo, Relay+LED, Passive Buzzer',
  },
  {
    topic: 'smartlocker/alerts',
    source: 'Cloud Rule Engine + Gemini AI',
    purpose: 'High-priority tamper, unauthorized scan, temp & door alerts',
  },
]

function formatTimeShort(iso) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return iso
  }
}

export default function App() {
  const [state, setState] = useState(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [historyRange, setHistoryRange] = useState('1h')
  const [history, setHistory] = useState({ esp32: [], pi5: [], vision: [], source: 'influxdb' })
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [newCode, setNewCode] = useState('')
  const [cmdBusy, setCmdBusy] = useState(false)

  const fetchState = useCallback(async () => {
    try {
      const res = await fetch('/api/state')
      if (res.ok) {
        const data = await res.json()
        setState(data)
      }
    } catch (e) {
      console.error('fetchState error', e)
    }
  }, [])

  const fetchHistory = useCallback(async (range = historyRange) => {
    setLoadingHistory(true)
    try {
      const res = await fetch(`/api/history?range=${range}`)
      if (res.ok) {
        const data = await res.json()
        setHistory({
          esp32: data.series?.esp32 || [],
          pi5: data.series?.pi5 || [],
          vision: data.series?.vision || [],
          source: data.source || 'influxdb',
        })
      }
    } catch (e) {
      console.error('fetchHistory error', e)
    } finally {
      setLoadingHistory(false)
    }
  }, [historyRange])

  useEffect(() => {
    fetchState()
    fetchHistory(historyRange)
    const timer = setInterval(() => fetchHistory(historyRange), 15000)
    return () => clearInterval(timer)
  }, [fetchState, fetchHistory, historyRange])

  // WebSocket for real-time updates
  useEffect(() => {
    let ws
    let reconnectTimer
    const connect = () => {
      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
      ws = new WebSocket(`${proto}://${window.location.host}/ws/live`)
      ws.onopen = () => setWsConnected(true)
      ws.onclose = () => {
        setWsConnected(false)
        reconnectTimer = setTimeout(connect, 2500)
      }
      ws.onerror = () => ws.close()
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data)
          if (msg.type === 'init') {
            setState(msg.data)
          } else if (msg.type === 'esp32_sensors') {
            setState((prev) =>
              prev
                ? {
                    ...prev,
                    esp32: msg.data,
                    topic_stats: {
                      ...prev.topic_stats,
                      'smartlocker/esp32/sensors': (prev.topic_stats['smartlocker/esp32/sensors'] || 0) + 1,
                    },
                  }
                : prev,
            )
          } else if (msg.type === 'pi5_sensors') {
            setState((prev) =>
              prev
                ? {
                    ...prev,
                    pi5: msg.data,
                    topic_stats: {
                      ...prev.topic_stats,
                      'smartlocker/pi5/sensors': (prev.topic_stats['smartlocker/pi5/sensors'] || 0) + 1,
                    },
                  }
                : prev,
            )
          } else if (msg.type === 'vision_event') {
            setState((prev) =>
              prev
                ? {
                    ...prev,
                    latest_vision: msg.data,
                    recent_visions: [msg.data, ...(prev.recent_visions || [])].slice(0, 30),
                    topic_stats: {
                      ...prev.topic_stats,
                      'smartlocker/vision/events': (prev.topic_stats['smartlocker/vision/events'] || 0) + 1,
                    },
                  }
                : prev,
            )
            fetchState()
          } else if (msg.type === 'alert') {
            setState((prev) =>
              prev
                ? {
                    ...prev,
                    recent_alerts: [msg.data, ...(prev.recent_alerts || [])].slice(0, 50),
                    topic_stats: {
                      ...prev.topic_stats,
                      'smartlocker/alerts': (prev.topic_stats['smartlocker/alerts'] || 0) + 1,
                    },
                  }
                : prev,
            )
          } else if (msg.type === 'actuator_cmd') {
            setState((prev) =>
              prev
                ? {
                    ...prev,
                    topic_stats: {
                      ...prev.topic_stats,
                      'smartlocker/esp32/actuators/cmd':
                        (prev.topic_stats['smartlocker/esp32/actuators/cmd'] || 0) + 1,
                    },
                  }
                : prev,
            )
          } else if (msg.type === 'system_status') {
            setState((prev) => (prev ? { ...prev, ...msg.data } : prev))
          }
        } catch (e) {
          console.error('WS parse error', e)
        }
      }
    }
    connect()
    return () => {
      clearTimeout(reconnectTimer)
      if (ws) ws.close()
    }
  }, [fetchState])

  const sendActuator = async (payload) => {
    setCmdBusy(true)
    try {
      await fetch('/api/actuators', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
    } finally {
      setCmdBusy(false)
    }
  }

  const addCode = async (e) => {
    e.preventDefault()
    if (!newCode.trim()) return
    const res = await fetch('/api/authorized-codes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code: newCode.trim() }),
    })
    if (res.ok) {
      const data = await res.json()
      setState((prev) => (prev ? { ...prev, authorized_codes: data.authorized_codes } : prev))
      setNewCode('')
    }
  }

  const removeCode = async (code) => {
    const res = await fetch(`/api/authorized-codes/${encodeURIComponent(code)}`, { method: 'DELETE' })
    if (res.ok) {
      const data = await res.json()
      setState((prev) => (prev ? { ...prev, authorized_codes: data.authorized_codes } : prev))
    }
  }

  const esp = state?.esp32
  const pi5 = state?.pi5
  const vision = state?.latest_vision
  const thresholds = state?.active_thresholds || {}

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 pb-12">
      {/* Header */}
      <header className="sticky top-0 z-20 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-indigo-500/20 border border-indigo-500/40">
              <Package className="w-6 h-6 text-indigo-400" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight">Smart Locker IoT Dashboard</h1>
              <p className="text-xs text-slate-400">
                2110575 IoT Systems • ESP32-S3 + Raspberry Pi 5 + OpenCV/OCR + Gemini AI + InfluxDB
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <StatusBadge ok={wsConnected} label={wsConnected ? 'Live WS' : 'WS Offline'} icon={Radio} />
            <StatusBadge ok={state?.mqtt_connected} label="MQTT Broker" icon={Wifi} />
            <StatusBadge ok={state?.influx_connected} label="InfluxDB" icon={Database} />
            <StatusBadge
              ok={state?.gemini_configured}
              label={state?.gemini_configured ? 'Gemini AI Live' : 'Gemini Fallback'}
              icon={Sparkles}
            />
            {thresholds.perishable_mode && (
              <span className="px-2.5 py-1 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 font-medium">
                Perishable Mode ({thresholds.temp_threshold_c}°C)
              </span>
            )}
            {thresholds.fragile_mode && (
              <span className="px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40 font-medium">
                Fragile Mode ({thresholds.vibration_threshold_g}g)
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 pt-6 space-y-6">
        {/* Real-time Sensor Cards */}
        <section>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
              Real-Time Sensor Telemetry
            </h2>
            <span className="text-xs text-slate-500">
              Last update: {esp?.timestamp ? formatTimeShort(esp.timestamp) : 'Waiting for telemetry...'}
            </span>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            <MetricCard
              title="Lock (MG90S)"
              value={esp ? esp.lock_state.toUpperCase() : '--'}
              sub="ESP32 GPIO4"
              icon={esp?.lock_state === 'unlocked' ? Unlock : Lock}
              accent={esp?.lock_state === 'unlocked' ? 'emerald' : 'indigo'}
            />
            <MetricCard
              title="Door (KY-021)"
              value={esp ? (esp.door_open ? 'OPEN' : 'CLOSED') : '--'}
              sub="ESP32 GPIO8"
              icon={esp?.door_open ? DoorOpen : DoorClosed}
              accent={esp?.door_open ? 'amber' : 'slate'}
            />
            <MetricCard
              title="Parcel (HC-SR04)"
              value={esp ? (esp.parcel_present ? 'OCCUPIED' : 'EMPTY') : '--'}
              sub={esp ? `${esp.distance_cm.toFixed(1)} cm` : 'ESP32 GPIO5/6'}
              icon={Package}
              accent={esp?.parcel_present ? 'sky' : 'slate'}
            />
            <MetricCard
              title="Light (LDR)"
              value={esp ? `${esp.light_pct.toFixed(0)}%` : '--'}
              sub={esp ? `LED: ${esp.led_on ? 'ON' : 'OFF'}` : 'ESP32 GPIO1'}
              icon={Sun}
              accent={esp?.led_on ? 'amber' : 'slate'}
            />
            <MetricCard
              title="Temp / Humid"
              value={pi5 ? `${pi5.temp_c.toFixed(1)}°C` : '--'}
              sub={pi5 ? `${pi5.humidity_pct.toFixed(0)}% RH (DHT11)` : 'Pi 5 GPIO4'}
              icon={Thermometer}
              accent={pi5 && pi5.temp_c >= (thresholds.temp_threshold_c || 35) ? 'rose' : 'emerald'}
            />
            <MetricCard
              title="Vibration (I2C)"
              value={pi5 ? `${pi5.vibration_g.toFixed(2)} g` : '--'}
              sub={pi5?.tamper_detected ? 'TAMPER ALERT!' : 'MPU6050 0x68'}
              icon={Activity}
              accent={pi5?.tamper_detected || (pi5 && pi5.vibration_g >= (thresholds.vibration_threshold_g || 0.8)) ? 'rose' : 'indigo'}
            />
          </div>
        </section>

        {/* Middle Row: Vision & Gemini AI + Actuator Controls & Authorized Codes */}
        <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Vision + Gemini AI Panel (2 cols) */}
          <div className="lg:col-span-2 rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Camera className="w-5 h-5 text-indigo-400" />
                <h2 className="font-semibold">Pi Camera 3 — QR / OCR &amp; Gemini Vision AI</h2>
              </div>
              {vision && (
                <div className="flex items-center gap-2 text-xs">
                  <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                    {vision.fps.toFixed(1)} FPS ({vision.inference_ms.toFixed(0)} ms)
                  </span>
                  {vision.authorized ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-medium">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Authorized
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/40 font-medium">
                      <XCircle className="w-3.5 h-3.5" /> Rejected
                    </span>
                  )}
                </div>
              )}
            </div>

            {vision ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-xl overflow-hidden border border-slate-800 bg-slate-950 flex items-center justify-center min-h-[200px]">
                  {vision.snapshot_url ? (
                    <img
                      src={vision.snapshot_url}
                      alt="Latest locker scan"
                      className="w-full h-56 object-cover"
                    />
                  ) : (
                    <div className="text-slate-500 text-sm p-6 text-center">No snapshot attached</div>
                  )}
                </div>

                <div className="space-y-3 text-sm">
                  <div className="p-3 rounded-xl bg-slate-950/80 border border-slate-800 space-y-1.5">
                    <div className="text-xs font-semibold text-slate-400 uppercase">OpenCV / RapidOCR Output</div>
                    <div>
                      <span className="text-slate-400">QR Code: </span>
                      <span className="font-mono text-indigo-300">{vision.qr_data || 'None'}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">OCR Text: </span>
                      <span className="text-slate-200">{vision.ocr_text || 'None'}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Action Taken: </span>
                      <span className="font-mono text-xs text-emerald-300">{vision.action_taken}</span>
                    </div>
                  </div>

                  {vision.ai_analysis && (
                    <div className="p-3 rounded-xl bg-indigo-950/30 border border-indigo-500/30 space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-indigo-300 uppercase flex items-center gap-1">
                          <Sparkles className="w-3.5 h-3.5" /> Gemini AI Service ({vision.ai_analysis.model})
                        </span>
                        <div className="flex gap-1">
                          {vision.ai_analysis.fragile && (
                            <span className="px-1.5 py-0.5 text-[10px] rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                              FRAGILE
                            </span>
                          )}
                          {vision.ai_analysis.perishable && (
                            <span className="px-1.5 py-0.5 text-[10px] rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                              PERISHABLE
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="text-xs text-slate-300">
                        Courier: <b>{vision.ai_analysis.courier || 'Unknown'}</b> • Condition:{' '}
                        <b>{vision.ai_analysis.condition}</b>
                      </div>
                      <p className="text-xs text-slate-300 leading-relaxed">{vision.ai_analysis.summary}</p>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-slate-500 text-sm">
                Waiting for first Pi Camera 3 scan event on <code className="text-slate-300">smartlocker/vision/events</code>...
              </div>
            )}
          </div>

          {/* Actuator Controls + Authorized Codes */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 flex flex-col justify-between gap-4">
            <div className="space-y-3">
              <h2 className="font-semibold flex items-center gap-2">
                <Lock className="w-4 h-4 text-indigo-400" /> Actuator Controls (MQTT Downlink)
              </h2>
              <div className="grid grid-cols-2 gap-2">
                <button
                  disabled={cmdBusy}
                  onClick={() => sendActuator({ servo: 'unlock', led: true, buzzer: 'success', reason: 'Dashboard manual unlock' })}
                  className="flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-medium transition disabled:opacity-50"
                >
                  <Unlock className="w-4 h-4" /> Unlock Servo
                </button>
                <button
                  disabled={cmdBusy}
                  onClick={() => sendActuator({ servo: 'lock', led: false, reason: 'Dashboard manual lock' })}
                  className="flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition disabled:opacity-50"
                >
                  <Lock className="w-4 h-4" /> Lock Servo
                </button>
                <button
                  disabled={cmdBusy}
                  onClick={() => sendActuator({ led: !(esp?.led_on ?? false), reason: 'Dashboard toggle LED' })}
                  className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-amber-300 text-xs font-medium border border-slate-700 transition"
                >
                  <Lightbulb className="w-4 h-4" /> Toggle 5V LED
                </button>
                <button
                  disabled={cmdBusy}
                  onClick={() => sendActuator({ buzzer: 'alarm', reason: 'Dashboard test alarm' })}
                  className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-rose-300 text-xs font-medium border border-slate-700 transition"
                >
                  <Volume2 className="w-4 h-4" /> Test Buzzer
                </button>
              </div>
            </div>

            <div className="border-t border-slate-800 pt-4 space-y-2.5">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Authorized QR / Tracking Codes
              </div>
              <form onSubmit={addCode} className="flex gap-2">
                <input
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  placeholder="e.g. SLK-2026-0003"
                  className="flex-1 px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-xs focus:outline-none focus:border-indigo-500"
                />
                <button
                  type="submit"
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium inline-flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> Add
                </button>
              </form>
              <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
                {(state?.authorized_codes || []).map((code) => (
                  <span
                    key={code}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-800 text-xs font-mono text-slate-200 border border-slate-700"
                  >
                    {code}
                    <button onClick={() => removeCode(code)} className="text-slate-400 hover:text-rose-400">
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </span>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Historical Time-Series Charts (InfluxDB) */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold flex items-center gap-2">
                <Database className="w-5 h-5 text-indigo-400" /> Historical Time-Series Data (InfluxDB 2.7)
              </h2>
              <p className="text-xs text-slate-400">
                Source: <span className="font-mono text-indigo-300">{history.source}</span> • Aggregated via Flux query
              </p>
            </div>
            <div className="flex items-center gap-2">
              {['15m', '1h', '6h', '24h'].map((r) => (
                <button
                  key={r}
                  onClick={() => setHistoryRange(r)}
                  className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                    historyRange === r
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                  }`}
                >
                  {r}
                </button>
              ))}
              <button
                onClick={() => fetchHistory(historyRange)}
                className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
                title="Refresh history"
              >
                <RefreshCw className={`w-4 h-4 ${loadingHistory ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {/* Chart 1: Temp & Humidity */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
              <div className="text-xs font-medium text-slate-300 mb-2 flex items-center gap-1.5">
                <Droplets className="w-3.5 h-3.5 text-cyan-400" /> Temperature (°C) &amp; Humidity (%)
              </div>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={history.pi5}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tickFormatter={formatTimeShort} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }}
                      labelFormatter={formatTimeShort}
                    />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                    <ReferenceLine y={thresholds.temp_threshold_c || 35} stroke="#f43f5e" strokeDasharray="3 3" />
                    <Line type="monotone" dataKey="temp_c" name="Temp °C" stroke="#fb7185" dot={false} strokeWidth={2} />
                    <Line type="monotone" dataKey="humidity_pct" name="Humidity %" stroke="#38bdf8" dot={false} strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Chart 2: Distance & Light */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
              <div className="text-xs font-medium text-slate-300 mb-2 flex items-center gap-1.5">
                <Sun className="w-3.5 h-3.5 text-amber-400" /> Ultrasonic Distance (cm) &amp; Light (%)
              </div>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={history.esp32}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tickFormatter={formatTimeShort} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }}
                      labelFormatter={formatTimeShort}
                    />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                    <Area type="monotone" dataKey="distance_cm" name="Distance cm" stroke="#818cf8" fill="#818cf8" fillOpacity={0.18} />
                    <Area type="monotone" dataKey="light_pct" name="Light %" stroke="#fbbf24" fill="#fbbf24" fillOpacity={0.15} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Chart 3: Vibration */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
              <div className="text-xs font-medium text-slate-300 mb-2 flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-rose-400" /> MPU6050 Vibration (g)
              </div>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={history.pi5}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tickFormatter={formatTimeShort} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }}
                      labelFormatter={formatTimeShort}
                    />
                    <ReferenceLine y={thresholds.vibration_threshold_g || 0.8} stroke="#f43f5e" strokeDasharray="3 3" />
                    <Line type="monotone" dataKey="vibration_g" name="Vibration g" stroke="#a78bfa" dot={false} strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </section>

        {/* Bottom Row: MQTT Topics Overview & Alerts Feed */}
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* MQTT Topics Monitor */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <h2 className="font-semibold flex items-center gap-2">
              <Wifi className="w-4 h-4 text-indigo-400" /> MQTT Message Queue Topics (5 Active Topics)
            </h2>
            <div className="space-y-2">
              {TOPIC_META.map((item) => (
                <div
                  key={item.topic}
                  className="p-3 rounded-xl bg-slate-950/80 border border-slate-800 flex items-center justify-between gap-3"
                >
                  <div>
                    <div className="font-mono text-xs text-indigo-300">{item.topic}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      <span className="text-slate-300 font-medium">{item.source}</span> — {item.purpose}
                    </div>
                  </div>
                  <span className="px-2.5 py-1 rounded-lg bg-slate-800 text-xs font-mono text-emerald-300 shrink-0">
                    {state?.topic_stats?.[item.topic] ?? 0} msgs
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Alerts Feed */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <h2 className="font-semibold flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-rose-400" /> Real-Time Alerts &amp; AI Events
            </h2>
            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {(state?.recent_alerts || []).length === 0 ? (
                <div className="text-sm text-slate-500 text-center py-10">No alerts triggered yet. System nominal.</div>
              ) : (
                state.recent_alerts.map((a) => (
                  <div
                    key={a.alert_id}
                    className={`p-3 rounded-xl border text-xs space-y-1 ${
                      a.severity === 'critical'
                        ? 'bg-rose-950/30 border-rose-500/40'
                        : a.severity === 'warning'
                          ? 'bg-amber-950/30 border-amber-500/40'
                          : 'bg-cyan-950/30 border-cyan-500/40'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold flex items-center gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5" /> {a.title}
                      </span>
                      <span className="text-slate-400">{formatTimeShort(a.timestamp)}</span>
                    </div>
                    <p className="text-slate-300">{a.message}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}

function StatusBadge({ ok, label, icon: Icon }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${
        ok
          ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
          : 'bg-slate-800 text-slate-400 border-slate-700'
      }`}
    >
      <Icon className="w-3.5 h-3.5" />
      {label}
    </span>
  )
}

function MetricCard({ title, value, sub, icon: Icon, accent = 'indigo' }) {
  const colors = {
    indigo: 'text-indigo-400 bg-indigo-500/10 border-indigo-500/30',
    emerald: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30',
    amber: 'text-amber-400 bg-amber-500/10 border-amber-500/30',
    rose: 'text-rose-400 bg-rose-500/10 border-rose-500/30',
    sky: 'text-sky-400 bg-sky-500/10 border-sky-500/30',
    slate: 'text-slate-400 bg-slate-800 border-slate-700',
  }
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs text-slate-400 font-medium">{title}</span>
        <span className={`p-1.5 rounded-lg border ${colors[accent]}`}>
          <Icon className="w-4 h-4" />
        </span>
      </div>
      <div className="text-xl font-bold tracking-tight">{value}</div>
      <div className="text-[11px] text-slate-500 truncate">{sub}</div>
    </div>
  )
}
