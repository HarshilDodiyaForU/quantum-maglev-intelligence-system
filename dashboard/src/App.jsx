import { useState, useEffect, useCallback, useRef } from 'react';
import mqtt from 'mqtt';
import { 
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine, 
  ScatterChart, Scatter, ZAxis
} from 'recharts';
import { 
  BeakerIcon, AdjustmentsHorizontalIcon, ChartBarIcon, PowerIcon, BoltIcon, ExclamationTriangleIcon, CpuChipIcon 
} from '@heroicons/react/24/outline';

const BROKER_URL = 'ws://broker.hivemq.com:8000/mqtt';
const SESSION = 'proto3';
const TOPIC_TELEMETRY = `antigravity/${SESSION}/telemetry`;
const TOPIC_TUNING = `antigravity/${SESSION}/tuning`;
const TOPIC_CONTROL = `antigravity/${SESSION}/control`;
const TOPIC_DISTURBANCE = `antigravity/${SESSION}/disturbance`;

export default function App() {
  const [client, setClient] = useState(null);
  const [data, setData] = useState([]);
  const [phaseData, setPhaseData] = useState([]);
  const phaseBufferRef = useRef([]);

  const [status, setStatus] = useState('Disconnected');
  const [currentTelem, setCurrentTelem] = useState(null);
  
  const [tuning, setTuning] = useState({ Kp: 1500, Ki: 50, Kd: 100, noise: 0.2, delay: 2 });
  const [control, setControl] = useState({ setpoint: 40, enabled: true, mode: 'manual' });

  useEffect(() => {
    const mqttClient = mqtt.connect(BROKER_URL, {
      clientId: `antigravity_dash_${Math.random().toString(16).slice(3)}`,
      protocol: 'ws',
    });

    mqttClient.on('connect', () => {
      setStatus('Connected');
      mqttClient.subscribe(TOPIC_TELEMETRY);
      setClient(mqttClient);
      
      setTimeout(() => {
        publishTuning(tuning, mqttClient);
        publishControl(control, mqttClient);
      }, 500);
    });

    mqttClient.on('message', (topic, message) => {
      if (topic === TOPIC_TELEMETRY) {
        try {
          const payload = JSON.parse(message.toString());
          
          // Enhanced Engineering Stability Index
          const variance = payload.variance || 0;
          const predErr = payload.prediction_error / 1000 || 0; 
          const conf = payload.ml_confidence || 100;
          let calculatedStability = 100 - (variance * 10000 + predErr * 5000 + (100 - conf));
          
          // Hard bounds for realistic visualization
          if (payload.y_actual >= 99 || payload.y_actual <= 5.5) calculatedStability = 0;
          calculatedStability = Math.max(0, Math.min(100, calculatedStability));
          
          payload.stability_index = calculatedStability;
          setCurrentTelem(payload);
          
          setData(prev => {
            const newData = [...prev, payload];
            return newData.length > 60 ? newData.slice(-60) : newData; 
          });

          // Phase plot using Kalman Velocity
          phaseBufferRef.current.push({ x: payload.y_estimated, y: payload.velocity });
          if (phaseBufferRef.current.length > 200) {
            phaseBufferRef.current.shift();
          }
          setPhaseData([...phaseBufferRef.current]);

        } catch (e) { }
      }
    });

    mqttClient.on('close', () => setStatus('Disconnected'));
    return () => mqttClient.end();
  }, []);

  const publishTuning = useCallback((params, mqttClient = client) => {
    if (mqttClient) {
      mqttClient.publish(TOPIC_TUNING, JSON.stringify({
        Kp: params.Kp, Ki: params.Ki, Kd: params.Kd,
        noise_std: params.noise / 1000, delay_steps: params.delay
      }));
    }
  }, [client]);

  const publishControl = useCallback((params, mqttClient = client) => {
    if (mqttClient) {
      mqttClient.publish(TOPIC_CONTROL, JSON.stringify({
        setpoint: params.setpoint, enabled: params.enabled, mode: params.mode
      }));
    }
  }, [client]);

  const injectDisturbance = (type, value) => {
    if (client) {
      const payload = type === 'force_spike' ? { type, magnitude: value } : { type, duration: value };
      client.publish(TOPIC_DISTURBANCE, JSON.stringify(payload));
    }
  };

  const handleTuningChange = (e) => {
    const { name, value } = e.target;
    const newTuning = { ...tuning, [name]: parseFloat(value) };
    setTuning(newTuning);
    publishTuning(newTuning);
  };

  return (
    <div className="min-h-screen p-4 pl-6 relative">
      {/* Header */}
      <header className="flex justify-between items-center mb-6 glass-panel py-3 px-6 border-b-2 border-brand-accent/30">
        <div className="flex items-center gap-3">
          <BeakerIcon className="w-7 h-7 text-brand-accent" />
          <h1 className="text-xl font-bold tracking-tight text-white uppercase">Research Platform <span className="text-slate-500 font-light">// PHASE 3: ML + KF</span></h1>
        </div>
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2 px-3 py-1 bg-slate-800 rounded-md">
            <span className={`w-2 h-2 rounded-full ${status === 'Connected' ? 'bg-brand-success animate-pulse' : 'bg-brand-danger'}`}></span>
            <span className="text-xs tracking-wider text-slate-300 uppercase">{status}</span>
          </div>
          <button onClick={() => {
              const newC = { ...control, enabled: !control.enabled };
              setControl(newC); publishControl(newC);
            }} 
            className={`flex items-center gap-2 px-6 py-2 rounded-md font-bold uppercase text-sm tracking-wider transition-all ${
              control.enabled ? 'bg-brand-danger text-white hover:bg-red-600 shadow-[0_0_15px_rgba(239,68,68,0.5)]' : 'bg-brand-success text-white hover:bg-green-600'
            }`}>
            <PowerIcon className="w-4 h-4" /> {control.enabled ? 'E-STOP' : 'ENABLE SYS'}
          </button>
        </div>
      </header>

      <div className="grid grid-cols-12 gap-4 h-[calc(100vh-110px)]">
        
        {/* Left Col: Tuning & Control */}
        <aside className="col-span-12 lg:col-span-3 flex flex-col gap-4 h-full overflow-y-auto pr-1 pb-4">
          
          <div className="glass-panel p-5 bg-gradient-to-br from-indigo-900/40 to-slate-900/90 border border-indigo-500/30">
            <h2 className="text-xs tracking-widest text-indigo-400 uppercase font-semibold mb-3 flex items-center gap-2"><CpuChipIcon className="w-4 h-4"/> System Health</h2>
            <div className="flex flex-col gap-2 relative">
                <MetricCard label="Stability Index" value={currentTelem ? currentTelem.stability_index.toFixed(1) : "0.0"} unit="/ 100" 
                  valueClass={currentTelem?.stability_index > 80 ? 'text-brand-success' : currentTelem?.stability_index > 40 ? 'text-brand-warning' : 'text-brand-danger'} 
                  progress={currentTelem?.stability_index} small={false}/>
                {currentTelem?.anomaly_flag && (
                    <div className="bg-brand-danger/20 border border-brand-danger rounded p-2 text-center animate-pulse mt-2">
                        <span className="text-brand-danger text-xs font-bold tracking-widest uppercase">Anomaly Detected!</span>
                    </div>
                )}
            </div>
            
            <h2 className="text-[10px] tracking-widest text-slate-500 uppercase font-semibold mt-6 mb-2">Authority Negotiation</h2>
            <div className="flex flex-col gap-2">
              {['manual', 'assisted', 'auto'].map((modeStr) => (
                <button key={modeStr} 
                  onClick={() => {
                    const newC = { ...control, mode: modeStr };
                    setControl(newC); publishControl(newC);
                  }}
                  className={`py-1.5 px-3 rounded font-bold text-[10px] uppercase tracking-wider text-left border ${
                    control.mode === modeStr ? 'bg-indigo-500/20 border-indigo-400 text-indigo-300' : 'bg-slate-800 border-slate-700 text-slate-500 hover:border-slate-500'
                  }`}>
                  {modeStr}
                </button>
              ))}
            </div>
          </div>

          <div className="glass-panel p-5">
            <h2 className="text-sm tracking-widest text-slate-400 border-b border-slate-700 pb-1 uppercase font-semibold mb-3">Tuning & Targets</h2>
            <div className="space-y-4">
              <Slider label="Kp (Proportional)" name="Kp" value={tuning.Kp} min={0} max={3000} step={10} onChange={handleTuningChange} />
              <Slider label="Ki (Integral)" name="Ki" value={tuning.Ki} min={0} max={500} step={1} onChange={handleTuningChange} />
              <Slider label="Kd (Derivative)" name="Kd" value={tuning.Kd} min={0} max={500} step={5} onChange={handleTuningChange} />
              
              <div className="mt-4 border-t border-slate-700 pt-3">
                <Slider label="Setpoint (Altitude Target)" name="setpoint" value={control.setpoint} min={10} max={90} step={1} 
                  onChange={(e) => {
                    const newC = { ...control, setpoint: parseFloat(e.target.value) };
                    setControl(newC); publishControl(newC);
                  }} unit="mm" />
              </div>
            </div>
          </div>

          <div className="glass-panel p-5 border border-brand-warning/30 bg-brand-warning/5">
            <h2 className="text-sm tracking-widest text-brand-warning uppercase font-semibold mb-4 flex items-center gap-2"><BoltIcon className="w-4 h-4"/> Disturbance Injector</h2>
            <div className="grid grid-cols-2 gap-2 mb-4">
              <button onClick={() => injectDisturbance('force_spike', 0.8)} className="bg-slate-800 hover:bg-slate-700 text-white text-[10px] py-1.5 rounded uppercase">+ Force Spike</button>
              <button onClick={() => injectDisturbance('force_spike', -0.8)} className="bg-slate-800 hover:bg-slate-700 text-white text-[10px] py-1.5 rounded uppercase">- Force Spike</button>
              <button onClick={() => injectDisturbance('blackout', 25)} className="col-span-2 bg-red-900/50 hover:bg-red-800/80 text-white text-[10px] py-1.5 rounded uppercase border border-red-500/50">Sensor Blackout (1000ms)</button>
            </div>
          </div>
          
        </aside>

        {/* Center/Right Col: Telemetry and Charts */}
        <main className="col-span-12 lg:col-span-9 flex flex-col gap-4">
          
          <div className="grid grid-cols-4 gap-4">
            <MetricCard label="Estimated Z (KF)" value={currentTelem ? currentTelem.y_estimated.toFixed(2) : "0.00"} unit="mm" valueClass="text-brand-accent"/>
            <MetricCard label="Measured Z (Raw)" value={currentTelem ? currentTelem.y_measured.toFixed(2) : "0.00"} unit="mm" valueClass="text-slate-400"/>
            <MetricCard label="Kalman Velocity" value={currentTelem ? currentTelem.velocity.toFixed(1) : "0.0"} unit="mm/s" />
            <MetricCard label="Command Signal" value={currentTelem ? currentTelem.control_signal.toFixed(1) : "0.0"} unit="%" progress={currentTelem?.control_signal} />
          </div>

          <div className="grid grid-cols-12 gap-4 flex-1 min-h-0">
            
            {/* Main Position Chart */}
            <div className="col-span-8 glass-panel p-4 flex flex-col relative">
               {currentTelem?.anomaly_flag && 
                <div className="absolute top-2 right-4 flex items-center gap-2 text-brand-warning bg-brand-warning/10 px-3 py-1 rounded border border-brand-warning/30 z-10">
                  <ExclamationTriangleIcon className="w-5 h-5"/> <span className="text-xs font-bold uppercase">ML PREDICTS INSTABILITY</span>
                </div>}

              <h2 className="text-xs tracking-widest text-slate-400 absolute top-4 left-4 z-10">Kalman State vs Raw Sensor</h2>
              <div className="absolute top-4 right-4 z-10 text-[10px] flex gap-3 text-slate-500">
                <span className="text-brand-accent">🟦 KF Estimated</span>
                <span className="text-slate-500 border-b border-dashed border-slate-500">⬛ Raw Noisy</span>
              </div>
              
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data} margin={{ top: 30, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" vertical={false} />
                  <XAxis dataKey="time" hide={true} />
                  <YAxis domain={[-10, 110]} reversed={true} stroke="#64748b" tick={{fill: '#64748b', fontSize: 12}} />
                  <ReferenceLine y={0} stroke="#ef4444" strokeWidth={1} />
                  <ReferenceLine y={control.setpoint} stroke="#22c55e" strokeDasharray="3 3" strokeWidth={2} />
                  
                  <Line type="monotone" dataKey="y_estimated" stroke="#38bdf8" strokeWidth={2} dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="y_measured" stroke="#64748b" strokeWidth={1} strokeDasharray="2 2" dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>

            {/* Phase Plot Chart */}
            <div className="col-span-4 glass-panel p-4 flex flex-col relative">
              <h2 className="text-xs tracking-widest text-slate-400 absolute top-4 left-4 z-10">KF Trajectory (Y vs V)</h2>
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 30, right: 10, left: -20, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="x" type="number" domain={[0, 100]} stroke="#64748b" tick={{fontSize: 10}} />
                  <YAxis dataKey="y" type="number" domain={[-100, 100]} stroke="#64748b" tick={{fontSize: 10}} />
                  <ZAxis range={[10, 10]} />
                  <ReferenceLine x={control.setpoint} stroke="#22c55e" strokeDasharray="3 3" />
                  <ReferenceLine y={0} stroke="#475569" strokeDasharray="3 3" />
                  <Scatter data={phaseData} fill="#38bdf8" isAnimationActive={false} opacity={0.6} shape="circle" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>

            {/* Bottom Error & Data Streams */}
            <div className="col-span-12 grid grid-cols-2 gap-4 h-1/3 min-h-[150px]">
              
              <div className="glass-panel p-3 relative flex flex-col">
                <h2 className="text-[10px] tracking-widest text-slate-400 mb-2 uppercase">Prediction Error (mm) - ML Input</h2>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data}>
                    <YAxis domain={[0, 10]} hide />
                    <Line type="monotone" dataKey="prediction_error" stroke="#eab308" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <div className="glass-panel p-3 relative flex flex-col">
                <h2 className="text-[10px] tracking-widest text-slate-400 mb-2 uppercase">Command Signal History (PWM %)</h2>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data}>
                    <YAxis domain={[0, 100]} hide />
                    <Line type="stepAfter" dataKey="control_signal" stroke="#a855f7" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>

            </div>

          </div>
        </main>
      </div>
    </div>
  );
}

function Slider({ label, name, value, min, max, step, onChange, unit }) {
  return (
    <div className="flex flex-col">
      <div className="flex justify-between items-end mb-1">
        <label className="text-[11px] uppercase tracking-wider text-slate-400">{label}</label>
        <span className="text-sm font-bold text-white">{value}<span className="text-[10px] text-slate-500 font-normal">{unit}</span></span>
      </div>
      <input 
        type="range" name={name} min={min} max={max} step={step} value={value} onChange={onChange}
        className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-brand-accent focus:outline-none focus:ring-1 focus:ring-brand-accent"
      />
    </div>
  );
}

function MetricCard({ label, value, unit, valueClass = "text-white", progress = null, small = false }) {
  return (
    <div className={`glass-panel flex flex-col justify-center relative overflow-hidden h-full ${small ? 'p-3 min-h-[60px]' : 'p-4 min-h-[90px]'}`}>
      <h3 className="text-[9px] uppercase tracking-widest text-slate-500 font-bold mb-1 relative z-10">{label}</h3>
      <div className="flex items-baseline gap-1 relative z-10 mt-auto">
        <span className={`${small ? 'text-xl' : 'text-3xl'} font-light font-mono tracking-tight ${valueClass}`}>{value}</span>
        {unit && <span className="text-xs text-slate-500 font-medium mb-1">{unit}</span>}
      </div>
      {progress !== null && (
        <div className="absolute bottom-0 left-0 w-full h-1 bg-slate-800 z-0">
          <div className="h-full bg-current transition-all duration-300" style={{ width: `${progress}%` }}></div>
        </div>
      )}
    </div>
  );
}
