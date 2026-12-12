import{a as ne,b as B,c as M,d as L,e as H}from"./chunks/chunk-LN542BYH.js";import{b as T,d as u}from"./chunks/chunk-72L5QS7A.js";import{A as ee,G as te,J as g,M as E,R as ae,T as R,Y as O,a as D,c as ye,da as ie,ea as oe,f as Q,g as K,l as A,p as P,v as X,y as Z}from"./chunks/chunk-LQ5UHXJE.js";import{d as s}from"./chunks/chunk-NM6J3ND7.js";var we=s(ye(),1);var o=s(D(),1);var w=s(g(),1);function re(){return(0,w.jsxs)("div",{className:"espet-bg","aria-hidden":"true",children:[(0,w.jsx)("div",{className:"espet-orb a"}),(0,w.jsx)("div",{className:"espet-orb b"}),(0,w.jsx)("div",{className:"espet-orb c"}),(0,w.jsx)("div",{className:"espet-orb d"})]})}var I=s(D(),1);var t=s(g(),1),se=[...ne,{id:B.id,label:B.label,icon:B.icon},{id:M.id,label:M.label,icon:M.icon}],W=`
  background: rgba(255, 255, 255, 0.06);
  backdrop-filter: blur(20px) saturate(1.1);
  -webkit-backdrop-filter: blur(20px) saturate(1.1);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
`,le=E(({css:e})=>({spacer:e`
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
    ${W}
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
    ${W}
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
    bottom: calc(14px + env(safe-area-inset-bottom, 0px) - var(--dock-layout-loss, 0px));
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
    ${W}
    background: rgba(255, 255, 255, 0.08);
    @media (max-width: 360px) {
      & > div {
        min-width: 43px;
        padding-inline: 4px;
      }
    }
  `,chatDock:e`
    position: absolute;
    bottom: calc(14px + env(safe-area-inset-bottom, 0px) - var(--chat-covered-bottom, 0px));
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
  `}));function pe(){let e=T();return(0,t.jsx)(u.span,{className:"espet-logomark",whileHover:e?void 0:{scale:1.12,rotate:-4},whileTap:e?void 0:{scale:.92},transition:{type:"spring",stiffness:400,damping:12},children:(0,t.jsx)("img",{src:"/static/brand/espet_logo.png",alt:"ESPET logo",width:46,height:46})})}function ke(){let[e,d]=(0,I.useState)(!1);return(0,I.useEffect)(()=>{let p=()=>d(window.scrollY>28);return p(),window.addEventListener("scroll",p,{passive:!0}),()=>window.removeEventListener("scroll",p)},[]),e}function Se({active:e,onClick:d,label:p,icon:n}){let{styles:b,cx:c}=le(),l=T();return(0,t.jsxs)(u.button,{type:"button",className:c(b.link,e&&b.linkActive),onClick:d,"aria-current":e?"page":void 0,"aria-label":p,title:p,whileHover:l?void 0:{scale:1.05,y:-1},whileTap:l?void 0:{scale:.94},transition:{type:"spring",stiffness:420,damping:24},children:[e&&(0,t.jsx)(u.span,{layoutId:"espet-nav-pill",className:b.activePill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:30}}),(0,t.jsxs)("span",{className:b.linkLabel,children:[(0,t.jsx)(O,{name:n,size:17}),(0,t.jsx)("span",{className:b.linkText,children:p})]})]})}function de({current:e,onNavigate:d,mobileAction:p}){let{styles:n,cx:b}=le(),c=R(),l=T(),S={scale:ke()&&!l?.97:1},v=i=>l?{duration:0}:{type:"spring",stiffness:260,damping:22,delay:i},x=se.map(i=>({id:i.id,label:i.label,icon:i.icon,active:e===i.id}));if(c){let i=e==="chat";return(0,t.jsxs)(t.Fragment,{children:[!i&&(0,t.jsx)("div",{className:n.spacer}),(0,t.jsxs)(u.div,{className:b(n.mbar,i&&n.chatBar),initial:l?!1:{y:-80,opacity:0},animate:{y:0,opacity:1,...S},transition:v(0),style:{transformOrigin:"top center"},children:[(0,t.jsxs)("div",{className:n.brand,onClick:()=>d("overview"),children:[(0,t.jsx)(pe,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:n.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:n.brandSub,children:L(e).title})]})]}),p]}),(0,t.jsx)(u.nav,{className:b(n.dock,i&&n.chatDock),"aria-label":"Primary",initial:l?!1:{y:90,opacity:0},animate:{y:0,opacity:1},transition:v(.05),children:x.map(m=>(0,t.jsxs)(u.div,{className:b(n.dockBtn,m.active&&n.dockActive),onClick:()=>d(m.id),whileHover:l?void 0:{scale:1.06},whileTap:l?void 0:{scale:.86},transition:{type:"spring",stiffness:460,damping:22},children:[m.active&&(0,t.jsx)(u.span,{layoutId:"espet-dock-pill",className:n.dockPill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:28}}),(0,t.jsxs)("span",{className:n.dockLabel,children:[(0,t.jsx)(O,{name:m.icon,size:20}),(0,t.jsx)("span",{children:m.label})]})]},m.id))})]})}return(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:n.spacer}),(0,t.jsxs)(u.div,{className:n.bar,initial:l?!1:{y:-90,opacity:0},animate:{y:0,opacity:1,...S},transition:v(0),children:[(0,t.jsxs)("div",{className:n.brand,onClick:()=>d("overview"),children:[(0,t.jsx)(pe,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:n.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:n.brandSub,children:"Control Center"})]})]}),(0,t.jsx)("nav",{className:n.nav,"aria-label":"Primary",children:se.map(i=>(0,t.jsx)(Se,{active:e===i.id,onClick:()=>d(i.id),label:i.label,icon:i.icon},i.id))})]})]})}var ce=s(g(),1),k={accent:"#e5e5e5",blue:"#93c5fd",success:"#8fd9ae",warning:"#e6cf94",danger:"#eda7a7",successBg:"rgba(143, 217, 174, 0.10)",warningBg:"rgba(230, 207, 148, 0.10)",dangerBg:"rgba(237, 167, 167, 0.10)",successBorder:"rgba(143, 217, 174, 0.28)",warningBorder:"rgba(230, 207, 148, 0.28)",dangerBorder:"rgba(237, 167, 167, 0.28)",violet:"#a3a3a3",amber:"#d4d4d4",red:"#a3a3a3",bg:"#050505",elevated:"#101010",text:"#f5f5f5",textMuted:"#a3a3a3",textDim:"#737373",border:"rgba(255,255,255,0.08)",glass:"rgba(255,255,255,0.055)",glassStrong:"rgba(255,255,255,0.08)"},ze={algorithm:te.darkAlgorithm,token:{colorPrimary:k.accent,colorInfo:"#d4d4d4",colorSuccess:k.success,colorWarning:k.warning,colorError:k.danger,colorBgBase:k.bg,colorBgContainer:k.elevated,borderRadius:14,controlHeight:40,fontFamily:'Outfit, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',fontFamilyCode:"'JetBrains Mono', ui-monospace, monospace",fontSize:15},components:{Modal:{contentBg:"#0d0d0d",headerBg:"#0d0d0d"},Message:{contentBg:"#141414"},Card:{colorBgContainer:"rgba(255,255,255,0.055)"},Segmented:{itemSelectedBg:"rgba(147, 197, 253, 0.22)",itemSelectedColor:"#dbeafe"},Radio:{colorPrimary:"rgba(147, 197, 253, 0.5)",buttonSolidCheckedBg:"rgba(147, 197, 253, 0.22)",buttonSolidCheckedColor:"#dbeafe",buttonSolidCheckedBorderColor:"rgba(147, 197, 253, 0.35)"},Button:{paddingInline:18,paddingInlineSM:12,paddingInlineLG:26,controlHeight:40,controlHeightSM:30,fontWeight:500}}};function q({children:e}){return(0,ce.jsx)(ae,{appearance:"dark",themeMode:"dark",theme:ze,children:e})}var a=s(g(),1),me={overview:(0,o.lazy)(()=>import("./chunks/Home-YHKDWCM3.js").then(e=>({default:e.HomeView}))),cloud:(0,o.lazy)(()=>import("./chunks/Cloud-2YATNIOO.js").then(e=>({default:e.CloudView}))),chat:(0,o.lazy)(()=>import("./chunks/Chat-HD7FFDWC.js").then(e=>({default:e.ChatView}))),camera:(0,o.lazy)(()=>import("./chunks/Camera-JVJHLVDW.js").then(e=>({default:e.CameraView}))),assistant:(0,o.lazy)(()=>import("./chunks/AssistantPage-E4L6XW4C.js").then(e=>({default:e.AssistantPage}))),system:(0,o.lazy)(()=>import("./chunks/SystemPage-PXZWMOCY.js").then(e=>({default:e.SystemPage})))},Ce=E(({css:e})=>({shell:e`
    position: relative;
    z-index: 1;
    min-height: 100dvh;
    display: flex;
    flex-direction: column;
  `,desktopChatShell:e`
    height: 100dvh;
    overflow: clip;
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
      max(6px, calc(88px + env(safe-area-inset-bottom, 0px) - var(--chat-covered-bottom, 0px)))
      max(10px, env(safe-area-inset-left, 0px));
    container: mobile-chat / size;
  `,content:e`
    flex: 1 1 auto;
    width: 100%;
    max-width: 1080px;
    margin: 0 auto;
    padding: 22px 22px 90px;
  `,mobileAssistantContent:e`
    @media (max-width: 819px) {
      && {
        padding-inline: 30px;
      }
    }
  `,chatContent:e`
    flex: 1 1 0;
    min-height: 0;
    min-width: 0;
    display: flex;
    flex-direction: column;
    padding: 0 22px 10px;
    @media (max-width: 819px) {
      padding: 0;
    }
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
  `}));function ge(){return H(location.hash.replace(/^#/,"")||"overview")}function he(){return(0,a.jsx)("form",{action:"/logout",method:"post",children:(0,a.jsx)(A,{type:"text",size:"small",htmlType:"submit",children:"Sign out"})})}function Ne(){let{styles:e,cx:d}=Ce(),{anyDirty:p,clearAllDirty:n,confirm:b}=ie(),[c,l]=(0,o.useState)(ge),F=(0,o.useRef)(p);F.current=p,(0,o.useEffect)(()=>{location.hash||location.replace("#overview");let r=()=>l(ge());return window.addEventListener("hashchange",r),()=>window.removeEventListener("hashchange",r)},[]);let S=r=>{let f=H(r);f.view===c.view&&f.section===c.section||(F.current?b({title:"Unsaved changes",message:"You have unsaved edits on this page. Leave anyway?",okLabel:"Discard & leave",danger:!0}).then(z=>{z&&(n(),location.hash=r)}):location.hash=r)},v=L(c.view),x=R(),i=x&&c.view==="cloud",m=c.view==="chat",j=x&&m,G=(0,o.useRef)(null);(0,o.useLayoutEffect)(()=>{let r=G.current,f=window.visualViewport;if(!x||!r)return;let z=window.innerWidth,V=window.innerHeight,C=0,_=()=>{if(C=0,f&&f.scale!==1)return;let N=window.innerHeight;(window.innerWidth!==z||!document.activeElement?.matches("input, textarea, [contenteditable=true]"))&&(V=N),z=window.innerWidth;let $=Math.max(0,V-N);if(r.style.setProperty("--dock-layout-loss",`${$}px`),j){let U=Math.max(0,f?.offsetTop??0),J=f?.height??N;r.style.setProperty("--chat-viewport-height",`${J}px`),r.style.setProperty("--chat-viewport-top",`${U}px`),r.style.setProperty("--chat-covered-bottom",`${Math.max(0,N+$-J-U)}px`)}},y=()=>{C||(C=requestAnimationFrame(_))};return _(),window.addEventListener("resize",y),f?.addEventListener("resize",y),f?.addEventListener("scroll",y),()=>{window.removeEventListener("resize",y),f?.removeEventListener("resize",y),f?.removeEventListener("scroll",y),r.style.removeProperty("--dock-layout-loss"),r.style.removeProperty("--chat-covered-bottom"),cancelAnimationFrame(C),r.style.removeProperty("--chat-viewport-height"),r.style.removeProperty("--chat-viewport-top")}},[x,j]);let ve=me[c.view]??me.overview;return(0,a.jsxs)("div",{className:d(e.shell,m&&(x?e.mobileChatShell:e.desktopChatShell)),ref:G,children:[(0,a.jsx)(re,{}),(0,a.jsx)(de,{current:c.view,onNavigate:S,mobileAction:x?(0,a.jsx)(he,{}):void 0}),(0,a.jsxs)("main",{className:d(e.content,m&&e.chatContent,c.view==="assistant"&&e.mobileAssistantContent),id:"view-root",style:x&&!j?{paddingBottom:"calc(96px + env(safe-area-inset-bottom, 0px))"}:void 0,children:[!m&&(0,a.jsxs)("header",{className:e.head,children:[(0,a.jsx)("h1",{children:v.title}),!i&&(0,a.jsx)("p",{children:v.subtitle})]}),(0,a.jsx)(o.Suspense,{fallback:(0,a.jsx)(P,{style:{background:"rgba(255,255,255,0.05)",border:"1px solid rgba(255,255,255,0.1)"},children:(0,a.jsx)(X,{justify:"center",style:{padding:48},children:(0,a.jsx)(ee,{tip:"Loading\u2026",size:"large"})})}),children:(0,a.jsx)(ve,{section:c.section})})]}),!x&&!m&&(0,a.jsxs)("footer",{className:e.footer,children:[(0,a.jsx)("span",{className:e.footBrand,children:"ESPET Control Center"}),(0,a.jsx)("span",{className:e.footSep,children:"\xB7"}),(0,a.jsx)(he,{})]})]})}function be(){return(0,a.jsx)(q,{children:(0,a.jsx)(K,{children:(0,a.jsx)(oe,{children:(0,a.jsx)(Ne,{})})})})}var fe=s(D(),1);var h=s(g(),1),Ae={password:"Incorrect master password.",retry:"Too many attempts. Try again in one minute.",setup:"Set DASHBOARD_MASTER_PASSWORD in the backend environment, then restart ESPET."};function xe(){let[e,d]=(0,fe.useState)(!1),p=Ae[new URLSearchParams(location.search).get("error")??""];return(0,h.jsx)(q,{children:(0,h.jsx)("main",{className:"espet-login",children:(0,h.jsx)(P,{className:"espet-login-card",children:(0,h.jsxs)("form",{method:"post",action:"/login",onSubmit:()=>d(!0),children:[(0,h.jsx)("img",{src:"/static/brand/espet_logo.png",alt:"",width:"48",height:"48"}),(0,h.jsx)("h1",{children:"Sign in to ESPET"}),p&&(0,h.jsx)(Q,{type:"error",message:p,showIcon:!0}),(0,h.jsx)("label",{htmlFor:"master-password",children:"Master password"}),(0,h.jsx)(Z.Password,{id:"master-password",name:"password",autoComplete:"current-password",required:!0,size:"large"}),(0,h.jsx)(A,{type:"primary",htmlType:"submit",size:"large",loading:e,block:!0,children:"Sign in"})]})})})})}var Y=s(g(),1),ue=document.getElementById("root");ue&&(0,we.createRoot)(ue).render(location.pathname==="/login"?(0,Y.jsx)(xe,{}):(0,Y.jsx)(be,{}));
