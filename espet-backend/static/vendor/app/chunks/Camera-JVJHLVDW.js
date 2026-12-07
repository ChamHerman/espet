import{a as xe}from"./chunk-X4JEXKH6.js";import{a as T}from"./chunk-W5ZQ755N.js";import{E as k,F as u,I as pe,J as ue,M as fe,U as ge,W as be,Y as L,_ as g,a as Oe,aa as he,ba as we,da as _e,i as G,l as U,u as I}from"./chunk-LQ5UHXJE.js";import{d as Z}from"./chunk-NM6J3ND7.js";var n=Z(Oe(),1);var e=Z(ue(),1),{Text:De}=pe,ee=8,We=fe(({css:t})=>({head:t`
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 14px;
  `,title:t`
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-weight: 600;
    font-size: 15px;
  `,frame:t`
    position: relative;
    border-radius: 16px;
    overflow: hidden;
    background: #000;
    border: 1px solid rgba(255, 255, 255, 0.12);
    aspect-ratio: 16 / 10;
    display: grid;
    place-items: center;
  `,img:t`
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
  `,overlayLayer:t`
    position: absolute;
    pointer-events: none;
    z-index: 2;
    overflow: hidden;
  `,faceBox:t`
    position: absolute;
    border-radius: 10px;
    transition: left 180ms ease-out, top 180ms ease-out, width 180ms ease-out, height 180ms ease-out;
  `,faceCorner:t`
    position: absolute;
    width: 14px;
    height: 14px;
    border-style: solid;
    border-color: inherit;
  `,faceLabel:t`
    position: absolute;
    left: 0;
    transform: translateY(calc(-100% - 6px));
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    line-height: 1.25;
    white-space: nowrap;
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
  `,faceLabelInside:t`
    top: 6px;
    left: 6px;
    transform: none;
  `,off:t`
    display: grid;
    place-items: center;
    gap: 12px;
    padding: 30px;
    text-align: center;
    color: #737373;
    height: 100%;
  `,liveTag:t`
    position: absolute;
    top: 12px;
    left: 14px;
    z-index: 3;
  `,stopIcon:t`
    transform: rotate(180deg);
  `,controls:t`
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
    margin-top: 16px;
  `,telemetry:t`
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 12px;
  `,ownerPanel:t`
    display: flex;
    flex-direction: column;
    gap: 10px;
    margin-top: 14px;
    padding: 12px 14px;
    border-radius: 14px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.09);
  `,panelRow:t`
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  `,ownerAlert:t`
    color: #8fd9ae;
    border: 1px solid rgba(143, 217, 174, 0.28);
    background: rgba(143, 217, 174, 0.1);
    border-radius: 999px;
    padding: 5px 10px;
    font-size: 13px;
  `,meta:t`
    margin-top: 10px;
    font-size: 12px;
    color: #737373;
  `}));function Fe(t){return t?.latest_device_id||t?.devices?.[0]?.device_id||"espet_s3_01"}function Ge(t,b,p,i){if(t<=0||b<=0||p<=0||i<=0)return null;let P=Math.min(t/p,b/i),o=p*P,R=i*P;return{left:(t-o)/2,top:(b-R)/2,width:o,height:R}}function Ue(t){return t.owner_match||t.label==="Owner"?{border:"#8fd9ae",bg:"rgba(143, 217, 174, 0.14)",pillBg:"rgba(12, 24, 17, 0.82)",text:"#8fd9ae",glow:"0 0 0 1px rgba(143, 217, 174, 0.25), 0 0 18px rgba(143, 217, 174, 0.18)"}:t.label==="Unknown Face"?{border:"#e6cf94",bg:"rgba(230, 207, 148, 0.10)",pillBg:"rgba(26, 22, 12, 0.82)",text:"#e6cf94",glow:"0 0 0 1px rgba(230, 207, 148, 0.22), 0 0 14px rgba(230, 207, 148, 0.14)"}:{border:"#d4d4d4",bg:"rgba(255, 255, 255, 0.08)",pillBg:"rgba(16, 16, 16, 0.82)",text:"#f5f5f5",glow:"0 0 0 1px rgba(255, 255, 255, 0.18)"}}function qe(t){let b=Math.round((t.confidence||0)*100);return t.gesture==="Victory"?{text:`Peace \xB7 TG Snap \xB7 ${b}%`,active:!0}:t.gesture==="Thumb_Up"?{text:`Thumb Up \xB7 Voice Wake \xB7 ${b}%`,active:!0}:{text:`${t.gesture.replace(/_/g," ")} \xB7 ${b}%`,active:!1}}function rt(){let{styles:t}=We(),b=be(),{toast:p}=_e(),[i,P]=(0,n.useState)("espet_s3_01"),[o,R]=(0,n.useState)(!1),[f,ye]=(0,n.useState)("processed"),[r,ve]=(0,n.useState)(null),[c,q]=(0,n.useState)(null),[_,y]=(0,n.useState)(null),[te,ae]=(0,n.useState)(0),[M,Se]=(0,n.useState)(null),[A,z]=(0,n.useState)(!1),V=(0,n.useRef)(null),E=(0,n.useRef)(null),H=(0,n.useRef)(0),j=(0,n.useRef)(0),B=(0,n.useRef)(0),O=(0,n.useRef)(3e3),D=(0,n.useCallback)(()=>{let a=V.current,s=E.current;if(!a)return;let d=s?.naturalWidth||r?.frame_width||480,h=s?.naturalHeight||r?.frame_height||640;Se(Ge(a.clientWidth,a.clientHeight,d,h))},[r?.frame_width,r?.frame_height]);(0,n.useEffect)(()=>{g.devices().then(a=>P(Fe(a))).catch(()=>{})},[]);let re=(0,n.useCallback)(()=>{g.ownerFaceStatus(i).then(q).catch(()=>{})},[i]);(0,n.useEffect)(()=>{re()},[re]),(0,n.useEffect)(()=>{D();let a=V.current;if(!a||typeof ResizeObserver>"u")return;let s=new ResizeObserver(()=>D());return s.observe(a),()=>s.disconnect()},[D,o]),(0,n.useEffect)(()=>{let a=!1,s=!1,d=()=>{s||(s=!0,g.cameraStatus(i).then(l=>{if(a)return;if(ve(l),l.last_gesture_event&&l.last_gesture_event.ts>H.current){if(H.current>0){let m=l.last_gesture_event.gesture;m==="Victory"?p("Peace gesture \u2014 photo sent to Telegram","success"):m==="Thumb_Up"&&p("Thumb Up gesture \u2014 ESPET voice wake triggered","success")}H.current=l.last_gesture_event.ts}l.last_stranger_event&&l.last_stranger_event.ts>j.current&&(j.current>0&&p("Stranger Alert \u2014 photo sent to Telegram","error"),j.current=l.last_stranger_event.ts);let v=o&&l.has_frame&&l.last_frame_age_ms>5e3;if((!o||!l.has_frame||l.last_frame_age_ms<1500)&&(O.current=3e3,B.current=0,y(m=>m===null?m:null)),v&&Date.now()>=B.current){y("Camera stream stalled; reconnecting...");let m=O.current;O.current=Math.min(m*2,12e3),B.current=Date.now()+m,g.startCameraStream({device_id:i,fps:ee}).then($=>{$?.pushed&&ae(C=>C+1)}).catch(()=>{})}}).catch(l=>!a&&y(l.message)).finally(()=>{s=!1}))};d();let h=window.setInterval(d,o?1e3:2500);return()=>{a=!0,window.clearInterval(h)}},[i,o,p]);let Ce=o?`${he(i,f,ee)}&r=${te}`:"",K=(0,n.useMemo)(()=>!o||f!=="processed"||!r?[]:r.last_frame_age_ms>3e3?[]:r.detections||[],[o,f,r]),Q=(0,n.useMemo)(()=>!o||f!=="processed"||!r?[]:r.last_frame_age_ms>3e3?[]:r.gestures||[],[o,f,r]),Te=K.length,W=o&&!!r?.has_frame&&(r?.last_frame_age_ms??0)>5e3,Re=r?.owner_last_seen_ts?xe(r.owner_last_seen_ts*1e3):"Never",Me=r?.demo_mode??c?.demo_mode??!1,ne=r?.gesture_control??c?.gesture_control??!0,$e=r?.stranger_alert??c?.stranger_alert??!0,oe=r?.watch_interval_s??c?.watch_interval_s??60,Ne=r?.absence_s??c?.absence_s??600,Ie=r?.cooldown_s??c?.cooldown_s??1800,se=r?.welcome_cooldown_remaining_s??c?.welcome_cooldown_remaining_s??0,le=r?.absence_remaining_s??c?.absence_remaining_s??0,ie=r?.stranger_cooldown_remaining_s??c?.stranger_cooldown_remaining_s??0,ce=r?.welcome_ready??c?.welcome_ready??!1,de=!!(r?.quiet_hours_active??c?.quiet_hours_active),ke=r?.quiet_hours_start??c?.quiet_hours_start??"23:00",Le=r?.quiet_hours_end??c?.quiet_hours_end??"07:00",Pe=!!r?.last_stranger_event&&Date.now()/1e3-r.last_stranger_event.ts<12,Ae=async()=>{if(y(null),B.current=0,O.current=3e3,o){R(!1),await g.stopCameraStream(i).catch(()=>{});return}(await g.startCameraStream({device_id:i,fps:ee})).pushed||p("No ESP32 camera device online","error"),ae(s=>s+1),R(!0)},ze=async a=>{let s=a?"processed":"raw";ye(s),await g.setCameraConfig({device_id:i,mode:s}).catch(()=>{})},Y=async(a,s)=>{z(!0);try{let d=await g.setOwnerFacePolicy({device_id:i,...a});q(d),s&&p(s,"info")}catch(d){p(d instanceof Error?d.message:"Failed to update camera AI policy","error")}finally{z(!1)}},Ee=async()=>{z(!0);try{let a=await g.rearmOwnerWelcome({device_id:i,scan_now:!0});q(a),p("Welcome trigger re-armed \u2014 ready for owner detection","success")}catch(a){p(a instanceof Error?a.message:"Failed to re-arm welcome","error")}finally{z(!1)}},me=!c?.enrolled||de?null:ce?"Welcome Armed":se>0?`Cooldown ${Math.ceil(se)}s`:le>0?`Away Wait ${Math.ceil(le)}s`:"Standby";return(0,e.jsx)("div",{className:b.styles.stack,children:(0,e.jsxs)(ge,{children:[(0,e.jsxs)("div",{className:t.head,children:[(0,e.jsxs)("span",{className:t.title,children:[(0,e.jsx)(L,{name:"camera",size:16})," ESP32-S3 Camera"]}),(0,e.jsx)(T,{tone:o&&!_&&!W?"success":_||W?"danger":"neutral",pulse:o&&!_&&!W,children:W?"Stalled":o&&!_?"Live":_?"Error":"Paused"})]}),(0,e.jsxs)("div",{ref:V,className:t.frame,children:[o?(0,e.jsxs)(e.Fragment,{children:[(0,e.jsx)("img",{ref:E,className:t.img,src:Ce,alt:"ESP32 camera live stream",onError:()=>y("Camera stream unavailable"),onLoad:()=>{y(null),D()}},`${i}-${f}-${te}-${Number(o)}`),f==="processed"&&M&&(K.length>0||Q.length>0)&&(0,e.jsxs)("div",{className:t.overlayLayer,style:{left:M.left,top:M.top,width:M.width,height:M.height},children:[K.map((a,s)=>{let d=r?.frame_width||E.current?.naturalWidth||480,h=r?.frame_height||E.current?.naturalHeight||640,l=a.bbox_norm&&a.bbox_norm.length===4?a.bbox_norm:a.bbox&&a.bbox.length===4?[a.bbox[0]/d,a.bbox[1]/h,a.bbox[2]/d,a.bbox[3]/h]:null;if(!l)return null;let[v,S,m,$]=l,C=Math.max(0,Math.min(100,v*100)),w=Math.max(0,Math.min(100,S*100)),N=Math.max(2,Math.min(100-C,(m-v)*100)),J=Math.max(2,Math.min(100-w,($-S)*100)),x=Ue(a),F=a.confidence!==void 0?`${Math.round(a.confidence*100)}%`:"",X=F?`${a.label||"Face"} \xB7 ${F}`:a.label||"Face",Be=w<9;return(0,e.jsxs)("div",{className:t.faceBox,style:{left:`${C}%`,top:`${w}%`,width:`${N}%`,height:`${J}%`,borderColor:x.border,background:x.bg,boxShadow:x.glow},children:[(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,left:0,borderWidth:"2.5px 0 0 2.5px",borderTopLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,right:0,borderWidth:"2.5px 2.5px 0 0",borderTopRightRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,left:0,borderWidth:"0 0 2.5px 2.5px",borderBottomLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,right:0,borderWidth:"0 2.5px 2.5px 0",borderBottomRightRadius:8}}),(0,e.jsx)("div",{className:`${t.faceLabel} ${Be?t.faceLabelInside:""}`,style:{background:x.pillBg,color:x.text,border:`1px solid ${x.border}66`},children:(0,e.jsx)("span",{children:X})})]},`face-${s}-${a.label||"face"}`)}),Q.map((a,s)=>{if(!a.bbox_norm||a.bbox_norm.length!==4)return null;let[d,h,l,v]=a.bbox_norm,S=Math.max(0,Math.min(100,d*100)),m=Math.max(0,Math.min(100,h*100)),$=Math.max(2,Math.min(100-S,(l-d)*100)),C=Math.max(2,Math.min(100-m,(v-h)*100)),w=qe(a),N=w.active?"#93c5fd":"#d4d4d4",J=w.active?"rgba(147, 197, 253, 0.12)":"rgba(255, 255, 255, 0.06)",x=w.active?"rgba(15, 23, 36, 0.85)":"rgba(16, 16, 16, 0.82)",F=w.active?"#dbeafe":"#e5e5e5",X=m<9;return(0,e.jsxs)("div",{className:t.faceBox,style:{left:`${S}%`,top:`${m}%`,width:`${$}%`,height:`${C}%`,borderColor:N,background:J,boxShadow:`0 0 0 1px ${N}44`},children:[(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,left:0,borderWidth:"2px 0 0 2px",borderTopLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,right:0,borderWidth:"2px 2px 0 0",borderTopRightRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,left:0,borderWidth:"0 0 2px 2px",borderBottomLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,right:0,borderWidth:"0 2px 2px 0",borderBottomRightRadius:8}}),(0,e.jsx)("div",{className:`${t.faceLabel} ${X?t.faceLabelInside:""}`,style:{background:x,color:F,border:`1px solid ${N}66`},children:(0,e.jsx)("span",{children:w.text})})]},`gesture-${s}-${a.gesture}`)})]})]}):(0,e.jsxs)("div",{className:t.off,children:[(0,e.jsx)(L,{name:"camera",size:40}),(0,e.jsxs)("div",{children:["Press ",(0,e.jsx)("b",{children:"Go Live"})," to view the camera."]}),(0,e.jsxs)(De,{style:{fontSize:12,color:"#737373",maxWidth:560},children:[ne&&"Gesture detection stays on in standby. ","Owner Watch interval: ",oe,"s."]})]}),o&&!_&&(0,e.jsxs)(u,{className:t.liveTag,bordered:!1,style:{background:"rgba(143, 217, 174, 0.12)",color:"#8fd9ae",border:"1px solid rgba(143, 217, 174, 0.3)"},children:["LIVE \xB7 ",f==="raw"?"RAW":"AI HUD"]})]}),(0,e.jsxs)("div",{className:t.controls,children:[(0,e.jsx)(I,{wrap:!0,children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(k,{checked:f==="processed",onChange:ze}),(0,e.jsx)("span",{children:"AI Overlay"})]})}),(0,e.jsxs)(I,{wrap:!0,children:[(0,e.jsx)(U,{href:we(i,f),target:"_blank",icon:(0,e.jsx)(L,{name:"refresh",size:14}),children:"Snapshot"}),(0,e.jsx)(U,{type:"primary",onClick:Ae,icon:(0,e.jsx)(L,{name:o?"send":"camera",size:14,className:o?t.stopIcon:void 0}),children:o?"Stop":"Go Live"})]})]}),(0,e.jsx)("div",{className:t.ownerPanel,children:(0,e.jsxs)("div",{className:t.panelRow,children:[(0,e.jsxs)(I,{wrap:!0,children:[(0,e.jsx)(T,{tone:r?.owner_detected?"success":c?.enrolled?"neutral":"warning",pulse:!!r?.owner_detected,children:r?.owner_detected?"Owner Detected":c?.enrolled?"Owner Enrolled":"Owner Not Set"}),r?.owner_detected&&(0,e.jsxs)("span",{className:t.ownerAlert,children:["Owner Detected \xB7 ",Math.round((r.owner_similarity||0)*100),"%"]}),me&&(0,e.jsx)(T,{tone:ce?"success":"neutral",children:me}),de&&(0,e.jsxs)(T,{tone:"warning",children:["Quiet Hours \xB7 ",ke,"\u2013",Le]}),Pe&&(0,e.jsx)(T,{tone:"danger",pulse:!0,children:"Stranger Alert Sent"}),(0,e.jsxs)(u,{bordered:!1,children:["Last Seen ",Re]}),c?.error&&(0,e.jsx)(u,{bordered:!1,style:{color:"#eda7a7"},children:"Face AI Not Installed"})]}),(0,e.jsxs)(I,{wrap:!0,size:16,children:[(0,e.jsx)(G,{title:"Auto-captures unknown faces when owner is absent and alerts via Telegram + OLED/TTS",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(k,{size:"small",checked:$e,loading:A,onChange:a=>Y({stranger_alert:a})}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Stranger Alert"})]})}),(0,e.jsx)(G,{title:"Works in standby. Use \u270C\uFE0F to send a Telegram snapshot or \u{1F44D} to wake voice.",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(k,{size:"small",checked:ne,loading:A,onChange:a=>Y({gesture_control:a})}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Gestures (Peace / Thumb Up)"})]})}),(0,e.jsx)(G,{title:"Shortens background watch to 12s, absence to 10s, and cooldown to 15s for live presentations",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(k,{size:"small",checked:Me,loading:A,onChange:a=>Y({demo_mode:a,scan_now:a},a?"Presentation Demo Mode On (12s watch \xB7 10s away \xB7 15s cooldown)":"Standard Mode On (60s watch \xB7 10m away \xB7 30m cooldown)")}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Presentation Demo"})]})}),c?.enrolled&&(0,e.jsx)(U,{size:"small",loading:A,onClick:Ee,children:"Re-arm Welcome"})]})]})}),(0,e.jsxs)("div",{className:t.telemetry,children:[(0,e.jsxs)(u,{bordered:!1,children:["Device ",(0,e.jsx)("span",{className:"espet-mono",children:i})]}),(0,e.jsxs)(u,{bordered:!1,children:["Inference ",r?.inference_ms??0," ms"]}),(0,e.jsxs)(u,{bordered:!1,children:["Faces ",Te]}),(0,e.jsxs)(u,{bordered:!1,children:["Hands ",Q.length]}),(0,e.jsxs)(u,{bordered:!1,children:["Frame Age ",Math.round(r?.last_frame_age_ms??0)," ms"]}),(0,e.jsxs)(u,{bordered:!1,children:["Owner Similarity ",r?.owner_similarity??0]}),(0,e.jsxs)(u,{bordered:!1,children:["Watch ",oe,"s \xB7 Away ",Ne,"s \xB7 Cooldown ",Ie,"s"]}),ie>0&&(0,e.jsxs)(u,{bordered:!1,children:["Stranger Cooldown ",Math.ceil(ie),"s"]})]}),_&&(0,e.jsx)("div",{className:t.meta,children:_})]})})}export{rt as CameraView};
