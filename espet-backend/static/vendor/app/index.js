import{a as K,b as B,c as E,d as T,e as j}from"./chunks/chunk-LN542BYH.js";import{b as P,d as x}from"./chunks/chunk-43GMKEDT.js";import{A as $,G as U,J as g,M as A,R as J,T as M,Y as D,a as F,c as fe,da as Q,ea as X,f as V,g as _,l as z,p as N,v as W,y as q}from"./chunks/chunk-3FCYV7WD.js";import{d as s}from"./chunks/chunk-NM6J3ND7.js";var me=s(fe(),1);var o=s(F(),1);var w=s(g(),1);function Z(){return(0,w.jsxs)("div",{className:"espet-bg","aria-hidden":"true",children:[(0,w.jsx)("div",{className:"espet-orb a"}),(0,w.jsx)("div",{className:"espet-orb b"}),(0,w.jsx)("div",{className:"espet-orb c"}),(0,w.jsx)("div",{className:"espet-orb d"})]})}var L=s(F(),1);var t=s(g(),1),ee=[...K,{id:B.id,label:B.label,icon:B.icon},{id:E.id,label:E.label,icon:E.icon}],O=`
  background: rgba(255, 255, 255, 0.06);
  backdrop-filter: blur(20px) saturate(1.1);
  -webkit-backdrop-filter: blur(20px) saturate(1.1);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
`,ae=A(({css:e})=>({spacer:e`
    height: var(--espet-nav-h);
    flex: none;
  `,bar:e`
    position: fixed;
    top: 14px;
    left: 16px;
    right: 16px;
    margin-inline: auto;
    width: fit-content;
    max-width: calc(100vw - 32px);
    z-index: 40;
    display: flex;
    align-items: center;
    gap: 14px;
    height: 70px;
    min-width: 0;
    overflow: hidden;
    padding: 0 20px;
    border-radius: 20px;
    transform-origin: top center;
    ${O}
  `,brand:e`
    display: flex;
    align-items: center;
    gap: 10px;
    cursor: pointer;
    flex: none;
  `,brandName:e`
    font-weight: 700;
    font-size: 1rem;
    letter-spacing: 0.2px;
  `,brandSub:e`
    font-size: 11px;
    color: #737373;
    margin-top: -3px;
  `,nav:e`
    display: flex;
    align-items: center;
    gap: 4px;
    flex: none;
  `,link:e`
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 8px 14px;
    border-radius: 12px;
    font-size: 0.9rem;
    font-weight: 500;
    color: #a3a3a3;
    cursor: pointer;
    user-select: none;
    white-space: nowrap;
    border: none;
    background: none;
    font-family: inherit;
    transition: color 0.15s ease;
    &:hover {
      color: #e5e5e5;
    }
    &:focus-visible {
      outline: 2px solid rgba(255, 255, 255, 0.55);
      outline-offset: 2px;
    }
    @media (max-width: 1079px) {
      padding: 8px 10px;
    }
  `,linkActive:e`
    color: #ffffff;
  `,linkLabel:e`
    position: relative;
    z-index: 1;
    display: inline-flex;
    align-items: center;
    gap: 8px;
  `,linkText:e`
    display: inline;
    @media (max-width: 1079px) {
      display: none;
    }
  `,activePill:e`
    position: absolute;
    inset: 0;
    z-index: 0;
    border-radius: 12px;
    background: linear-gradient(
      120deg,
      rgba(255, 255, 255, 0.14),
      rgba(255, 255, 255, 0.09)
    );
    border: 1px solid rgba(255, 255, 255, 0.3);
    box-shadow: 0 2px 14px rgba(255, 255, 255, 0.1);
  `,mbar:e`
    position: fixed;
    top: 10px;
    left: 10px;
    right: 10px;
    z-index: 40;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 9px 14px;
    border-radius: 18px;
    transform-origin: top center;
    ${O}
  `,chatBar:e`
    position: relative;
    inset: auto;
    flex: none;
    padding: 6px 10px;

    & .espet-logomark {
      width: 32px;
      height: 32px;
    }

    @container mobile-chat (max-height: 260px) {
      display: none;
    }
  `,dock:e`
    position: fixed;
    bottom: calc(14px + env(safe-area-inset-bottom, 0px));
    left: 16px;
    right: 16px;
    margin-inline: auto;
    width: fit-content;
    z-index: 40;
    display: flex;
    align-items: center;
    gap: 2px;
    padding: 8px;
    border-radius: 22px;
    ${O}
    background: rgba(255, 255, 255, 0.08);
    @media (max-width: 360px) {
      & > div {
        min-width: 43px;
        padding-inline: 4px;
      }
    }
  `,chatDock:e`
    position: relative;
    inset: auto;
    flex: none;
    order: 1;
    max-width: 100%;
    align-self: center;
  `,dockBtn:e`
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    padding: 6px 12px;
    border-radius: 14px;
    color: #a3a3a3;
    font-size: 10px;
    cursor: pointer;
    min-width: 54px;
    transition: color 0.15s ease;
    border: none;
    background: none;
    font-family: inherit;
    &:focus-visible {
      outline: 2px solid rgba(255, 255, 255, 0.55);
      outline-offset: 2px;
    }
    @media (max-width: 400px) {
      min-width: 46px;
      padding: 6px 8px;
    }
  `,dockActive:e`
    color: #ffffff;
  `,dockPill:e`
    position: absolute;
    inset: 0;
    z-index: 0;
    border-radius: 14px;
    background: linear-gradient(
      160deg,
      rgba(255, 255, 255, 0.14),
      rgba(255, 255, 255, 0.08)
    );
    border: 1px solid rgba(255, 255, 255, 0.28);
  `,dockLabel:e`
    position: relative;
    z-index: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
  `}));function te(){let e=P();return(0,t.jsx)(x.span,{className:"espet-logomark",whileHover:e?void 0:{scale:1.12,rotate:-4},whileTap:e?void 0:{scale:.92},transition:{type:"spring",stiffness:400,damping:12},children:(0,t.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"ESPET logo",width:46,height:46})})}function he(){let[e,d]=(0,L.useState)(!1);return(0,L.useEffect)(()=>{let r=()=>d(window.scrollY>28);return r(),window.addEventListener("scroll",r,{passive:!0}),()=>window.removeEventListener("scroll",r)},[]),e}function be({active:e,onClick:d,label:r,icon:i}){let{styles:h,cx:p}=ae(),l=P();return(0,t.jsxs)(x.button,{type:"button",className:p(h.link,e&&h.linkActive),onClick:d,"aria-current":e?"page":void 0,"aria-label":r,title:r,whileHover:l?void 0:{scale:1.05,y:-1},whileTap:l?void 0:{scale:.94},transition:{type:"spring",stiffness:420,damping:24},children:[e&&(0,t.jsx)(x.span,{layoutId:"espet-nav-pill",className:h.activePill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:30}}),(0,t.jsxs)("span",{className:h.linkLabel,children:[(0,t.jsx)(D,{name:i,size:17}),(0,t.jsx)("span",{className:h.linkText,children:r})]})]})}function ie({current:e,onNavigate:d,mobileAction:r}){let{styles:i,cx:h}=ae(),p=M(),l=P(),S={scale:he()&&!l?.97:1},v=n=>l?{duration:0}:{type:"spring",stiffness:260,damping:22,delay:n},u=ee.map(n=>({id:n.id,label:n.label,icon:n.icon,active:e===n.id}));if(p){let n=e==="chat";return(0,t.jsxs)(t.Fragment,{children:[!n&&(0,t.jsx)("div",{className:i.spacer}),(0,t.jsxs)(x.div,{className:h(i.mbar,n&&i.chatBar),initial:l?!1:{y:-80,opacity:0},animate:{y:0,opacity:1,...S},transition:v(0),style:{transformOrigin:"top center"},children:[(0,t.jsxs)("div",{className:i.brand,onClick:()=>d("overview"),children:[(0,t.jsx)(te,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:i.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:i.brandSub,children:T(e).title})]})]}),r]}),(0,t.jsx)(x.nav,{className:h(i.dock,n&&i.chatDock,n&&"espet-mobile-chat-dock"),"aria-label":"Primary",initial:l?!1:{y:90,opacity:0},animate:{y:0,opacity:1},transition:v(.05),children:u.map(c=>(0,t.jsxs)(x.div,{className:h(i.dockBtn,c.active&&i.dockActive),onClick:()=>d(c.id),whileHover:l?void 0:{scale:1.06},whileTap:l?void 0:{scale:.86},transition:{type:"spring",stiffness:460,damping:22},children:[c.active&&(0,t.jsx)(x.span,{layoutId:"espet-dock-pill",className:i.dockPill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:28}}),(0,t.jsxs)("span",{className:i.dockLabel,children:[(0,t.jsx)(D,{name:c.icon,size:20}),(0,t.jsx)("span",{children:c.label})]})]},c.id))})]})}return(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:i.spacer}),(0,t.jsxs)(x.div,{className:i.bar,initial:l?!1:{y:-90,opacity:0},animate:{y:0,opacity:1,...S},transition:v(0),children:[(0,t.jsxs)("div",{className:i.brand,onClick:()=>d("overview"),children:[(0,t.jsx)(te,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:i.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:i.brandSub,children:"Control Center"})]})]}),(0,t.jsx)("nav",{className:i.nav,"aria-label":"Primary",children:ee.map(n=>(0,t.jsx)(be,{active:e===n.id,onClick:()=>d(n.id),label:n.label,icon:n.icon},n.id))})]})]})}var ne=s(g(),1),k={accent:"#e5e5e5",blue:"#93c5fd",success:"#8fd9ae",warning:"#e6cf94",danger:"#eda7a7",successBg:"rgba(143, 217, 174, 0.10)",warningBg:"rgba(230, 207, 148, 0.10)",dangerBg:"rgba(237, 167, 167, 0.10)",successBorder:"rgba(143, 217, 174, 0.28)",warningBorder:"rgba(230, 207, 148, 0.28)",dangerBorder:"rgba(237, 167, 167, 0.28)",violet:"#a3a3a3",amber:"#d4d4d4",red:"#a3a3a3",bg:"#050505",elevated:"#101010",text:"#f5f5f5",textMuted:"#a3a3a3",textDim:"#737373",border:"rgba(255,255,255,0.08)",glass:"rgba(255,255,255,0.055)",glassStrong:"rgba(255,255,255,0.08)"},xe={algorithm:U.darkAlgorithm,token:{colorPrimary:k.accent,colorInfo:"#d4d4d4",colorSuccess:k.success,colorWarning:k.warning,colorError:k.danger,colorBgBase:k.bg,colorBgContainer:k.elevated,borderRadius:14,controlHeight:40,fontFamily:'Outfit, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',fontFamilyCode:"'JetBrains Mono', ui-monospace, monospace",fontSize:15},components:{Modal:{contentBg:"#0d0d0d",headerBg:"#0d0d0d"},Message:{contentBg:"#141414"},Card:{colorBgContainer:"rgba(255,255,255,0.055)"},Segmented:{itemSelectedBg:"rgba(147, 197, 253, 0.22)",itemSelectedColor:"#dbeafe"},Radio:{colorPrimary:"rgba(147, 197, 253, 0.5)",buttonSolidCheckedBg:"rgba(147, 197, 253, 0.22)",buttonSolidCheckedColor:"#dbeafe",buttonSolidCheckedBorderColor:"rgba(147, 197, 253, 0.35)"},Button:{paddingInline:18,paddingInlineSM:12,paddingInlineLG:26,controlHeight:40,controlHeightSM:30,fontWeight:500}}};function R({children:e}){return(0,ne.jsx)(J,{appearance:"dark",themeMode:"dark",theme:xe,children:e})}var a=s(g(),1),oe={overview:(0,o.lazy)(()=>import("./chunks/Home-INGJRRDO.js").then(e=>({default:e.HomeView}))),cloud:(0,o.lazy)(()=>import("./chunks/Cloud-52W2X4WY.js").then(e=>({default:e.CloudView}))),chat:(0,o.lazy)(()=>import("./chunks/Chat-JBTTORQO.js").then(e=>({default:e.ChatView}))),camera:(0,o.lazy)(()=>import("./chunks/Camera-VPLYTUFQ.js").then(e=>({default:e.CameraView}))),assistant:(0,o.lazy)(()=>import("./chunks/AssistantPage-LHDD6CSA.js").then(e=>({default:e.AssistantPage}))),system:(0,o.lazy)(()=>import("./chunks/SystemPage-G52O22FT.js").then(e=>({default:e.SystemPage})))},ue=A(({css:e})=>({shell:e`
    position: relative;
    z-index: 1;
    min-height: 100dvh;
    display: flex;
    flex-direction: column;
  `,mobileChatShell:e`
    position: fixed;
    inset-inline: 0;
    top: var(--chat-viewport-top, 0px);
    height: var(--chat-viewport-height, 100dvh);
    min-height: 0;
    overflow: clip;
    gap: 6px;
    padding:
      max(6px, env(safe-area-inset-top, 0px))
      max(10px, env(safe-area-inset-right, 0px))
      max(6px, env(safe-area-inset-bottom, 0px))
      max(10px, env(safe-area-inset-left, 0px));
    container: mobile-chat / size;

    &:has(.espet-chat-composer textarea:focus) .espet-mobile-chat-dock {
      display: none;
    }
  `,content:e`
    flex: 1 1 auto;
    width: 100%;
    max-width: 1080px;
    margin: 0 auto;
    padding: 22px 22px 90px;
  `,mobileAssistantContent:e`
    @media (max-width: 819px) {
      && {
        padding-inline: 12px 48px;
      }
    }
  `,mobileChatContent:e`
    flex: 1 1 0;
    min-height: 0;
    min-width: 0;
    display: flex;
    flex-direction: column;
    padding: 0;
  `,head:e`
    margin-bottom: 18px;
    h1 {
      margin: 0;
      font-size: 1.35rem;
      font-weight: 700;
      letter-spacing: -0.2px;
    }
    p {
      margin: 4px 0 0;
      color: #a3a3a3;
      font-size: 0.9rem;
      max-width: 720px;
    }
  `,footer:e`
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 12px;
    padding: 26px 22px 30px;
    font-size: 12px;
    letter-spacing: 0.5px;
    background: none;
    border: none;
  `,footBrand:e`
    color: #a3a3a3;
    font-weight: 600;
  `,footSep:e`
    color: #3f3f46;
  `}));function se(){return j(location.hash.replace(/^#/,"")||"overview")}function re(){return(0,a.jsx)("form",{action:"/logout",method:"post",children:(0,a.jsx)(z,{type:"text",size:"small",htmlType:"submit",children:"Sign out"})})}function we(){let{styles:e,cx:d}=ue(),{anyDirty:r,clearAllDirty:i,confirm:h}=Q(),[p,l]=(0,o.useState)(se),I=(0,o.useRef)(r);I.current=r,(0,o.useEffect)(()=>{location.hash||location.replace("#overview");let m=()=>l(se());return window.addEventListener("hashchange",m),()=>window.removeEventListener("hashchange",m)},[]);let S=m=>{let b=j(m);b.view===p.view&&b.section===p.section||(I.current?h({title:"Unsaved changes",message:"You have unsaved edits on this page. Leave anyway?",okLabel:"Discard & leave",danger:!0}).then(y=>{y&&(i(),location.hash=m)}):location.hash=m)},v=T(p.view),u=M(),n=u&&p.view==="cloud",c=u&&p.view==="chat",Y=(0,o.useRef)(null);(0,o.useLayoutEffect)(()=>{let m=Y.current,b=window.visualViewport;if(!c||!m||!b)return;let y=0,G=()=>{y=0,b.scale===1&&(m.style.setProperty("--chat-viewport-height",`${b.height}px`),m.style.setProperty("--chat-viewport-top",`${Math.max(0,b.offsetTop)}px`))},C=()=>{y||(y=requestAnimationFrame(G))};return G(),b.addEventListener("resize",C),b.addEventListener("scroll",C),()=>{b.removeEventListener("resize",C),b.removeEventListener("scroll",C),cancelAnimationFrame(y),m.style.removeProperty("--chat-viewport-height"),m.style.removeProperty("--chat-viewport-top")}},[c]);let ge=oe[p.view]??oe.overview;return(0,a.jsxs)("div",{className:d(e.shell,c&&e.mobileChatShell),ref:c?Y:void 0,children:[(0,a.jsx)(Z,{}),(0,a.jsx)(ie,{current:p.view,onNavigate:S,mobileAction:u?(0,a.jsx)(re,{}):void 0}),(0,a.jsxs)("main",{className:d(e.content,c&&e.mobileChatContent,p.view==="assistant"&&e.mobileAssistantContent),id:"view-root",style:u&&!c?{paddingBottom:"calc(96px + env(safe-area-inset-bottom, 0px))"}:void 0,children:[p.view!=="chat"&&(0,a.jsxs)("header",{className:e.head,children:[(0,a.jsx)("h1",{children:v.title}),!n&&(0,a.jsx)("p",{children:v.subtitle})]}),(0,a.jsx)(o.Suspense,{fallback:(0,a.jsx)(N,{style:{background:"rgba(255,255,255,0.05)",border:"1px solid rgba(255,255,255,0.1)"},children:(0,a.jsx)(W,{justify:"center",style:{padding:48},children:(0,a.jsx)($,{tip:"Loading\u2026",size:"large"})})}),children:(0,a.jsx)(ge,{section:p.section})})]}),!u&&(0,a.jsxs)("footer",{className:e.footer,children:[(0,a.jsx)("span",{className:e.footBrand,children:"ESPET Control Center"}),(0,a.jsx)("span",{className:e.footSep,children:"\xB7"}),(0,a.jsx)(re,{})]})]})}function pe(){return(0,a.jsx)(R,{children:(0,a.jsx)(_,{children:(0,a.jsx)(X,{children:(0,a.jsx)(we,{})})})})}var le=s(F(),1);var f=s(g(),1),ve={password:"Incorrect master password.",retry:"Too many attempts. Try again in one minute.",setup:"Set DASHBOARD_MASTER_PASSWORD in the backend environment, then restart ESPET."};function de(){let[e,d]=(0,le.useState)(!1),r=ve[new URLSearchParams(location.search).get("error")??""];return(0,f.jsx)(R,{children:(0,f.jsx)("main",{className:"espet-login",children:(0,f.jsx)(N,{className:"espet-login-card",children:(0,f.jsxs)("form",{method:"post",action:"/login",onSubmit:()=>d(!0),children:[(0,f.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"",width:"48",height:"48"}),(0,f.jsx)("h1",{children:"Sign in to ESPET"}),r&&(0,f.jsx)(V,{type:"error",message:r,showIcon:!0}),(0,f.jsx)("label",{htmlFor:"master-password",children:"Master password"}),(0,f.jsx)(q.Password,{id:"master-password",name:"password",autoComplete:"current-password",required:!0,size:"large"}),(0,f.jsx)(z,{type:"primary",htmlType:"submit",size:"large",loading:e,block:!0,children:"Sign in"})]})})})})}var H=s(g(),1),ce=document.getElementById("root");ce&&(0,me.createRoot)(ce).render(location.pathname==="/login"?(0,H.jsx)(de,{}):(0,H.jsx)(pe,{}));
