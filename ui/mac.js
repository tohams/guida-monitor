"use strict";
const $ = id => document.getElementById(id);
const text = (id, value) => { if ($(id).textContent !== value) $(id).textContent = value; };
const visible = (id, show) => { $(id).hidden = !show; };
const icons = {
  focus:"M8 3H5a2 2 0 0 0-2 2v3m13-5h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m13-5v3a2 2 0 0 1-2 2h-3M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 12h.01",
  wheel:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M14.4 7a2.4 2.4 0 1 1-4.8 0 2.4 2.4 0 0 1 4.8 0M10 15a2.4 2.4 0 1 1-4.8 0 2.4 2.4 0 0 1 4.8 0M18.8 15a2.4 2.4 0 1 1-4.8 0 2.4 2.4 0 0 1 4.8 0",
  pencil:"M4 16 16 4q2-2 4 0t0 4L8 20l-5 1 1-5Zm10-10 4 4",
  expand: "M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6",
  moon: "M21 14A9 9 0 0 1 10 3a9.5 9.5 0 1 0 11 11Z",
  settings: "M4 6h8m4 0h4M4 12h3m4 0h9M4 18h10m4 0h2M16 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M11 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0M18 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  wifi: "M2 8Q12 0 22 8M5.5 12Q12 6.8 18.5 12M9 16Q12 13.6 15 16M12 20v-.5",
  arrow: "M4 12h16M13 5l7 7-7 7", play: "M6 4l13 8-13 8Z",
  stop: "M5 5h14v14H5Z", close: "M5 5l14 14M19 5 5 19",
  voice: "M3 9v6h4l6 5V4L7 9ZM16.5 9a5 5 0 0 1 0 6M19.4 5.8a9.5 9.5 0 0 1 0 12.4",
  screen: "M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2ZM8 21h8M12 17v4",
  target: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 1v5M12 18v5M1 12h5M18 12h5M12 11v2"
};
for (const el of document.querySelectorAll("[data-icon]")) {
  el.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="' + icons[el.dataset.icon] + '"/></svg>';
}
let state, session, frame = 0, eventId = 0, frames = [], events = [], range = 2, reports = false;
let lastId, lastDraw, loading, toastTimer, settings;
const initialView = {yaw: -1.00, pitch: 0.23};
const view = {...initialView};
const fmt = (n, places = 1, unit = '') => Number.isFinite(n) ? n.toFixed(places) + unit : '—';
const clock = t => new Date(t*1000).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit',second:'2-digit',hour12:false});
const elapsed = seconds => [seconds/3600, seconds/60%60, seconds%60].map(x => String(Math.floor(x)).padStart(2,'0')).join(':');
function toast(message) {
  const el = $('toast');
  (document.querySelector('dialog[open]') || document.body).append(el);
  clearTimeout(toastTimer);
  text('toast',message); el.hidden=false;
  toastTimer=setTimeout(()=>el.hidden=true,4000);
}

async function request(url, body) {
  const res = await fetch(url, {method: body ? 'POST' : 'GET', cache:'no-store',
    signal:AbortSignal.timeout(12000),
    ...(body ? {headers:{'Content-Type':'application/json','X-Guida':'1'},body:JSON.stringify(body)} : {})});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Request failed.');
  return data;
}
async function action(name, data = {}) {
  try {
    const result = await request('/api/'+name, name==='settings'?data:{session:session?.id, ...data});
    if (loading) await loading;
    await poll();
    return result;
  } catch (e) {toast(e.message);return null;}
}
function poll() {
  if (loading) return loading;
  loading = update().finally(()=>loading=null);
  return loading;
}
async function update() {
  let data;
  try {
    data=await request('/api/state?id='+(lastId || '')+'&f='+frame+'&e='+eventId);
  } catch(e) {
    visible('offline',true); $('service').className='status bad'; text('service','Offline');return;
  }
  visible('offline',false); $('service').className='status good'; text('service','Mac service online');
  state=data; session=data.session; settings=data.settings;
  if (lastId !== session?.id || lastDraw===undefined) {
    frames=[]; events=[]; frame=0; eventId=0; lastId=session?.id;
    $('ip').value=settings.ip;
    $('timeline').replaceChildren();
    lastDraw=null;
  }
  visible('audioWarning',!!data.voice.error);
  text('audioWarning',data.voice.error ? 'Audio issue · '+data.voice.error : '');
  if (session) {
    for (const f of session.frame) if(f.i>=frame){frames.push(f);frame=f.i+1;}
    frames=frames.filter(f=>session.t-f.t<1810);
    for (const e of session.eventi) if(e.id>eventId){events.push(e);eventId=e.id;}
    events=events.slice(-120);
  }
  display();
}
function display(){
  visible('idle',!reports && !session);
  visible('live',!reports && !!session);
  visible('reports',reports);
  $('sessionTab').setAttribute('aria-current',reports?'false':'page');
  $('reportsTab').setAttribute('aria-current',reports?'page':'false');
  if (!session && $('rigView').open) $('rigView').close();
  if ($('readings').open && $('readings').dataset.session!==session?.id) $('readings').close();
  if (reports) return;
  if (session) { renderSession(); return; }
  const v=state.voice;
  text('voiceLabel',settings.voce ? (v.voice || 'Unavailable')+' · '+settings.volume+'%' : 'Off');
  text('threshold',fmt(settings.soglia,2,'″')+' for '+settings.conferma_s+' s');
  $('sleepSwitch').setAttribute('aria-checked',String(settings.keep_awake));
  const key=[settings.tubo,settings.montatura,settings.support,settings.counterweight,innerWidth,innerHeight].join();
  if (key!==lastDraw) {
    paintSky(); drawMount('preview',{alt:45,az:0},45);
    lastDraw=key;
  }
}
async function showHistory() {
  reports=true;display();
  const history=$('history');
  try {
    const rows=await request('/api/history');
    history.replaceChildren();
    if (!rows.length) history.textContent='No reports yet. End a session or choose Save report while monitoring.';
    for (const row of rows) {
      const link=document.createElement('a');
      link.href=row.url; link.target='_blank'; link.rel='noopener';
      const time=document.createElement('time'), type=document.createElement('small'), go=document.createElement('b');
      time.textContent=new Date(row.date*1000).toLocaleString();
      type.textContent=row.demo?'Simulator':'ASIAIR';
      go.textContent='Open report ↗'; link.append(time,type,go);history.append(link);
    }
  } catch (e) {toast(e.message);}
}
function indicator(id,label,on){
  $(id).className=on?'good':'bad';text(id,label);
}
const labels={guida:'Guiding',assest:'Settling',pausa:'Alerts paused',flip:'Manual flip',af:'Autofocus',
  lost:'Guide star lost',calib:'Calibrating',ferma:'Guiding stopped',scollegato:'Connecting to ASIAIR',waiting:'Waiting for guiding'};
const captureStates={starting:'Preparing',exposing:'Exposing',downloading:'Finishing exposure',
  between:'Between frames',paused:'Paused',complete:'Complete',stopped:'Stopped',failed:'Failed',unknown:'Waiting for camera update'};
function exposureTime(seconds) {
  if (seconds==null) return '—';
  if (seconds>0 && seconds<1) return Math.round(seconds*1000)+' ms';
  const full=elapsed(seconds);
  return seconds>=3600?full:full.slice(3);
}
function progress(id,value,total) {
  const known=Number.isFinite(value) && total>0;
  visible(id,known);
  if (!known) return;
  $(id).max=total;
  $(id).value=Math.max(0,Math.min(total,value));
}
function renderFinish(run,now,showSeconds) {
  const end=run.estimated_finish;
  const show=Number.isFinite(end) && end>now;
  visible('runFinish',show);
  if (!show) return;
  const date=new Date(showSeconds?end*1000:Math.round(end/60)*60000);
  const today=new Date(now*1000), tomorrow=new Date(today);
  tomorrow.setDate(today.getDate()+1);
  const day=date.toDateString()===today.toDateString()?'':date.toDateString()===tomorrow.toDateString()
    ?'Tomorrow ':date.toLocaleDateString([], {month:'short',day:'numeric'})+' ';
  const format={hour:'numeric',minute:'2-digit'};
  if(showSeconds)format.second='2-digit';
  text('finishTime',day+date.toLocaleTimeString([],format));
  $('finishTime').dateTime=date.toISOString();
  const minutes=Math.ceil((end-now)/60);
  const left=showSeconds?Math.ceil(end-now)+'s':
    minutes>=60?Math.floor(minutes/60)+'h '+(minutes%60)+'m':minutes+'m';
  text('runLeft',left+' left in run');
  $('runFinish').title=showSeconds?'Includes exposures, dithering, settling, filter changes, autofocus and the meridian flip.':
    'Estimated end of all '+run.total+' frames at '+run.duration+' s per exposure'
    +(run.frame_gap!=null?', including typical gaps of '+fmt(run.frame_gap,1,' s'):'')+'. Times are local.';
}
const demoLabels={filter:'Filter change',autofocus:'Autofocus',flip:'Meridian flip',settling:'Guiding settling',
  dither:'Dithering',dither_settling:'Dither settling'};
let demoAnimation, flipProgress;
function renderRun(s) {
  cancelAnimationFrame(demoAnimation);
  flipProgress=undefined;
  const r=s.run;
  visible('runPanel',!!r);
  if(!r)return;
  renderFinish(r,s.t,s.demo_running);
  const finished=['complete','stopped','failed'].includes(r.state);
  const exposing=r.state==='exposing' && Number.isFinite(r.started);
  const operation=demoLabels[s.demo_phase], timing=exposing || !!operation;
  const seconds=timing?Math.max(0,s.t-(operation?s.demo_phase_start:r.started)):null;
  const length=operation?s.demo_phase_end-s.demo_phase_start:r.duration;
  const status=operation || captureStates[r.state] || captureStates.unknown;
  text('runTitle',finished?'Last run':'Current run');
  text('runMode',r.mode);
  text('captureState',status);
  $('captureState').dataset.alert=String(!!operation || ['paused','failed','unknown'].includes(r.state));
  const kind=r.frame_type?r.frame_type[0].toUpperCase()+r.frame_type.slice(1):'';
  text('targetLabel',r.target?'Target':'Frame type');
  text('runTarget',r.target || kind || '—');
  $('runTarget').title=r.target || '';
  text('runDetails',[r.target && kind,r.gain!=null?'Gain '+r.gain:'',
    r.filter_name?'Filter '+r.filter_name:r.filter_position!=null?'Filter —':''].filter(Boolean).join(' · '));
  $('runDetails').title=r.filter_name?'':r.filter_position!=null?'Waiting for the camera to identify the filter':'';
  const withFrames=!!(r.total || r.frame || r.completed!=null);
  visible('frameInfo',withFrames);
  $('runBody').classList.toggle('simple',!withFrames);
  text('frameCount',r.frame?'Frame '+r.frame+(r.total?' of '+r.total:''):r.total?r.total+' frames':'Frames');
  text('frameDone',r.completed==null?'':r.completed+' complete');
  progress('runProgress',r.completed,r.total);
  const group=r.group?'Group '+r.group+(r.groups?' of '+r.groups:''):'';
  const within=r.group_frame?'Frame '+r.group_frame+(r.group_total?' of '+r.group_total:''):'';
  text('groupDetails',operation?'Next exposure · Frame '+(r.completed+1)+' of '+r.total:
    [group,within].filter(Boolean).join(' · '));
  const duration=length?exposureTime(length):'';
  text('shotLabel',operation || 'Exposure');
  text('shotTime',timing?[exposureTime(Math.floor(seconds)),duration].filter(Boolean).join(' / '):duration || '—');
  $('shotProgress').setAttribute('aria-label',(operation || 'Exposure')+' elapsed');
  $('shotProgress').classList.toggle('operation',!!operation);
  progress('shotProgress',seconds,length);
  // Interpolate within the current step. Only the service advances the run.
  if(s.demo_running && timing && length && !matchMedia('(prefers-reduced-motion: reduce)').matches){
    const start=performance.now()-seconds*1000;
    let lastDrawAt=0;
    if(s.demo_phase==='flip')flipProgress=Math.min(1,seconds/length);
    const draw=t=>{
      if(s!==session || document.hidden || reports)return;
      const value=Math.min(length,Math.max(seconds,(t-start)/1000));
      $('shotProgress').value=value;
      if(s.demo_phase==='flip' && (t-lastDrawAt>=40 || value===length)){
        lastDrawAt=t;
        flipProgress=value/length;
        renderMount();
      }
      if(value<length)demoAnimation=requestAnimationFrame(draw);
    };
    demoAnimation=requestAnimationFrame(draw);
  }
  const left=timing && length?exposureTime(Math.max(0,Math.ceil(length-seconds)))+' left':'';
  const next={filter:'Autofocus next',autofocus:'Dither next',flip:'Guiding paused',settling:'Guiding resumed',
    dither:'Settling next',dither_settling:'Exposure next'};
  const details=operation?[left,next[s.demo_phase]]:
    exposing?[left,r.resumed?'Estimated':r.duration?r.duration+' s':''].filter(Boolean)
    :[status,clock(r.updated)];
  text('shotDetails',details.join(' · '));
  $('shotDetails').title=r.resumed?'Estimated from the exposure start before the monitor reconnected':'';
}
function renderDemo(s){
  visible('demoPanel',s.demo);
  if(!s.demo)return;
  const running=s.demo_running, plan=s.demo_plan;
  visible('simPreviews',!running);
  $('demoPanel').classList.toggle('running',running);
  text('simHint',s.monitor==='pausa'?'Resume alerts to hear previews.':
    !s.cfg.voce?'Turn on voice alerts in Settings.':'Play an alert on this Mac.');
  $('simFocus').disabled=!!s.af_da;
  $('simRun').disabled=!running && !!(s.af_da || s.flip);
  $('simRun').title=$('simRun').disabled?'Finish autofocus or exit manual flip mode first.':
    'Dither and settle between all exposures. Autofocus after filter changes. Meridian flip halfway through.';
  const frames=plan.filters.length*plan.per_filter;
  text('simPlan',frames+' frames · '+(frames-1)+' dithers · '+plan.total_seconds+' s');
  text('simRunLabel',running?'Stop Autorun':plan.started?'Run again':'Start Autorun');
  $('simRun').dataset.running=String(running);
  $('simRun').querySelector('path').setAttribute('d',icons[running?'stop':'play']);
  const steps=$('simSteps'), middle=Math.floor(plan.filters.length/2);
  const completed=plan.started?s.run?.completed || 0:0;
  const flipping=s.demo_phase==='flip' || s.demo_phase==='settling';
  if(!steps.children.length){
    plan.filters.forEach((label,i)=>{
      if(i===middle){
        const flip=document.createElement('li');
        flip.className='flipStep';
        flip.textContent='Flip';
        flip.title='Meridian flip';
        steps.append(flip);
      }
      const step=document.createElement('li'), name=document.createElement('b');
      name.textContent=label;
      step.append(name,document.createElement('span'));
      steps.append(step);
    });
  }
  const flip=steps.children[middle];
  flip.setAttribute('aria-current',flipping?'step':'false');
  flip.classList.toggle('done',!flipping && plan.started && plan.flipped);
  plan.filters.forEach((label,i)=>{
    const step=steps.children[i<middle?i:i+1];
    const count=Math.min(plan.per_filter,Math.max(0,completed-i*plan.per_filter));
    const active=running && !flipping && s.run?.filter_name===label;
    step.setAttribute('aria-current',active?'step':'false');
    step.classList.toggle('done',count===plan.per_filter);
    step.lastChild.textContent=count+'/'+plan.per_filter;
  });
}
function renderOptics(s){
  const o=s.optics || {};
  const waiting=!s.conn.camera?'Camera offline':o.reader==='reading'?'Reading ASIAIR…':'Awaiting ASIAIR';
  const sources={app:'Recorded',asiair:'ASIAIR app',sample:'AF sample',autofocus:'Autofocus'};
  const detail=(when,source)=>{
    if(!when)return waiting;
    if(s.demo)return 'Simulated';
    return (sources[source] || 'Reported')+' · '+clock(when);
  };
  const hasSteps=Number.isInteger(o.focus_position);
  text('focusPosition',hasSteps?o.focus_position.toLocaleString():'—');
  visible('focusUnits',hasSteps);
  text('focusStatus',s.af_da?'Autofocus running':o.focus_moving?'Moving':detail(o.focus_at,o.focus_source));
  const slot=Number.isInteger(o.filter_position)?'Slot '+(o.filter_position+1):'';
  text('activeFilter',o.filter_moving?'Changing':o.filter_name || slot || '—');
  $('activeFilter').dataset.filter=o.filter_name || '';
  $('activeFilter').title=o.filter_name || '';
  text('filterStatus',o.filter_moving?'Wheel moving':
    [o.filter_name && slot,detail(o.filter_at,o.filter_source)].filter(Boolean).join(' · '));
  const manual=s.conn.camera && !s.demo;
  const f=$('readingsForm').elements;
  const device=source=>source && source!=='app' && source!=='asiair';
  f.position.disabled=!manual || !!(s.af_da || o.focus_moving || device(o.focus_source));
  f.filter.disabled=!manual || !!(o.filter_moving || device(o.filter_source));
  visible('noteReadings',!f.position.disabled || !f.filter.disabled);
  if(f.position.disabled && f.filter.disabled && $('readings').open)$('readings').close();
  const missingFocus=!hasSteps && !f.position.disabled;
  const missingWheel=!slot && !o.filter_name && !f.filter.disabled;
  const retry=!!o.reader && o.reader!=='reading' && (missingFocus || missingWheel);
  visible('readerNotice',retry);
  if(retry){
    const hints={
      closed:'Open ASIAIR on this Mac and connect to the same device.',
      permission:'Enable Red Snake Reader in System Settings → Privacy & Security → Accessibility, then try again.',
      ambiguous:'Leave one ASIAIR imaging window open on this Mac.'
    };
    text('readerStatus',hints[o.reader] || (missingFocus ? 'Open the Focuser panel on the ASIAIR imaging screen.' :
      'Show the filter label on the ASIAIR imaging screen.'));
  }
}
function renderSession(){
  const s=session, c=s.camera, m=s.mount, v=state.voice, r=s.rms;
  text('mode',s.demo?'Simulator':'ASIAIR   ·   '+s.cfg.ip);
  renderRun(s);
  renderOptics(s);
  const waiting=s.monitor==='waiting' || (!s.n && s.monitor==='ferma');
  const looping=s.app_state==='Looping';
  let headline=s.monitor==='guida' && s.livello?'High guiding error':labels[s.monitor] || s.monitor;
  if(s.monitor!=='pausa' && ['flip','dither','dither_settling'].includes(s.demo_phase))headline=demoLabels[s.demo_phase];
  // Camera activity can coexist with a looping guider. Preserve any guiding alarm.
  if(waiting){
    headline='Waiting for guiding';
    if(s.run && s.run.state!=='unknown') {
      const active=['starting','exposing','downloading','between'].includes(s.run.state);
      headline=s.run.mode+(active?' in progress':' '+captureStates[s.run.state].toLowerCase());
    }
  }
  text('monitorState',headline);
  indicator('guide',!s.conn.guida?'Guider reconnecting':looping?'Guider looping':
    s.demo_running && s.app_state==='Paused'?'Guiding paused':'Guider connected',s.conn.guida);
  indicator('camera',s.conn.camera?'Camera connected':'Camera reconnecting',s.conn.camera);
  indicator('power',s.awake?'Mac held awake':'Idle sleep allowed',s.awake);
  const speaking=s.cfg.voce && v.available && !v.muted && !v.error;
  indicator('speech',speaking?(v.speaking?'Speaking':'Voice alerts on'):'Voice alerts off',speaking);
  visible('plotWait',!frames.length);
  text('plotWait',looping?'Guider looping · No guiding corrections':'Waiting for guide frames');
  visible('connectionHint',s.errors?.length>0);
  text('connectionHint', 'Check the ASIAIR address, Wi-Fi and Local Network access for Python in System Settings. Retrying automatically.');
  text('duration',elapsed(Math.max(0,s.t-s.started)));
  text('pause',s.monitor==='pausa'?'Resume alerts':'Pause alerts');
  renderDemo(s);
  for (const [id, value] of Object.entries({rms:r?.tot,ra:r?.ra,dec:r?.dec,limit:s.soglia}))
    text(id,fmt(value,2,'″'));
  $('rms').style.color=r?.tot>s.soglia?'var(--amber)':'var(--mint)';
  text('samples',r?'RMS over '+r.n+' guide frames · '+s.n.toLocaleString()+' received':s.n?'Waiting for fresh guide frames':'Guiding alarms start after the first guide frame.');
  const poleLabel = m.pole==='north'?'North celestial pole':m.pole==='south'?'South celestial pole':'';
  text('pier',s.demo_phase==='flip'?'Meridian flip':poleLabel || (m.pier ? m.pier+' pier side' : 'Side unknown'));
  $('mount').setAttribute('aria-label',(poleLabel || 'Telescope pointing')+'. Drag to rotate the view.');
  visible('mountWait',m.alt==null);
  $('mount').classList.toggle('idleRig',m.alt==null);
  text('alt',fmt(m.alt,1,'°'));
  const bearing=m.az==null?'':['N','NE','E','SE','S','SW','W','NW'][Math.round(m.az/45)%8];
  text('az',fmt(m.az,1,'°')+(bearing?' '+bearing:''));
  text('moon',fmt(s.luna.illum*100,0,'%'));
  text('moonAngle',fmt(s.luna.separation_deg,1,'°'));
  $('moonInfo').title=Number.isFinite(s.luna.separation_deg)
    ? 'Angle from the current telescope pointing to the center of the Moon'
    : 'Waiting for current telescope coordinates and observing site';
  renderMount();
  text('sensor',fmt(c.temp_sensore,1,' °C'));text('cooler',fmt(c.cooler,0,'%'));
  text('air',fmt(c.temp_air,1,' °C'));text('signal',fmt(c.wifi,0,' dBm'));
  text('manual',s.flip?'Exit flip mode':'Mute for flip');
  $('manual').disabled=s.monitor==='pausa' || !!s.demo_running;
  const loc=s.cfg.location_set;
  if(s.demo_running){
    text('flipInfo',s.demo_phase==='flip'?'Mount switching sides. Guiding is paused.':
      s.demo_phase==='settling'?'Flip complete. Guiding is settling on the '+m.pier+' side.':
      s.demo_plan.flipped?'Flip complete. Guiding resumed on the '+m.pier+' side.':
      'The simulator will switch pier sides after frame '+s.run.total/2+'.');
  }else{
  text('flipInfo',s.flip?'Guiding alerts are suspended until the mount changes sides and guiding resumes.':
    !loc?'Set your location for a forecast. Pier-side alerts work without it.':
    !s.oggetto && m.pole?'Point at an imaging target before setting a flip forecast.':
    !s.oggetto?'Use the mount’s current pointing to predict the next flip. Refresh after a target change.':
    s.oggetto.flip?'Estimated at '+clock(s.oggetto.flip)+' · '+(s.oggetto.flip>s.t?elapsed(s.oggetto.flip-s.t)+' left':'due now'):'Transit passed for this target.');
  }
  text('target',!loc?'Set location':s.oggetto?'Clear forecast':'Use current pointing');
  $('target').disabled=!!(loc && !s.oggetto && (m.alt==null || m.pole));
  if ($('timeline').dataset.rendered !== s.id+':'+eventId) {
    const items=events.slice().reverse().map(e=>{
      const li=document.createElement('li'), time=document.createElement('time');
      time.textContent=clock(e.t); li.dataset.kind=e.tipo;
      li.append(time,document.createTextNode(e.testo));return li;
    });
    $('timeline').replaceChildren(...items);$('timeline').dataset.rendered=s.id+':'+eventId;
  }
  plot();
}

function drawing(id){
  const el=$(id), dpr=Math.min(devicePixelRatio||1,2);
  const {width:w,height:h}=el.getBoundingClientRect();
  el.width=Math.max(1,Math.round(w*dpr)); el.height=Math.max(1,Math.round(h*dpr));
  const ctx=el.getContext('2d');ctx.scale(dpr,dpr);
  return [ctx,w,h];
}
function paintSky(){
  const [ctx,w,h]=drawing('sky');
  let seed=17891;
  const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
  const haze=ctx.createRadialGradient(w*.8,h*.45,0,w*.8,h*.45,w*.46);
  haze.addColorStop(0,'#184556');haze.addColorStop(.66,'#162c4b');haze.addColorStop(1,'#091225');
  ctx.fillStyle=haze;ctx.fillRect(0,0,w,h);
  for(let i=0;i<4700;i++){
    const x=rand()*w, y=i<2200?rand()*h: h*(1.4-x/w*1.36+(rand()+rand()+rand()-1.5)*.29);
    const r=Math.pow(rand(),8);
    ctx.fillStyle='rgba(199,228,255,'+(i<2200?.16+.72*r:.09+.24*r)+')';
    ctx.beginPath();ctx.arc(x,y,.25+r*(i<2200?1:.5),0,Math.PI*2);ctx.fill();
    if (i<2200 && r>.96) {
      ctx.fillStyle='#b8f1ff55';ctx.fillRect(x-.45,y-4,.9,8);ctx.fillRect(x-4,y-.45,8,.9);
    }
  }
  for(let layer=0;layer<4;layer++){
    ctx.beginPath();ctx.moveTo(0,h);
    for(let x=0;x<w+2;x++){
      const y=h*(.75+.064*layer)+h*(.04*Math.sin(x*.012+layer*3)+.025*Math.cos(x*.029+layer)
        +.015*Math.sin(x*.082+layer*5)+.005*Math.cos(x*.3)+rand()*.006);
      ctx.lineTo(x,y);
    }
    ctx.lineTo(w,h);ctx.fillStyle=['#243f55','#172e42','#102036','#0b1729'][layer];ctx.fill();
  }
}
function renderMount(){
  if(!session)return;
  const m=session.mount, expanded=$('rigView').open;
  if (expanded) {
    const label=name=>$('preferences').elements[name].querySelector('option[value="'+settings[name]+'"]').textContent;
    const gear=[label('tubo'),label('montatura'),label('support')];
    if(settings.montatura==='am5' && settings.counterweight==='black5')gear.push('5 kg black counterweight');
    text('rigDetails',gear.join('  ·  '));
    text('rigTitle',session.demo_phase==='flip'?'Meridian flip':m.pole?$('pier').textContent:'Mount');
    text('rigStatus',m.alt==null?'Preview only · Waiting for mount position':
      'Alt '+$('alt').textContent+'   ·   Az '+$('az').textContent+'   ·   Moon angle '+$('moonAngle').textContent);
  }
  drawMount(expanded?'rigCanvas':'mount',m,m.latitude ?? (session.cfg.location_set?session.cfg.lat:45),flipProgress);
}
function drawMount(id,m,lat,flipProgress){
  const el=$(id), preview=m.alt==null, {width,height}=el.getBoundingClientRect();
  if (!width || !height) return;
  const key=[width,height,devicePixelRatio,m.alt,m.az,m.pier,lat,flipProgress,view.yaw,view.pitch,
    settings.montatura,settings.tubo,settings.support,settings.counterweight].join();
  if (el.dataset.drawn===key) return;
  const [ctx,w,h]=drawing(id);
  if (preview) m={alt:lat,az:0};
  Montatura3D.disegna(ctx,w,preview?h-32:h,{alt:m.alt,az:m.az,pier:m.pier||'West',lat,view,flipProgress,
    montatura:settings.montatura,tubo:settings.tubo,support:settings.support,counterweight:settings.counterweight,
    ovest:'W',colori:{linea:'#405976',testo:'#a5b8cf',nord:'#ffb499',acc:'#74dbca'}});
  el.dataset.drawn=key;
}
function plot(){
  const [ctx,w,h]=drawing('chart'), end=session.t, start=end-range*60;
  const recent=frames.filter(f=>f.t>=start);
  const max=Math.max(1,...recent.map(f=>Math.max(Math.abs(f.ra),Math.abs(f.dec))));
  const limit=Math.ceil(max*2)/2, bottom=h-24;
  const X=t=>38+(w-48)*(t-start)/(end-start), Y=v=>(bottom+8)/2-v/limit*(bottom-8)/2;
  ctx.font='11px system-ui';ctx.fillStyle='#90a7bd';ctx.textAlign='right';
  for(const val of [-1,-.5,0,.5,1]){
    const y=Y(val*limit);
    ctx.fillText(fmt(val*limit,2),32,y+4);ctx.strokeStyle=val?'#243449':'#415574';
    ctx.beginPath();ctx.moveTo(38,y);ctx.lineTo(w-10,y);ctx.stroke();
  }
  const ticks=w<400?2:4;
  for(let i=0;i<=ticks;i++){
    const t=start+(end-start)*i/ticks;
    ctx.textAlign=i===0?'left':i===ticks?'right':'center';
    ctx.fillText(new Date(t*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:range<5?'2-digit':undefined,hour12:false}),X(t),h-2);
  }
  // One marker per dither, even when the guider returns several flagged samples.
  const dithers=session.demo?recent.filter((f,i)=>f.dither && !recent[i-1]?.dither):[];
  visible('ditherKey',dithers.length>0);
  if(dithers.length){
    ctx.save();
    ctx.strokeStyle='#ffc382';ctx.setLineDash([3,4]);ctx.beginPath();
    for(const f of dithers){ctx.moveTo(X(f.t),8);ctx.lineTo(X(f.t),bottom);}
    ctx.stroke();ctx.restore();
  }
  for (const key of ['ra','dec']){
    ctx.strokeStyle=key==='ra'?'#70baff':'#c0a3ff';ctx.lineWidth=1.6;ctx.beginPath();
    let prev=0;
    for(const f of recent){
      if(f.t-prev>15)ctx.moveTo(X(f.t),Y(f[key]));else ctx.lineTo(X(f.t),Y(f[key]));
      prev=f.t;
    }
    ctx.stroke();
  }
}
$('expandMount').onclick=()=>{$('rigView').showModal();renderMount();};
$('rigView').onclose=renderMount;
$('resetView').onclick=()=>{Object.assign(view,initialView);renderMount();};
for (const canvas of [$('mount'),$('rigCanvas')]) {
  let drag, pending;
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{
    if(!drag||!session||!canvas.hasPointerCapture(e.pointerId))return;
    view.yaw+=(e.clientX-drag[0])*.012;
    view.pitch=Math.max(-1.25,Math.min(1.25,view.pitch+(e.clientY-drag[1])*.012));
    drag=[e.clientX,e.clientY];
    if (!pending) pending=requestAnimationFrame(()=>{pending=null;renderMount();});
  };
  canvas.onlostpointercapture=()=>{drag=null;};
}
for(const b of document.querySelectorAll('[data-minutes]')) b.onclick=()=>{
  range=Number(b.dataset.minutes);
  for(const option of document.querySelectorAll('[data-minutes]')) option.setAttribute('aria-pressed',String(option===b));
  plot();
};
$('readApp').onclick=()=>action('readapp');
$('noteReadings').onclick=()=>{
  const f=$('readingsForm');
  f.reset();
  $('readings').dataset.session=session.id;
  for(const name of ['position','filter'])f.elements[name].parentElement.hidden=f.elements[name].disabled;
  $('readings').showModal();
};
$('readingsForm').onsubmit=async e=>{
  e.preventDefault();
  const f=e.target.elements, data={};
  if(!f.position.disabled && f.position.value)data.position=Number(f.position.value);
  if(!f.filter.disabled && f.filter.value)data.filter=f.filter.value;
  if(!Object.keys(data).length)return toast('Enter at least one reading.');
  if(await action('readings',data))$('readings').close();
};
function showSettings(){
  if(!settings)return;
  const f=$('preferences').elements;
  for(const input of f){
    if(!input.name)continue;
    if(input.type==='checkbox')input.checked=settings[input.name];
    else input.value=['lat','lon'].includes(input.name)&&!settings.location_set?'':settings[input.name];
  }
  f.volume.oninput=()=>text('volumeLabel',f.volume.value+'%');f.volume.oninput();
  f.montatura.onchange=()=>visible('counterweightField',f.montatura.value==='am5');
  f.montatura.onchange();
  $('settings').showModal();document.querySelector('.scroll').scrollTop=0;
}
$('preferences').onsubmit=async e=>{
  e.preventDefault();const data={};
  for(const input of e.target.elements){
    if(!input.name)continue;
    data[input.name]=input.type==='checkbox'?input.checked:['select-one','text'].includes(input.type)?input.value:Number(input.value);
  }
  const lat=e.target.elements.lat.value, lon=e.target.elements.lon.value;
  if(Boolean(lat)!==Boolean(lon))return toast('Enter both coordinates or leave both blank.');
  data.location_set=Boolean(lat && lon);
  if(await action('settings',data)){
    $('settings').close();toast('Settings saved');
  }
};
$('settingsButton').onclick=$('editThreshold').onclick=showSettings;
for (const button of document.querySelectorAll('.close')) button.onclick=()=>button.closest('dialog').close();
$('startForm').onsubmit=async e=>{e.preventDefault();await action('start',{ip:$('ip').value.trim()});};
$('demo').onclick=()=>action('start',{demo:true});
$('sleepSwitch').onclick=()=>action('settings',{keep_awake:!settings.keep_awake});
$('activeTest').onclick=$('testVoice').onclick=$('tryVoice').onclick=async e=>{
  const volume=e.currentTarget.id==='tryVoice'?Number($('preferences').elements.volume.value):settings.volume;
  if(await action('voice',{volume}))toast('Voice test queued on this Mac');
};
$('sessionTab').onclick=()=>{reports=false;lastDraw=null;if(state)display();};
$('reportsTab').onclick=showHistory;
$('end').onclick=()=>$('finish').showModal();
$('confirmEnd').onclick=async()=>{
  $('confirmEnd').disabled=true;
  const result=await action('end');
  $('confirmEnd').disabled=false;$('finish').close();
  if(result)toast('Session ended. Report saved in Reports.');
};
$('save').onclick=async()=>{if(await action('report'))toast('Report saved in Reports');};
$('simRun').onclick=async()=>{
  $('simRun').disabled=true;
  try {await action(session.demo_running?'stoprun':'run');}
  finally {$('simRun').disabled=false;}
};
$('simFocus').onclick=()=>action('focus');
$('simFlip').onclick=()=>action('side');
$('simChangeFilter').onclick=()=>action('filter',{filter:$('simFilter').value});
$('simAutorun').onclick=()=>action('autorun');
$('manual').onclick=()=>action('flip');
$('pause').onclick=()=>action('pause');
$('target').onclick=()=>session.cfg.location_set?action('target',{clear:!!session.oggetto}):showSettings();
function red(on){
  document.documentElement.classList.toggle('red',on);
  $('night').setAttribute('aria-pressed',String(on));
  try{localStorage.guidaRed=String(on);}catch{}
}
try{red(localStorage.guidaRed==='true');}catch{}
$('night').onclick=()=>red(!document.documentElement.classList.contains('red'));
window.addEventListener('resize',()=>{lastDraw=null;if(state)display();});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll();});
poll();
setInterval(()=>{if(!document.hidden)poll();},1000);
