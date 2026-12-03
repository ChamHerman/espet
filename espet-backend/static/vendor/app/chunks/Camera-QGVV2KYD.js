import{a as Z,b as ve,c as _e}from"./chunk-GKNZJNY5.js";import{a as I}from"./chunk-4MCEQQPS.js";import{C as $,D as m,F as me,G as ge,J as fe,Q as _,S as g,T as ue,U as be,V as we,W as he,Z as xe,a as Fe,i as U,l as y,t as S}from"./chunk-QNITXBEW.js";import{d as X}from"./chunk-NM6J3ND7.js";var n=X(Fe(),1);var e=X(ge(),1),{Text:Ae}=me,ee=8,De=fe(({css:t})=>({head:t`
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
  `,ownerEnrollRow:t`
    display: grid;
    grid-template-columns: 96px 1fr;
    gap: 14px;
    align-items: center;
    @media (max-width: 640px) {
      grid-template-columns: 1fr;
    }
  `,ownerPreview:t`
    width: 96px;
    height: 96px;
    border-radius: 14px;
    object-fit: cover;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.1);
    display: grid;
    place-items: center;
    color: #737373;
    overflow: hidden;
    @media (max-width: 640px) {
      width: 100%;
      height: 150px;
    }
  `,meta:t`
    margin-top: 10px;
    font-size: 12px;
    color: #737373;
  `}));function We(t){return t?.latest_device_id||t?.devices?.[0]?.device_id||"espet_s3_01"}function Ue(t,f,c,l){if(t<=0||f<=0||c<=0||l<=0)return null;let O=Math.min(t/c,f/l),s=c*O,C=l*O;return{left:(t-s)/2,top:(f-C)/2,width:s,height:C}}function Ge(t){return t.owner_match||t.label==="Owner"?{border:"#8fd9ae",bg:"rgba(143, 217, 174, 0.14)",pillBg:"rgba(12, 24, 17, 0.82)",text:"#8fd9ae",glow:"0 0 0 1px rgba(143, 217, 174, 0.25), 0 0 18px rgba(143, 217, 174, 0.18)"}:t.label==="Unknown Face"?{border:"#e6cf94",bg:"rgba(230, 207, 148, 0.10)",pillBg:"rgba(26, 22, 12, 0.82)",text:"#e6cf94",glow:"0 0 0 1px rgba(230, 207, 148, 0.22), 0 0 14px rgba(230, 207, 148, 0.14)"}:{border:"#d4d4d4",bg:"rgba(255, 255, 255, 0.08)",pillBg:"rgba(16, 16, 16, 0.82)",text:"#f5f5f5",glow:"0 0 0 1px rgba(255, 255, 255, 0.18)"}}function je(t){let f=Math.round((t.confidence||0)*100);return t.gesture==="Victory"?{text:`Peace \xB7 TG Snap \xB7 ${f}%`,active:!0}:t.gesture==="Thumb_Up"?{text:`Thumb Up \xB7 Voice Wake \xB7 ${f}%`,active:!0}:{text:`${t.gesture.replace(/_/g," ")} \xB7 ${f}%`,active:!1}}function at(){let{styles:t}=De(),f=_e(),{toast:c}=xe(),[l,O]=(0,n.useState)("espet_s3_01"),[s,C]=(0,n.useState)(!1),[u,ye]=(0,n.useState)("processed"),[r,Se]=(0,n.useState)(null),[d,T]=(0,n.useState)(null),[Ce,te]=(0,n.useState)(Date.now()),[x,R]=(0,n.useState)(null),[ae,re]=(0,n.useState)(0),[N,Te]=(0,n.useState)(null),[L,E]=(0,n.useState)(!1),G=(0,n.useRef)(null),z=(0,n.useRef)(null),B=(0,n.useRef)(null),j=(0,n.useRef)(0),H=(0,n.useRef)(0),F=(0,n.useCallback)(()=>{let a=G.current,o=z.current;if(!a)return;let i=o?.naturalWidth||r?.frame_width||480,w=o?.naturalHeight||r?.frame_height||640;Te(Ue(a.clientWidth,a.clientHeight,i,w))},[r?.frame_width,r?.frame_height]);(0,n.useEffect)(()=>{g.devices().then(a=>O(We(a))).catch(()=>{})},[]);let ne=(0,n.useCallback)(()=>{g.ownerFaceStatus(l).then(T).catch(()=>{})},[l]);(0,n.useEffect)(()=>{ne()},[ne]),(0,n.useEffect)(()=>{F();let a=G.current;if(!a||typeof ResizeObserver>"u")return;let o=new ResizeObserver(()=>F());return o.observe(a),()=>o.disconnect()},[F,s]),(0,n.useEffect)(()=>{let a=!1,o=!1,i=()=>{o||(o=!0,g.cameraStatus(l).then(p=>{if(a)return;if(Se(p),p.last_gesture_event&&p.last_gesture_event.ts>j.current){if(j.current>0){let b=p.last_gesture_event.gesture;b==="Victory"?c("Peace gesture \u2014 photo sent to Telegram","success"):b==="Thumb_Up"&&c("Thumb Up gesture \u2014 ESPET voice wake triggered","success")}j.current=p.last_gesture_event.ts}p.last_stranger_event&&p.last_stranger_event.ts>H.current&&(H.current>0&&c("Stranger Alert \u2014 photo sent to Telegram","error"),H.current=p.last_stranger_event.ts),s&&p.has_frame&&p.last_frame_age_ms>5e3&&(R("Camera stream stalled; reconnecting..."),g.startCameraStream({device_id:l,fps:ee}).catch(()=>{}),re(b=>b+1))}).catch(p=>!a&&R(p.message)).finally(()=>{o=!1}))};i();let w=window.setInterval(i,s?350:2500);return()=>{a=!0,window.clearInterval(w)}},[l,s,c]);let Re=s?`${be(l,u,ee)}&r=${ae}`:"",V=(0,n.useMemo)(()=>!s||u!=="processed"||!r?[]:r.last_frame_age_ms>3e3?[]:r.detections||[],[s,u,r]),Y=(0,n.useMemo)(()=>!s||u!=="processed"||!r?[]:r.last_frame_age_ms>3e3?[]:r.gestures||[],[s,u,r]),Ne=V.length,A=s&&!!r?.has_frame&&(r?.last_frame_age_ms??0)>5e3,ke=r?.owner_last_seen_ts?new Date(r.owner_last_seen_ts*1e3).toLocaleString():"Never",Me=r?.demo_mode??d?.demo_mode??!1,oe=r?.gesture_control??d?.gesture_control??!0,Pe=r?.stranger_alert??d?.stranger_alert??!0,se=r?.watch_interval_s??d?.watch_interval_s??60,$e=r?.absence_s??d?.absence_s??600,Ie=r?.cooldown_s??d?.cooldown_s??1800,le=r?.welcome_cooldown_remaining_s??d?.welcome_cooldown_remaining_s??0,ie=r?.absence_remaining_s??d?.absence_remaining_s??0,ce=r?.stranger_cooldown_remaining_s??d?.stranger_cooldown_remaining_s??0,de=r?.welcome_ready??d?.welcome_ready??!1,Oe=!!r?.last_stranger_event&&Date.now()/1e3-r.last_stranger_event.ts<12,Le=async()=>{if(R(null),s){C(!1),await g.stopCameraStream(l).catch(()=>{});return}(await g.startCameraStream({device_id:l,fps:ee})).pushed||c("No ESP32 camera device online","error"),re(o=>o+1),C(!0)},Ee=async a=>{let o=a?"processed":"raw";ye(o),await g.setCameraConfig({device_id:l,mode:o}).catch(()=>{})},q=async(a,o)=>{E(!0);try{let i=await g.setOwnerFacePolicy({device_id:l,...a});T(i),o&&c(o,"info")}catch(i){c(i instanceof Error?i.message:"Failed to update camera AI policy","error")}finally{E(!1)}},ze=async()=>{E(!0);try{let a=await g.rearmOwnerWelcome({device_id:l,scan_now:!0});T(a),c("Welcome trigger re-armed \u2014 ready for owner detection","success")}catch(a){c(a instanceof Error?a.message:"Failed to re-arm welcome","error")}finally{E(!1)}},pe=d?.enrolled?de?"Welcome Armed":le>0?`Cooldown ${Math.ceil(le)}s`:ie>0?`Away Wait ${Math.ceil(ie)}s`:"Standby":null;return(0,e.jsxs)("div",{className:f.styles.stack,children:[(0,e.jsxs)(Z,{children:[(0,e.jsxs)("div",{className:t.head,children:[(0,e.jsxs)("span",{className:t.title,children:[(0,e.jsx)(_,{name:"camera",size:16})," ESP32-S3 Camera"]}),(0,e.jsx)(I,{tone:s&&!x&&!A?"success":x||A?"danger":"neutral",pulse:s&&!x&&!A,children:A?"Stalled":s&&!x?"Live":x?"Error":"Paused"})]}),(0,e.jsxs)("div",{ref:G,className:t.frame,children:[s?(0,e.jsxs)(e.Fragment,{children:[(0,e.jsx)("img",{ref:z,className:t.img,src:Re,alt:"ESP32 camera live stream",onError:()=>R("Camera stream unavailable"),onLoad:()=>{R(null),F()}},`${l}-${u}-${ae}-${Number(s)}`),u==="processed"&&N&&(V.length>0||Y.length>0)&&(0,e.jsxs)("div",{className:t.overlayLayer,style:{left:N.left,top:N.top,width:N.width,height:N.height},children:[V.map((a,o)=>{let i=r?.frame_width||z.current?.naturalWidth||480,w=r?.frame_height||z.current?.naturalHeight||640,p=a.bbox_norm&&a.bbox_norm.length===4?a.bbox_norm:a.bbox&&a.bbox.length===4?[a.bbox[0]/i,a.bbox[1]/w,a.bbox[2]/i,a.bbox[3]/w]:null;if(!p)return null;let[k,b,M,J]=p,D=Math.max(0,Math.min(100,k*100)),h=Math.max(0,Math.min(100,b*100)),P=Math.max(2,Math.min(100-D,(M-k)*100)),K=Math.max(2,Math.min(100-h,(J-b)*100)),v=Ge(a),W=a.confidence!==void 0?`${Math.round(a.confidence*100)}%`:"",Q=W?`${a.label||"Face"} \xB7 ${W}`:a.label||"Face",Be=h<9;return(0,e.jsxs)("div",{className:t.faceBox,style:{left:`${D}%`,top:`${h}%`,width:`${P}%`,height:`${K}%`,borderColor:v.border,background:v.bg,boxShadow:v.glow},children:[(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,left:0,borderWidth:"2.5px 0 0 2.5px",borderTopLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,right:0,borderWidth:"2.5px 2.5px 0 0",borderTopRightRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,left:0,borderWidth:"0 0 2.5px 2.5px",borderBottomLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,right:0,borderWidth:"0 2.5px 2.5px 0",borderBottomRightRadius:8}}),(0,e.jsx)("div",{className:`${t.faceLabel} ${Be?t.faceLabelInside:""}`,style:{background:v.pillBg,color:v.text,border:`1px solid ${v.border}66`},children:(0,e.jsx)("span",{children:Q})})]},`face-${o}-${a.label||"face"}`)}),Y.map((a,o)=>{if(!a.bbox_norm||a.bbox_norm.length!==4)return null;let[i,w,p,k]=a.bbox_norm,b=Math.max(0,Math.min(100,i*100)),M=Math.max(0,Math.min(100,w*100)),J=Math.max(2,Math.min(100-b,(p-i)*100)),D=Math.max(2,Math.min(100-M,(k-w)*100)),h=je(a),P=h.active?"#93c5fd":"#d4d4d4",K=h.active?"rgba(147, 197, 253, 0.12)":"rgba(255, 255, 255, 0.06)",v=h.active?"rgba(15, 23, 36, 0.85)":"rgba(16, 16, 16, 0.82)",W=h.active?"#dbeafe":"#e5e5e5",Q=M<9;return(0,e.jsxs)("div",{className:t.faceBox,style:{left:`${b}%`,top:`${M}%`,width:`${J}%`,height:`${D}%`,borderColor:P,background:K,boxShadow:`0 0 0 1px ${P}44`},children:[(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,left:0,borderWidth:"2px 0 0 2px",borderTopLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{top:0,right:0,borderWidth:"2px 2px 0 0",borderTopRightRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,left:0,borderWidth:"0 0 2px 2px",borderBottomLeftRadius:8}}),(0,e.jsx)("span",{className:t.faceCorner,style:{bottom:0,right:0,borderWidth:"0 2px 2px 0",borderBottomRightRadius:8}}),(0,e.jsx)("div",{className:`${t.faceLabel} ${Q?t.faceLabelInside:""}`,style:{background:v,color:W,border:`1px solid ${P}66`},children:(0,e.jsx)("span",{children:h.text})})]},`gesture-${o}-${a.gesture}`)})]})]}):(0,e.jsxs)("div",{className:t.off,children:[(0,e.jsx)(_,{name:"camera",size:40}),(0,e.jsxs)("div",{children:["Press ",(0,e.jsx)("b",{children:"Go Live"})," to view the camera."]}),(0,e.jsxs)(Ae,{style:{fontSize:12,color:"#737373",maxWidth:560},children:[oe&&"Gesture detection stays on in standby. ","Owner Watch interval: ",se,"s."]})]}),s&&!x&&(0,e.jsxs)(m,{className:t.liveTag,bordered:!1,style:{background:"rgba(143, 217, 174, 0.12)",color:"#8fd9ae",border:"1px solid rgba(143, 217, 174, 0.3)"},children:["LIVE \xB7 ",u==="raw"?"RAW":"AI HUD"]})]}),(0,e.jsxs)("div",{className:t.controls,children:[(0,e.jsx)(S,{wrap:!0,children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)($,{checked:u==="processed",onChange:Ee}),(0,e.jsx)("span",{children:"AI Overlay"})]})}),(0,e.jsxs)(S,{wrap:!0,children:[(0,e.jsx)(y,{href:we(l,u),target:"_blank",icon:(0,e.jsx)(_,{name:"refresh",size:14}),children:"Snapshot"}),(0,e.jsx)(y,{type:"primary",onClick:Le,icon:(0,e.jsx)(_,{name:s?"send":"camera",size:14,className:s?t.stopIcon:void 0}),children:s?"Stop":"Go Live"})]})]}),(0,e.jsx)("div",{className:t.ownerPanel,children:(0,e.jsxs)("div",{className:t.panelRow,children:[(0,e.jsxs)(S,{wrap:!0,children:[(0,e.jsx)(I,{tone:r?.owner_detected?"success":d?.enrolled?"neutral":"warning",pulse:!!r?.owner_detected,children:r?.owner_detected?"Owner Detected":d?.enrolled?"Owner Enrolled":"Owner Not Set"}),r?.owner_detected&&(0,e.jsxs)("span",{className:t.ownerAlert,children:["Owner Detected \xB7 ",Math.round((r.owner_similarity||0)*100),"%"]}),pe&&(0,e.jsx)(I,{tone:de?"success":"neutral",children:pe}),Oe&&(0,e.jsx)(I,{tone:"danger",pulse:!0,children:"Stranger Alert Sent"}),(0,e.jsxs)(m,{bordered:!1,children:["Last Seen ",ke]}),d?.error&&(0,e.jsx)(m,{bordered:!1,style:{color:"#eda7a7"},children:"Face AI Not Installed"})]}),(0,e.jsxs)(S,{wrap:!0,size:16,children:[(0,e.jsx)(U,{title:"Auto-captures unknown faces when owner is absent and alerts via Telegram + OLED/TTS",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)($,{size:"small",checked:Pe,loading:L,onChange:a=>q({stranger_alert:a})}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Stranger Alert"})]})}),(0,e.jsx)(U,{title:"Works in standby. Use \u270C\uFE0F to send a Telegram snapshot or \u{1F44D} to wake voice.",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)($,{size:"small",checked:oe,loading:L,onChange:a=>q({gesture_control:a})}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Gestures (Peace / Thumb Up)"})]})}),(0,e.jsx)(U,{title:"Shortens background watch to 12s, absence to 10s, and cooldown to 15s for live presentations",children:(0,e.jsxs)("span",{style:{display:"inline-flex",alignItems:"center",gap:8},children:[(0,e.jsx)($,{size:"small",checked:Me,loading:L,onChange:a=>q({demo_mode:a,scan_now:a},a?"Presentation Demo Mode On (12s watch \xB7 10s away \xB7 15s cooldown)":"Standard Mode On (60s watch \xB7 10m away \xB7 30m cooldown)")}),(0,e.jsx)("span",{style:{fontSize:13,color:"#d4d4d4"},children:"Presentation Demo"})]})}),d?.enrolled&&(0,e.jsx)(y,{size:"small",loading:L,onClick:ze,children:"Re-arm Welcome"})]})]})}),(0,e.jsxs)("div",{className:t.telemetry,children:[(0,e.jsxs)(m,{bordered:!1,children:["Device ",(0,e.jsx)("span",{className:"espet-mono",children:l})]}),(0,e.jsxs)(m,{bordered:!1,children:["Inference ",r?.inference_ms??0," ms"]}),(0,e.jsxs)(m,{bordered:!1,children:["Faces ",Ne]}),(0,e.jsxs)(m,{bordered:!1,children:["Hands ",Y.length]}),(0,e.jsxs)(m,{bordered:!1,children:["Frame Age ",Math.round(r?.last_frame_age_ms??0)," ms"]}),(0,e.jsxs)(m,{bordered:!1,children:["Owner Similarity ",r?.owner_similarity??0]}),(0,e.jsxs)(m,{bordered:!1,children:["Watch ",se,"s \xB7 Away ",$e,"s \xB7 Cooldown ",Ie,"s"]}),ce>0&&(0,e.jsxs)(m,{bordered:!1,children:["Stranger Cooldown ",Math.ceil(ce),"s"]})]}),x&&(0,e.jsx)("div",{className:t.meta,children:x})]}),(0,e.jsxs)(Z,{children:[(0,e.jsxs)("div",{className:f.styles.cardHead,children:[(0,e.jsxs)("div",{className:f.styles.cardTitle,children:[(0,e.jsx)(_,{name:"camera"})," Owner Face Profile"]}),(0,e.jsx)(ve,{tone:d?.enrolled?"success":"warning",children:d?.enrolled?"Enrolled":"Not Set"})]}),(0,e.jsxs)("div",{className:t.ownerEnrollRow,children:[d?.has_preview?(0,e.jsx)("img",{className:t.ownerPreview,src:he(l,Ce),alt:"Owner face preview"}):(0,e.jsx)("div",{className:t.ownerPreview,children:(0,e.jsx)(_,{name:"camera",size:28})}),(0,e.jsxs)("div",{children:[(0,e.jsx)("div",{style:{color:"#a3a3a3",fontSize:13,marginBottom:10},children:"Upload one clear front-facing owner photo. Live camera matching and rotated photo uploads stay on this computer."}),(0,e.jsxs)(S,{wrap:!0,children:[(0,e.jsx)("input",{ref:B,type:"file",accept:"image/jpeg,image/png,image/webp",style:{display:"none"},onChange:async a=>{let o=a.target.files?.[0];if(o)try{let i=await ue(l,o);T(i),te(Date.now()),c("Owner face enrolled","success")}catch(i){c(i instanceof Error?i.message:"Owner face enrollment failed","error")}finally{B.current&&(B.current.value="")}}}),(0,e.jsx)(y,{type:"primary",onClick:()=>B.current?.click(),icon:(0,e.jsx)(_,{name:"camera",size:14}),children:"Upload Owner Photo"}),d?.enrolled&&(0,e.jsx)(y,{danger:!0,onClick:async()=>{let a=await g.deleteOwnerFace(l);T(a),te(Date.now()),c("Owner face removed","info")},children:"Remove"}),(0,e.jsx)(y,{onClick:async()=>{let a=await g.testOwnerDetection(l);a.detected&&a.action_sent?c("Owner detected \u2014 welcome action sent","success"):a.detected?c("Owner detected, but ESP32 cloud link is offline","error"):c(a.error||"Owner not detected in test window","error")},children:"Test Detection"})]})]})]})]})]})}export{at as CameraView};
