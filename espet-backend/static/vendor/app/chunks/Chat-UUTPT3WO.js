import{b as j}from"./chunk-KG4LTVLX.js";import{a as F}from"./chunk-Y6KLOTDV.js";import"./chunk-7T3PPQMJ.js";import"./chunk-XV6KVLCF.js";import{I as H,L as G,S as d,Z as L,a as X,f as M,i as _,k as O,l as S,u as z,x as J,y as U,z as $}from"./chunk-J2GSQH7T.js";import{d as E}from"./chunk-NM6J3ND7.js";var o=E(X(),1);var e=E(H(),1),K="espet.chat.v1",Y=6e4,P=80,q=G(({css:r})=>({wrap:r`
    display: flex;
    flex-direction: column;
    height: calc(100dvh - var(--espet-nav-h) - 32px);
    min-height: 420px;
  `,head:r`
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 2px;
  `,list:r`
    flex: 1 1 auto;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 8px 4px 16px;
    scroll-behavior: smooth;
  `,row:r`
    display: flex;
    gap: 10px;
    max-width: 860px;
  `,rowUser:r`
    margin-left: auto;
    flex-direction: row-reverse;
  `,bubble:r`
    padding: 10px 14px;
    border-radius: 16px;
    line-height: 1.6;
    color: #e8e8e8;
    max-width: 78%;
    word-break: break-word;
  `,agentBubble:r`
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-top-left-radius: 5px;
  `,userBubble:r`
    background: rgba(255, 255, 255, 0.13);
    border: 1px solid rgba(255, 255, 255, 0.24);
    border-top-right-radius: 5px;
  `,system:r`
    align-self: center;
    font-size: 12px;
    color: #737373;
  `,composer:r`
    display: flex;
    gap: 10px;
    align-items: flex-end;
    padding: 12px;
    border-radius: 16px;
    background: rgba(255, 255, 255, 0.06);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(255, 255, 255, 0.1);
  `,logo:r`
    width: 40px;
    height: 40px;
    border-radius: 11px;
    flex: none;
  `}));function Q(){try{return JSON.parse(localStorage.getItem(K)||"[]")}catch{return[]}}function x(r){try{localStorage.setItem(K,JSON.stringify(r.slice(-P)))}catch{}}function Z(){return`${window.location.protocol==="https:"?"wss:":"ws:"}//${window.location.host}/api/cloud/ws/chat`}function ae(){let{toast:r}=L(),{styles:a,cx:k}=q(),[w,u]=(0,o.useState)(Q),[i,g]=(0,o.useState)("idle"),[f,B]=(0,o.useState)(!1),[v,C]=(0,o.useState)(!1),[T,A]=(0,o.useState)(""),c=(0,o.useRef)(null),m=(0,o.useRef)(),h=(0,o.useRef)(),D=(0,o.useRef)(0),I=(0,o.useRef)(!1),N=(0,o.useRef)(null);(0,o.useEffect)(()=>{N.current?.scrollTo({top:N.current.scrollHeight})},[w,v]);let y=(0,o.useCallback)(t=>{u(s=>{let l=[...s,{...t,id:`${Date.now()}-${Math.random().toString(36).slice(2,6)}`,ts:Date.now()}];return x(l),l.slice(-P)})},[]),R=(0,o.useCallback)(t=>{u(s=>{if(s.some(n=>n.id===t.id))return s;let l=[...s,t];return x(l),l.slice(-P)})},[]),p=(0,o.useCallback)(()=>{C(!1),m.current&&clearTimeout(m.current)},[]),b=(0,o.useCallback)(()=>{if(c.current)try{c.current.close()}catch{}let t=Z();g("connecting");let s;try{s=new WebSocket(t)}catch{g("closed"),r("Could not reach cloud chat gateway","error");return}c.current=s,s.onopen=()=>{g("open")},s.onmessage=l=>{try{let n=JSON.parse(l.data);n.type==="init"?(B(!!n.online),Array.isArray(n.history)&&n.history.length>0&&(u(n.history),x(n.history))):n.type==="device_status"?B(!!n.online):n.type==="status"&&n.status==="thinking"?C(!0):n.type==="response"?(p(),n.message?R(n.message):typeof n.content=="string"&&y({role:n.role||"agent",text:n.content,image:n.image})):n.type==="message"&&n.message?R(n.message):n.type==="photo"?(p(),y({role:"agent",text:n.caption||"",image:n.image_url||n.image})):n.type==="cleared"&&(u([]),x([]))}catch{p()}},s.onclose=()=>{g("closed"),p(),h.current&&clearTimeout(h.current),h.current=setTimeout(()=>{b()},3e3)},s.onerror=()=>{g("closed")}},[p,y,R,r]);(0,o.useEffect)(()=>(b(),()=>{c.current&&c.current.close(),m.current&&clearTimeout(m.current),h.current&&clearTimeout(h.current)}),[b]),(0,o.useEffect)(()=>{I.current=v},[v]);let W=()=>{let t=T.trim();if(!t)return;let s=c.current;if(!s||s.readyState!==WebSocket.OPEN){r("Gateway disconnected \u2014 connecting...","warning"),b();return}s.send(JSON.stringify({type:"message",content:t})),y({role:"user",text:t}),A(""),C(!0);let l=Date.now();D.current=l,m.current=setTimeout(()=>{I.current&&D.current===l&&(p(),y({role:"system",text:"No reply within 60s \u2014 the agent may be busy (tool calls) or unreachable."}))},Y)},V=()=>{u([]),x([]),c.current&&c.current.readyState===WebSocket.OPEN&&c.current.send(JSON.stringify({type:"clear"}))};return(0,e.jsxs)("div",{className:a.wrap,children:[(0,e.jsxs)("div",{className:a.head,children:[(0,e.jsxs)("div",{style:{display:"flex",alignItems:"center",gap:10},children:[(0,e.jsx)("div",{className:`espet-logomark ${a.logo}`,children:(0,e.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"ESPET logo",width:40,height:40})}),(0,e.jsxs)("div",{children:[(0,e.jsx)("div",{style:{fontWeight:600},children:"ESPET \xB7 Desktop Console"}),(0,e.jsx)("div",{style:{fontSize:12,color:"#737373"},className:"espet-mono",children:"channel: cloud_link \xB7 session: dashboard"})]}),(0,e.jsx)(F,{tone:i!=="open"?"danger":f?"success":"warning",pulse:i==="connecting"||i==="open"&&!f,children:i!=="open"?i==="connecting"?"Connecting\u2026":"Gateway Offline":f?"ESP32 Online":"ESP32 Offline (Gateway ready)"})]}),(0,e.jsxs)(z,{children:[w.length>0&&(0,e.jsx)(S,{size:"small",onClick:V,icon:(0,e.jsx)(d,{name:"trash",size:14}),children:"Clear"}),(0,e.jsx)(_,{title:"Reconnect to cloud chat gateway",children:(0,e.jsx)(S,{size:"small",type:i==="open"?"default":"primary",icon:(0,e.jsx)(d,{name:"refresh",size:14}),onClick:b,children:i==="open"?"Reconnect":"Connect"})})]})]}),i==="open"&&!f&&(0,e.jsx)(M,{style:{marginBottom:8},type:"warning",showIcon:!0,message:"ESP32 is offline. Turn it on and make sure it is connected to Wi-Fi."}),i!=="open"&&(0,e.jsx)(M,{style:{marginBottom:8},type:i==="connecting"?"info":"error",showIcon:!0,message:i==="connecting"?"Connecting to the local gateway\u2026":"Disconnected from the local gateway. Reconnecting\u2026"}),(0,e.jsxs)("div",{className:a.list,ref:N,children:[w.length===0&&(0,e.jsx)("div",{className:a.system,children:"Messages are sent to ESP32 through Cloud Link."}),w.map(t=>t.role==="system"?(0,e.jsx)("div",{className:a.system,children:t.text},t.id):(0,e.jsxs)("div",{className:k(a.row,t.role==="user"&&a.rowUser),children:[(0,e.jsx)(O,{size:32,style:{flex:"none",background:t.role==="user"?"rgba(255,255,255,0.16)":"linear-gradient(135deg,#f5f5f5,#a3a3a3)",color:t.role==="user"?"#f5f5f5":"#050505"},children:t.role==="user"?(0,e.jsx)(d,{name:"user",size:16}):(0,e.jsx)(d,{name:"bot",size:16})}),(0,e.jsxs)("div",{className:k(a.bubble,t.role==="user"?a.userBubble:a.agentBubble),children:[t.image&&(0,e.jsx)("div",{style:{marginBottom:t.text?10:0},children:(0,e.jsx)(J,{src:t.image,alt:"Captured photo",style:{maxHeight:340,maxWidth:"100%",borderRadius:12,objectFit:"contain",border:"1px solid rgba(255, 255, 255, 0.12)",background:"rgba(0, 0, 0, 0.35)"}})}),t.role==="agent"?(0,e.jsx)(j,{children:t.text}):(0,e.jsx)("span",{style:{whiteSpace:"pre-wrap"},children:t.text})]})]},t.id)),v&&(0,e.jsxs)("div",{className:a.row,children:[(0,e.jsx)(O,{size:32,style:{flex:"none",background:"linear-gradient(135deg,#f5f5f5,#a3a3a3)",color:"#050505"},children:(0,e.jsx)(d,{name:"bot",size:16})}),(0,e.jsx)("div",{className:k(a.bubble,a.agentBubble),children:(0,e.jsxs)(z,{children:[(0,e.jsx)($,{size:"small"}),(0,e.jsx)("span",{style:{color:"#a3a3a3"},children:"thinking\u2026"})]})})]})]}),(0,e.jsxs)("div",{className:a.composer,children:[(0,e.jsx)(U.TextArea,{value:T,autoSize:{minRows:1,maxRows:5},placeholder:i==="open"?f?"Message ESPET\u2026":"Messages will be sent when ESP32 reconnects\u2026":"Connecting\u2026",disabled:i!=="open",onChange:t=>A(t.target.value),onPressEnter:t=>{t.shiftKey||(t.preventDefault(),W())},style:{background:"transparent",border:"none",boxShadow:"none",color:"#e8e8e8"}}),(0,e.jsx)(S,{type:"primary",disabled:i!=="open"||!T.trim(),icon:(0,e.jsx)(d,{name:"send",size:15}),onClick:W,children:"Send"})]})]})}export{ae as ChatView};
