import{b as X}from"./chunk-ZEK7VGOH.js";import{a as Y}from"./chunk-JSJ2CQ3L.js";import"./chunk-7T3PPQMJ.js";import"./chunk-43GMKEDT.js";import{A as G,J as F,M as j,T as K,Y as p,a as Z,da as V,f as O,i as L,k as P,l as k,u as A,x as U,y as $}from"./chunk-3FCYV7WD.js";import{d as z}from"./chunk-NM6J3ND7.js";var r=z(Z(),1);var t=z(F(),1),q="espet.chat.v1",ee=6e4,B=80,te=j(({css:a})=>({wrap:a`
    display: flex;
    flex-direction: column;
    height: calc(100dvh - var(--espet-nav-h) - 32px);
    min-height: 420px;
    @media (max-width: 819px) {
      flex: 1 1 0;
      min-height: 0;
      height: auto;
      gap: 4px;
    }
  `,head:a`
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 2px;
    @media (max-width: 819px) {
      flex: none;
      gap: 6px;
      padding: 0;
      & button {
        width: 36px;
        height: 36px;
      }
    }
  `,mobileStatus:a`
    && {
      padding: 3px 8px;
      font-size: 12px;
    }
  `,mobileAlert:a`
    && {
      flex: none;
      padding: 4px 8px;
      gap: 6px;
      font-size: 12px;
      line-height: 1.3;
    }
  `,list:a`
    flex: 1 1 auto;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 8px 4px 16px;
    scroll-behavior: smooth;
    @media (max-width: 819px) {
      flex: 1 1 0;
      min-height: 0;
      overscroll-behavior-y: contain;
      scroll-behavior: auto;
      gap: 8px;
      padding: 2px 0 4px;
    }
  `,row:a`
    display: flex;
    gap: 10px;
    max-width: 860px;
    @media (max-width: 819px) {
      flex: none;
      gap: 6px;
      max-width: 100%;
    }
  `,rowUser:a`
    margin-left: auto;
    flex-direction: row-reverse;
  `,bubble:a`
    padding: 10px 14px;
    border-radius: 16px;
    line-height: 1.6;
    color: #e8e8e8;
    max-width: 78%;
    word-break: break-word;
    @media (max-width: 819px) {
      min-width: 0;
      max-width: 90%;
      padding: 6px 9px;
      font-size: 13px;
      line-height: 1.45;
      overflow-wrap: anywhere;
    }
  `,agentBubble:a`
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-top-left-radius: 5px;
  `,userBubble:a`
    background: rgba(255, 255, 255, 0.13);
    border: 1px solid rgba(255, 255, 255, 0.24);
    border-top-right-radius: 5px;
  `,system:a`
    align-self: center;
    font-size: 12px;
    color: #737373;
  `,composer:a`
    display: flex;
    gap: 10px;
    align-items: flex-end;
    padding: 12px;
    border-radius: 16px;
    background: rgba(255, 255, 255, 0.06);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(255, 255, 255, 0.1);
    @media (max-width: 819px) {
      flex: none;
      gap: 6px;
      padding: 6px;
      & textarea {
        min-width: 0;
        font-size: 16px;
      }
    }
  `,logo:a`
    width: 40px;
    height: 40px;
    border-radius: 11px;
    flex: none;
  `}));function ne(){try{return JSON.parse(localStorage.getItem(q)||"[]")}catch{return[]}}function w(a){try{localStorage.setItem(q,JSON.stringify(a.slice(-B)))}catch{}}function oe(){return`${window.location.protocol==="https:"?"wss:":"ws:"}//${window.location.host}/api/cloud/ws/chat`}function pe(){let{toast:a}=V(),{styles:s,cx:v}=te(),n=K(),[S,g]=(0,r.useState)(ne),[l,f]=(0,r.useState)("idle"),[m,D]=(0,r.useState)(!1),[T,C]=(0,r.useState)(!1),[E,I]=(0,r.useState)(""),d=(0,r.useRef)(null),h=(0,r.useRef)(),x=(0,r.useRef)(),W=(0,r.useRef)(0),H=(0,r.useRef)(!1),N=(0,r.useRef)(null),M=(0,r.useRef)(!0);(0,r.useEffect)(()=>{let e=N.current;e&&(M.current=!0,e.scrollTo({top:e.scrollHeight}))},[S,T]),(0,r.useEffect)(()=>{let e=N.current;if(!n||!e)return;let i=new ResizeObserver(()=>{M.current&&(e.scrollTop=e.scrollHeight)});return i.observe(e),()=>i.disconnect()},[n]);let b=(0,r.useCallback)(e=>{g(i=>{let c=[...i,{...e,id:`${Date.now()}-${Math.random().toString(36).slice(2,6)}`,ts:Date.now()}];return w(c),c.slice(-B)})},[]),R=(0,r.useCallback)(e=>{g(i=>{if(i.some(o=>o.id===e.id))return i;let c=[...i,e];return w(c),c.slice(-B)})},[]),u=(0,r.useCallback)(()=>{C(!1),h.current&&clearTimeout(h.current)},[]),y=(0,r.useCallback)(()=>{if(d.current)try{d.current.close()}catch{}let e=oe();f("connecting");let i;try{i=new WebSocket(e)}catch{f("closed"),a("Could not reach cloud chat gateway","error");return}d.current=i,i.onopen=()=>{f("open")},i.onmessage=c=>{try{let o=JSON.parse(c.data);o.type==="init"?(D(!!o.online),Array.isArray(o.history)&&o.history.length>0&&(g(o.history),w(o.history))):o.type==="device_status"?D(!!o.online):o.type==="status"&&o.status==="thinking"?C(!0):o.type==="response"?(u(),o.message?R(o.message):typeof o.content=="string"&&b({role:o.role||"agent",text:o.content,image:o.image})):o.type==="message"&&o.message?R(o.message):o.type==="photo"?(u(),b({role:"agent",text:o.caption||"",image:o.image_url||o.image})):o.type==="cleared"&&(g([]),w([]))}catch{u()}},i.onclose=()=>{f("closed"),u(),x.current&&clearTimeout(x.current),x.current=setTimeout(()=>{y()},3e3)},i.onerror=()=>{f("closed")}},[u,b,R,a]);(0,r.useEffect)(()=>(y(),()=>{d.current&&d.current.close(),h.current&&clearTimeout(h.current),x.current&&clearTimeout(x.current)}),[y]),(0,r.useEffect)(()=>{H.current=T},[T]);let _=()=>{let e=E.trim();if(!e)return;let i=d.current;if(!i||i.readyState!==WebSocket.OPEN){a("Gateway disconnected \u2014 connecting...","warning"),y();return}i.send(JSON.stringify({type:"message",content:e})),b({role:"user",text:e}),I(""),C(!0);let c=Date.now();W.current=c,h.current=setTimeout(()=>{H.current&&W.current===c&&(u(),b({role:"system",text:"No reply within 60s \u2014 the agent may be busy (tool calls) or unreachable."}))},ee)},Q=()=>{g([]),w([]),d.current&&d.current.readyState===WebSocket.OPEN&&d.current.send(JSON.stringify({type:"clear"}))},J=l==="open"?"Reconnect":"Connect";return(0,t.jsxs)("div",{className:s.wrap,children:[(0,t.jsxs)("div",{className:s.head,children:[(0,t.jsxs)("div",{style:{display:"flex",alignItems:"center",gap:10},children:[!n&&(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:`espet-logomark ${s.logo}`,children:(0,t.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"ESPET logo",width:40,height:40})}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{style:{fontWeight:600},children:"ESPET \xB7 Desktop Console"}),(0,t.jsx)("div",{style:{fontSize:12,color:"#737373"},className:"espet-mono",children:"channel: cloud_link \xB7 session: dashboard"})]})]}),(0,t.jsx)(Y,{className:n?s.mobileStatus:void 0,tone:l!=="open"?"danger":m?"success":"warning",pulse:l==="connecting"||l==="open"&&!m,children:l!=="open"?l==="connecting"?"Connecting\u2026":"Gateway Offline":m?"ESP32 Online":n?"ESP32 Offline":"ESP32 Offline (Gateway ready)"})]}),(0,t.jsxs)(A,{children:[S.length>0&&(0,t.jsx)(k,{size:"small",onClick:Q,icon:(0,t.jsx)(p,{name:"trash",size:14}),"aria-label":n?"Clear":void 0,children:!n&&"Clear"}),(0,t.jsx)(L,{title:"Reconnect to cloud chat gateway",children:(0,t.jsx)(k,{size:"small",type:l==="open"?"default":"primary",icon:(0,t.jsx)(p,{name:"refresh",size:14}),onClick:y,"aria-label":n?J:void 0,children:!n&&J})})]})]}),l==="open"&&!m&&(0,t.jsx)(O,{className:n?s.mobileAlert:void 0,style:n?void 0:{marginBottom:8},type:"warning",showIcon:!0,message:n?"Turn on ESP32 and connect it to Wi-Fi.":"ESP32 is offline. Turn it on and make sure it is connected to Wi-Fi."}),l!=="open"&&(0,t.jsx)(O,{className:n?s.mobileAlert:void 0,style:n?void 0:{marginBottom:8},type:l==="connecting"?"info":"error",showIcon:!0,message:l==="connecting"?n?"Connecting to gateway\u2026":"Connecting to the local gateway\u2026":n?"Gateway disconnected. Reconnecting\u2026":"Disconnected from the local gateway. Reconnecting\u2026"}),(0,t.jsxs)("div",{className:s.list,ref:N,role:n?"region":void 0,"aria-label":n?"Chat history":void 0,tabIndex:n?0:void 0,onScroll:n?e=>{let{scrollHeight:i,clientHeight:c,scrollTop:o}=e.currentTarget;M.current=i-c-o<=2}:void 0,children:[S.length===0&&(0,t.jsx)("div",{className:s.system,children:"Messages are sent to ESP32 through Cloud Link."}),S.map(e=>e.role==="system"?(0,t.jsx)("div",{className:s.system,children:e.text},e.id):(0,t.jsxs)("div",{className:v(s.row,e.role==="user"&&s.rowUser),children:[(0,t.jsx)(P,{size:n?24:32,style:{flex:"none",background:e.role==="user"?"rgba(255,255,255,0.16)":"linear-gradient(135deg,#f5f5f5,#a3a3a3)",color:e.role==="user"?"#f5f5f5":"#050505"},children:e.role==="user"?(0,t.jsx)(p,{name:"user",size:16}):(0,t.jsx)(p,{name:"bot",size:16})}),(0,t.jsxs)("div",{className:v(s.bubble,e.role==="user"?s.userBubble:s.agentBubble),children:[e.image&&(0,t.jsx)("div",{style:{marginBottom:e.text?10:0},children:(0,t.jsx)(U,{src:e.image,alt:"Captured photo",style:{maxHeight:340,maxWidth:"100%",borderRadius:12,objectFit:"contain",border:"1px solid rgba(255, 255, 255, 0.12)",background:"rgba(0, 0, 0, 0.35)"}})}),e.role==="agent"?(0,t.jsx)(X,{fontSize:n?13:void 0,lineHeight:n?1.45:void 0,headerMultiple:n?.25:void 0,marginMultiple:n?.75:void 0,children:e.text}):(0,t.jsx)("span",{style:{whiteSpace:"pre-wrap"},children:e.text})]})]},e.id)),T&&(0,t.jsxs)("div",{className:s.row,children:[(0,t.jsx)(P,{size:n?24:32,style:{flex:"none",background:"linear-gradient(135deg,#f5f5f5,#a3a3a3)",color:"#050505"},children:(0,t.jsx)(p,{name:"bot",size:16})}),(0,t.jsx)("div",{className:v(s.bubble,s.agentBubble),children:(0,t.jsxs)(A,{children:[(0,t.jsx)(G,{size:"small"}),(0,t.jsx)("span",{style:{color:"#a3a3a3"},children:"thinking\u2026"})]})})]})]}),(0,t.jsxs)("div",{className:v(s.composer,n&&"espet-chat-composer"),children:[(0,t.jsx)($.TextArea,{value:E,autoSize:{minRows:1,maxRows:n?2:5},placeholder:l==="open"?n||m?"Message ESPET\u2026":"Messages will be sent when ESP32 reconnects\u2026":"Connecting\u2026","aria-label":n?"Message ESPET":void 0,disabled:l!=="open",onChange:e=>I(e.target.value),onPressEnter:e=>{e.shiftKey||(e.preventDefault(),_())},style:{background:"transparent",border:"none",boxShadow:"none",color:"#e8e8e8"}}),(0,t.jsx)(k,{type:"primary",disabled:l!=="open"||!E.trim(),icon:(0,t.jsx)(p,{name:"send",size:15}),onPointerDown:n?e=>{let i=document.activeElement;i instanceof HTMLTextAreaElement&&e.currentTarget.parentElement?.contains(i)&&e.preventDefault()}:void 0,onClick:_,children:"Send"})]})]})}export{pe as ChatView};
