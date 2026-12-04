import{a as fe,c as be}from"./chunk-6DMY7KGK.js";import{a as I}from"./chunk-VQJEFN2M.js";import{C as M,D as m,G as ce,H as de,K as pe,R as N,T as f,V as me,W as ge,Y as ue,a as Le,i as W,l as F,t as $}from"./chunk-46IZUBYM.js";import{d as Q}from"./chunk-NM6J3ND7.js";var n=Q(Le(),1);var e=Q(de(),1),{Text:Pe}=ce,X=8,ze=pe(({css:t})=>({head:t`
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
  `}));function Ae(t){return t?.latest_device_id||t?.devices?.[0]?.device_id||"espet_s3_01"}function Ee(t,b,p,l){if(t<=0||b<=0||p<=0||l<=0)return null;let k=Math.min(t/p,b/l),o=p*k,y=l*k;return{left:(t-o)/2,top:(b-y)/2,width:o,height:y}}function Oe(t){return t.owner_match||t.label==="Owner"?{border:"#8fd9ae",bg:"rgba(143, 217, 174, 0.14)",pillBg:"rgba(12, 24, 17, 0.82)",text:"#8fd9ae",glow:"0 0 0 1px rgba(143, 217, 174, 0.25), 0 0 18px rgba(143, 217, 174, 0.18)"}:t.label==="Unknown Face"?{border:"#e6cf94",bg:"rgba(230, 207, 148, 0.10)",pillBg:"rgba(26, 22, 12, 0.82)",text:"#e6cf94",glow:"0 0 0 1px rgba(230, 207, 148, 0.22), 0 0 14px rgba(230, 207, 148, 0.14)"}:{border:"#d4d4d4",bg:"rgba(255, 255, 255, 0.08)",pillBg:"rgba(16, 16, 16, 0.82)",text:"#f5f5f5",glow:"0 0 0 1px rgba(255, 255, 255, 0.18)"}}function Be(t){let b=Math.round((t.confidence||0)*100);return t.gesture==="Victory"?{text:`Peace \xB7 TG Snap \xB7 ${b}%`,active:!0}:t.gesture==="Thumb_Up"?{text:`Thumb Up \xB7 Voice Wake \xB7 ${b}%`,active:!0}:{text:`${t.gesture.replace(/_/g," ")} \xB7 ${b}%`,active:!1}}function Ke(){let{styles:t}=ze(),b=be(),{toast:p}=ue(),[l,k]=(0,n.useState)("espet_s3_01"),[o,y]=(0,n.useState)(!1),[g,he]=(0,n.useState)("processed"),[r,we]=(0,n.useState)(null),[c,D]=(0,n.useState)(null),[x,v]=(0,n.useState)(null),[Z,ee]=(0,n.useState)(0),[S,xe]=(0,n.useState)(null),[L,P]=(0,n.useState)(!1),G=(0,n.useRef)(null),z=(0,n.useRef)(null),U=(0,n.useRef)(0),V=(0,n.useRef)(0),A=(0,n.useCallback)(()=>{let a=G.current,s=z.current;if(!a)return;let d=s?.naturalWidth||r?.frame_width||480,h=s?.naturalHeight||r?.frame_height||640;xe(Ee(a.clientWidth,a.clientHeight,d,h))},[r?.frame_width,r?.frame_height]);(0,n.useEffect)(()=>{f.devices().then(a=>k(Ae(a))).catch(()=>{})},[]);let te=(0,n.useCallback)(()=>{f.ownerFaceStatus(l).then(D).catch(()=>{})},[l]);(0,n.useEffect)(()=>{te()},[te]),(0,n.useEffect)(()=>{A();let a=G.current;if(!a||typeof ResizeObserver>"u")return;let s=new ResizeObserver(()=>A());return s.observe(a),()=>s.disconnect()},[A,o]),(0,n.useEffect)(()=>{let a=!1,s=!1,d=()=>{s||(s=!0,f.cameraStatus(l).then(i=>{if(a)return;if(we(i),i.last_gesture_event&&i.last_gesture_event.ts>U.current){if(U.current>0){let u=i.last_gesture_event.gesture;u==="Victory"?p("Peace gesture \u2014 photo sent to Telegram","success"):u==="Thumb_Up"&&p("Thumb Up gesture \u2014 ESPET voice wake triggered","success")}U.current=i.last_gesture_event.ts}i.last_stranger_event&&i.last_stranger_event.ts>V.current&&(V.current>0&&p("Stranger Alert \u2014 photo sent to Telegram","error"),V.current=i.last_stranger_event.ts),o&&i.has_frame&&i.last_frame_age_ms>5e3&&(v("Camera stream stalled; reconnecting..."),f.startCameraStream({device_id:l,fps:X}).catch(()=>{}),ee(u=>u+1))}).catch(i=>!a&&v(i.message)).finally(()=>{s=!1}))};d();let h=window.setInterval(d,o?350:2500);return()=>{a=!0,window.clearInterval(h)}},[l,o,p]);let _e=o?`${me(l,g,X)}&r=${Z}`:"",j=(0,n.useMemo)(()=>!o||g!=="processed"||!r?[]:r.last_frame_age_ms>3e3?[]:r.detections||[],[o,g,r]),H=(0,n.useMemo)(()=>!o||g!=="processed"||!r?[]:r.last_frame_age_ms>3e3?[]:r.gestures||[],[o,g,r]),ye=j.length,E=o&&!!r?.has_frame&&(r?.last_frame_age_ms??0)>5e3,ve=r?.owner_last_seen_ts?new Date(r.owner_last_seen_ts*1e3).toLocaleString():"Never",Se=r?.demo_mode??c?.demo_mode??!1,ae=r?.gesture_control??c?.gesture_control??!0,Ce=r?.stranger_alert??c?.stranger_alert??!0,re=r?.watch_interval_s??c?.watch_interval_s??60,Te=r?.absence_s??c?.absence_s??600,Re=r?.cooldown_s??c?.cooldown_s??1800,ne=r?.welcome_cooldown_remaining_s??c?.welcome_cooldown_remaining_s??0,oe=r?.absence_remaining_s??c?.absence_remaining_s??0,se=r?.stranger_cooldown_remaining_s??c?.stranger_cooldown_remaining_s??0,le=r?.welcome_ready??c?.welcome_ready??!1,$e=!!r?.last_stranger_event&&Date.now()/1e3-r.last_stranger_event.ts<12,Me=async()=>{if(v(null),o){y(!1),await f.stopCameraStream(l).catch(()=>{});return}(await f.startCameraStream({device_id:l,fps:X})).pushed||p("No ESP32 camera device online","error"),ee(s=>s+1),y(!0)},Ne=async a=>{let s=a?"processed":"raw";he(s),await f.setCameraConfig({device_id:l,mode:s}).catch(()=>{})},Y=async(a,s)=>{P(!0);try{let d=await f.setOwnerFacePolicy({device_id:l,...a});D(d),s&&p(s,"info")}catch(d){p(d instanceof Error?d.message:"Failed to update camera AI policy","error")}finally{P(!1)}},Ie=async()=>{P(!0);try{let a=await f.rearmOwnerWelcome({device_id:l,scan_now:!0});D(a),p("Welcome trigger re-armed \u2014 ready for owner detection","success")}catch(a){p(a instanceof Error?a.message:"Failed to re-arm welcome","error")}finally{P(!1)}},ie=c?.enrolled?le?"Welcome Armed":ne>0?`Cooldown ${Math.ceil(ne)}s`:oe>0?`Away Wait ${Math.ceil(oe)}s`:"Standby":null;return(0,e.jsx)("div",{className:b.styles.stack,children:(0,e.jsxs)(fe,{children:[(0,e.jsxs)("div",{className:t.head,children:[(0,e.jsxs)("span",{className:t.title,children:[(0,e.jsx)(N,{name:"camera",size:16})," ESP32-S3 Camera"]}),(0,e.jsx)(I,{tone:o&&!x&&!E?"success":x||E?"danger":"neutral",pulse:o&&!x&&!E,children:E?"Stalled":o&&!x?"Live":x?"Error":"Paused"})]}),(0,e.jsxs)("div",{ref:G,className:t.frame,children:[o?(0,e.jsxs)(e.Fragment,{children:[(0,e.jsx)("img",{ref:z,className:t.img,src:_e,alt:"ESP32 camera live stream",onError:()=>v("Camera stream unavailable"),onLoad:()=>{v(null),A()}},`${l}-${g}-${Z}-${Number(o)}`),g==="processed"&&S&&(j.length>0||H.length>0)&&(0,e.jsxs)("div",{className:t.overlayLayer,style:{left:S.left,top:S.top,width:S.width,height:S.height},children:[j.map((a,s)=>{let d=r?.frame_width||z.current?.naturalWidth||480,h=r?.frame_height||z.current?.naturalHeight||640,i=a.bbox_norm&&a.bbox_norm.length===4?a.bbox_norm:a.bbox&&a.bbox.length===4?[a.bbox[0]/d,a.bbox[1]/h,a.bbox[2]/d,a.bbox[3]/h]:null;if(!i)return null;let[C,u,T,q]=i,O=Math.max(0,Math.min(100,C*100)),w=Math.max(0,Math.min(100,u*100)),R=Math.max(2,Math.min(100-O,(T-C)*100)),J=Math.max(2,Math.min(100-w,(q-u)*100)),_=Oe(a),B=a.confidence!==void 0?`${Math.round(a.confidence*100)}%`:"",K=B?`${a.label||"Face"} \xB7 ${B}`:a.label||"Face",ke=w<9;return(0,e.jsxs)("div",{className:t.faceBox,style:{left:`${O}%`,top:`${w}%`,width:`${R}%`,height:`${J}%`,borderColor:_.border,background:_.bg,boxShadow:_.glow},children:[(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,left:0,borderWidth:"2.5px 0 0 2.5px",borderTopLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,right:0,borderWidth:"2.5px 2.5px 0 0",borderTopRightRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,left:0,borderWidth:"0 0 2.5px 2.5px",borderBottomLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,right:0,borderWidth:"0 2.5px 2.5px 0",borderBottomRightRadius:8}}),(0,e.jsx)("div",{className:`${t.faceLabel} ${ke?t.faceLabelInside:""}`,style:{background:_.pillBg,color:_.text,border:`1px solid ${_.border}66`},children:(0,e.jsx)("span",{children:K})})]},`face-${s}-${a.label||"face"}`)}),H.map((a,s)=>{if(!a.bbox_norm||a.bbox_norm.length!==4)return null;let[d,h,i,C]=a.bbox_norm,u=Math.max(0,Math.min(100,d*100)),T=Math.max(0,Math.min(100,h*100)),q=Math.max(2,Math.min(100-u,(i-d)*100)),O=Math.max(2,Math.min(100-T,(C-h)*100)),w=Be(a),R=w.active?"#93c5fd":"#d4d4d4",J=w.active?"rgba(147, 197, 253, 0.12)":"rgba(255, 255, 255, 0.06)",_=w.active?"rgba(15, 23, 36, 0.85)":"rgba(16, 16, 16, 0.82)",B=w.active?"#dbeafe":"#e5e5e5",K=T<9;return(0,e.jsxs)("div",{className:t.faceBox,style:{left:`${u}%`,top:`${T}%`,width:`${q}%`,height:`${O}%`,borderColor:R,background:J,boxShadow:`0 0 0 1px ${R}44`},children:[(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,left:0,borderWidth:"2px 0 0 2px",borderTopLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,right:0,borderWidth:"2px 2px 0 0",borderTopRightRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,left:0,borderWidth:"0 0 2px 2px",borderBottomLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,right:0,borderWidth:"0 2px 2px 0",borderBottomRightRadius:8}}),(0,e.jsx)("div",{className:`${t.faceLabel} ${K?t.faceLabelInside:""}`,style:{background:_,color:B,border:`1px solid ${R}66`},children:(0,e.jsx)("span",{children:w.text})})]},`gesture-${s}-${a.gesture}`)})]})]}):(0,e.jsxs)("div",{className:t.off,children:[(0,e.jsx)(N,{name:"camera",size:40}),(0,e.jsxs)("div",{children:["Press ",(0,e.jsx)("b",{children:"Go Live"})," to view the camera."]}),(0,e.jsxs)(Pe,{style:{fontSize:12,color:"#737373",maxWidth:560},children:[ae&&"Gesture detection stays on in standby. ","Owner Watch interval: ",re,"s."]})]}),o&&!x&&(0,e.jsxs)(m,{className:t.liveTag,bordered:!1,style:{background:"rgba(143, 217, 174, 0.12)",color:"#8fd9ae",border:"1px solid rgba(143, 217, 174, 0.3)"},children:["LIVE \xB7 ",g==="raw"?"RAW":"AI HUD"]})]}),(0,e.jsxs)("div",{className:t.controls,children:[(0,e.jsx)($,{wrap:!0,children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(M,{checked:g==="processed",onChange:Ne}),(0,e.jsx)("span",{children:"AI Overlay"})]})}),(0,e.jsxs)($,{wrap:!0,children:[(0,e.jsx)(F,{href:ge(l,g),target:"_blank",icon:(0,e.jsx)(N,{name:"refresh",size:14}),children:"Snapshot"}),(0,e.jsx)(F,{type:"primary",onClick:Me,icon:(0,e.jsx)(N,{name:o?"send":"camera",size:14,className:o?t.stopIcon:void 0}),children:o?"Stop":"Go Live"})]})]}),(0,e.jsx)("div",{className:t.ownerPanel,children:(0,e.jsxs)("div",{className:t.panelRow,children:[(0,e.jsxs)($,{wrap:!0,children:[(0,e.jsx)(I,{tone:r?.owner_detected?"success":c?.enrolled?"neutral":"warning",pulse:!!r?.owner_detected,children:r?.owner_detected?"Owner Detected":c?.enrolled?"Owner Enrolled":"Owner Not Set"}),r?.owner_detected&&(0,e.jsxs)("span",{className:t.ownerAlert,children:["Owner Detected \xB7 ",Math.round((r.owner_similarity||0)*100),"%"]}),ie&&(0,e.jsx)(I,{tone:le?"success":"neutral",children:ie}),$e&&(0,e.jsx)(I,{tone:"danger",pulse:!0,children:"Stranger Alert Sent"}),(0,e.jsxs)(m,{bordered:!1,children:["Last Seen ",ve]}),c?.error&&(0,e.jsx)(m,{bordered:!1,style:{color:"#eda7a7"},children:"Face AI Not Installed"})]}),(0,e.jsxs)($,{wrap:!0,size:16,children:[(0,e.jsx)(W,{title:"Auto-captures unknown faces when owner is absent and alerts via Telegram + OLED/TTS",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(M,{size:"small",checked:Ce,loading:L,onChange:a=>Y({stranger_alert:a})}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Stranger Alert"})]})}),(0,e.jsx)(W,{title:"Works in standby. Use \u270C\uFE0F to send a Telegram snapshot or \u{1F44D} to wake voice.",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(M,{size:"small",checked:ae,loading:L,onChange:a=>Y({gesture_control:a})}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Gestures (Peace / Thumb Up)"})]})}),(0,e.jsx)(W,{title:"Shortens background watch to 12s, absence to 10s, and cooldown to 15s for live presentations",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)(M,{size:"small",checked:Se,loading:L,onChange:a=>Y({demo_mode:a,scan_now:a},a?"Presentation Demo Mode On (12s watch \xB7 10s away \xB7 15s cooldown)":"Standard Mode On (60s watch \xB7 10m away \xB7 30m cooldown)")}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Presentation Demo"})]})}),c?.enrolled&&(0,e.jsx)(F,{size:"small",loading:L,onClick:Ie,children:"Re-arm Welcome"})]})]})}),(0,e.jsxs)("div",{className:t.telemetry,children:[(0,e.jsxs)(m,{bordered:!1,children:["Device ",(0,e.jsx)("span",{className:"espet-mono",children:l})]}),(0,e.jsxs)(m,{bordered:!1,children:["Inference ",r?.inference_ms??0," ms"]}),(0,e.jsxs)(m,{bordered:!1,children:["Faces ",ye]}),(0,e.jsxs)(m,{bordered:!1,children:["Hands ",H.length]}),(0,e.jsxs)(m,{bordered:!1,children:["Frame Age ",Math.round(r?.last_frame_age_ms??0)," ms"]}),(0,e.jsxs)(m,{bordered:!1,children:["Owner Similarity ",r?.owner_similarity??0]}),(0,e.jsxs)(m,{bordered:!1,children:["Watch ",re,"s \xB7 Away ",Te,"s \xB7 Cooldown ",Re,"s"]}),se>0&&(0,e.jsxs)(m,{bordered:!1,children:["Stranger Cooldown ",Math.ceil(se),"s"]})]}),x&&(0,e.jsx)("div",{className:t.meta,children:x})]})})}export{Ke as CameraView};
