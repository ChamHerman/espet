import{a as V,b as S,c as N,d as C,e as E}from"./chunks/chunk-LN542BYH.js";import{b as k,d as g}from"./chunks/chunk-W5VASN3G.js";import{a as z}from"./chunks/chunk-2WHQSOKU.js";import{$ as q,A as j,G,J as c,M as y,R as _,T as M,_ as W,a as T,c as le,f as D,g as O,l as w,p as v,v as H,y as Y}from"./chunks/chunk-AQYZIXUY.js";import{d as n}from"./chunks/chunk-NM6J3ND7.js";var ne=n(le(),1);var p=n(T(),1);var f=n(c(),1);function U(){return(0,f.jsxs)("div",{className:"espet-bg","aria-hidden":"true",children:[(0,f.jsx)("div",{className:"espet-orb a"}),(0,f.jsx)("div",{className:"espet-orb b"}),(0,f.jsx)("div",{className:"espet-orb c"}),(0,f.jsx)("div",{className:"espet-orb d"})]})}var A=n(T(),1);var t=n(c(),1),$=[...V,{id:S.id,label:S.label,icon:S.icon},{id:N.id,label:N.label,icon:N.icon}],I=`
  background: rgba(255, 255, 255, 0.06);
  backdrop-filter: blur(20px) saturate(1.1);
  -webkit-backdrop-filter: blur(20px) saturate(1.1);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
`,K=y(({css:e})=>({spacer:e`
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
    ${I}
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
    ${I}
  `,dock:e`
    position: fixed;
    bottom: 14px;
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
    ${I}
    background: rgba(255, 255, 255, 0.08);
  `,homeDock:e`
    bottom: calc(14px + env(safe-area-inset-bottom, 0px));
    @media (max-width: 360px) {
      & > div {
        min-width: 43px;
        padding-inline: 4px;
      }
    }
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
  `}));function J(){let e=k();return(0,t.jsx)(g.span,{className:"espet-logomark",whileHover:e?void 0:{scale:1.12,rotate:-4},whileTap:e?void 0:{scale:.92},transition:{type:"spring",stiffness:400,damping:12},children:(0,t.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"ESPET logo",width:46,height:46})})}function pe(){let[e,d]=(0,A.useState)(!1);return(0,A.useEffect)(()=>{let s=()=>d(window.scrollY>28);return s(),window.addEventListener("scroll",s,{passive:!0}),()=>window.removeEventListener("scroll",s)},[]),e}function de({active:e,onClick:d,label:s,icon:i}){let{styles:r,cx:x}=K(),l=k();return(0,t.jsxs)(g.button,{type:"button",className:x(r.link,e&&r.linkActive),onClick:d,"aria-current":e?"page":void 0,"aria-label":s,title:s,whileHover:l?void 0:{scale:1.05,y:-1},whileTap:l?void 0:{scale:.94},transition:{type:"spring",stiffness:420,damping:24},children:[e&&(0,t.jsx)(g.span,{layoutId:"espet-nav-pill",className:r.activePill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:30}}),(0,t.jsxs)("span",{className:r.linkLabel,children:[(0,t.jsx)(M,{name:i,size:17}),(0,t.jsx)("span",{className:r.linkText,children:s})]})]})}function Q({current:e,onNavigate:d,mobileAction:s}){let{styles:i,cx:r}=K(),x=z(),l=k(),u={scale:pe()&&!l?.97:1},b=a=>l?{duration:0}:{type:"spring",stiffness:260,damping:22,delay:a},B=$.map(a=>({id:a.id,label:a.label,icon:a.icon,active:e===a.id}));return x?(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:i.spacer}),(0,t.jsxs)(g.div,{className:i.mbar,initial:l?!1:{y:-80,opacity:0},animate:{y:0,opacity:1,...u},transition:b(0),style:{transformOrigin:"top center"},children:[(0,t.jsxs)("div",{className:i.brand,onClick:()=>d("overview"),children:[(0,t.jsx)(J,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:i.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:i.brandSub,children:C(e).title})]})]}),s]}),(0,t.jsx)(g.nav,{className:r(i.dock,s&&i.homeDock),"aria-label":"Primary",initial:l?!1:{y:90,opacity:0},animate:{y:0,opacity:1},transition:b(.05),children:B.map(a=>(0,t.jsxs)(g.div,{className:r(i.dockBtn,a.active&&i.dockActive),onClick:()=>d(a.id),whileHover:l?void 0:{scale:1.06},whileTap:l?void 0:{scale:.86},transition:{type:"spring",stiffness:460,damping:22},children:[a.active&&(0,t.jsx)(g.span,{layoutId:"espet-dock-pill",className:i.dockPill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:28}}),(0,t.jsxs)("span",{className:i.dockLabel,children:[(0,t.jsx)(M,{name:a.icon,size:20}),(0,t.jsx)("span",{children:a.label})]})]},a.id))})]}):(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:i.spacer}),(0,t.jsxs)(g.div,{className:i.bar,initial:l?!1:{y:-90,opacity:0},animate:{y:0,opacity:1,...u},transition:b(0),children:[(0,t.jsxs)("div",{className:i.brand,onClick:()=>d("overview"),children:[(0,t.jsx)(J,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:i.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:i.brandSub,children:"Control Center"})]})]}),(0,t.jsx)("nav",{className:i.nav,"aria-label":"Primary",children:$.map(a=>(0,t.jsx)(de,{active:e===a.id,onClick:()=>d(a.id),label:a.label,icon:a.icon},a.id))})]})]})}var X=n(c(),1),h={accent:"#e5e5e5",blue:"#93c5fd",success:"#8fd9ae",warning:"#e6cf94",danger:"#eda7a7",successBg:"rgba(143, 217, 174, 0.10)",warningBg:"rgba(230, 207, 148, 0.10)",dangerBg:"rgba(237, 167, 167, 0.10)",successBorder:"rgba(143, 217, 174, 0.28)",warningBorder:"rgba(230, 207, 148, 0.28)",dangerBorder:"rgba(237, 167, 167, 0.28)",violet:"#a3a3a3",amber:"#d4d4d4",red:"#a3a3a3",bg:"#050505",elevated:"#101010",text:"#f5f5f5",textMuted:"#a3a3a3",textDim:"#737373",border:"rgba(255,255,255,0.08)",glass:"rgba(255,255,255,0.055)",glassStrong:"rgba(255,255,255,0.08)"},ce={algorithm:G.darkAlgorithm,token:{colorPrimary:h.accent,colorInfo:"#d4d4d4",colorSuccess:h.success,colorWarning:h.warning,colorError:h.danger,colorBgBase:h.bg,colorBgContainer:h.elevated,borderRadius:14,controlHeight:40,fontFamily:'Outfit, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',fontFamilyCode:"'JetBrains Mono', ui-monospace, monospace",fontSize:15},components:{Modal:{contentBg:"#0d0d0d",headerBg:"#0d0d0d"},Message:{contentBg:"#141414"},Card:{colorBgContainer:"rgba(255,255,255,0.055)"},Segmented:{itemSelectedBg:"rgba(147, 197, 253, 0.22)",itemSelectedColor:"#dbeafe"},Radio:{colorPrimary:"rgba(147, 197, 253, 0.5)",buttonSolidCheckedBg:"rgba(147, 197, 253, 0.22)",buttonSolidCheckedColor:"#dbeafe",buttonSolidCheckedBorderColor:"rgba(147, 197, 253, 0.35)"},Button:{paddingInline:18,paddingInlineSM:12,paddingInlineLG:26,controlHeight:40,controlHeightSM:30,fontWeight:500}}};function P({children:e}){return(0,X.jsx)(_,{appearance:"dark",themeMode:"dark",theme:ce,children:e})}var o=n(c(),1),Z={overview:(0,p.lazy)(()=>import("./chunks/Home-TSCY7POE.js").then(e=>({default:e.HomeView}))),cloud:(0,p.lazy)(()=>import("./chunks/Cloud-DUQIR5UA.js").then(e=>({default:e.CloudView}))),chat:(0,p.lazy)(()=>import("./chunks/Chat-HB5WJ25J.js").then(e=>({default:e.ChatView}))),camera:(0,p.lazy)(()=>import("./chunks/Camera-T4BPC6IP.js").then(e=>({default:e.CameraView}))),assistant:(0,p.lazy)(()=>import("./chunks/AssistantPage-LOHVPGMI.js").then(e=>({default:e.AssistantPage}))),system:(0,p.lazy)(()=>import("./chunks/SystemPage-JZQAVGJL.js").then(e=>({default:e.SystemPage})))},me=y(({css:e})=>({shell:e`
    position: relative;
    z-index: 1;
    min-height: 100dvh;
    display: flex;
    flex-direction: column;
  `,content:e`
    flex: 1 1 auto;
    width: 100%;
    max-width: 1080px;
    margin: 0 auto;
    padding: 22px 22px 90px;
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
  `}));function ee(){return E(location.hash.replace(/^#/,"")||"overview")}function te(){return(0,o.jsx)("form",{action:"/logout",method:"post",children:(0,o.jsx)(w,{type:"text",size:"small",htmlType:"submit",children:"Sign out"})})}function ge(){let{styles:e}=me(),{anyDirty:d,clearAllDirty:s,confirm:i}=W(),[r,x]=(0,p.useState)(ee),l=(0,p.useRef)(d);l.current=d,(0,p.useEffect)(()=>{location.hash||location.replace("#overview");let a=()=>x(ee());return window.addEventListener("hashchange",a),()=>window.removeEventListener("hashchange",a)},[]);let L=a=>{let F=E(a);F.view===r.view&&F.section===r.section||(l.current?i({title:"Unsaved changes",message:"You have unsaved edits on this page. Leave anyway?",okLabel:"Discard & leave",danger:!0}).then(se=>{se&&(s(),location.hash=a)}):location.hash=a)},u=C(r.view),b=z()&&r.view==="overview",B=Z[r.view]??Z.overview;return(0,o.jsxs)("div",{className:e.shell,children:[(0,o.jsx)(U,{}),(0,o.jsx)(Q,{current:r.view,onNavigate:L,mobileAction:b?(0,o.jsx)(te,{}):void 0}),(0,o.jsxs)("main",{className:e.content,id:"view-root",style:b?{paddingBottom:"calc(96px + env(safe-area-inset-bottom, 0px))"}:void 0,children:[r.view!=="chat"&&(0,o.jsxs)("header",{className:e.head,children:[(0,o.jsx)("h1",{children:u.title}),(0,o.jsx)("p",{children:u.subtitle})]}),(0,o.jsx)(p.Suspense,{fallback:(0,o.jsx)(v,{style:{background:"rgba(255,255,255,0.05)",border:"1px solid rgba(255,255,255,0.1)"},children:(0,o.jsx)(H,{justify:"center",style:{padding:48},children:(0,o.jsx)(j,{tip:"Loading\u2026",size:"large"})})}),children:(0,o.jsx)(B,{section:r.section})})]}),!b&&(0,o.jsxs)("footer",{className:e.footer,children:[(0,o.jsx)("span",{className:e.footBrand,children:"ESPET Control Center"}),(0,o.jsx)("span",{className:e.footSep,children:"\xB7"}),(0,o.jsx)(te,{})]})]})}function ae(){return(0,o.jsx)(P,{children:(0,o.jsx)(O,{children:(0,o.jsx)(q,{children:(0,o.jsx)(ge,{})})})})}var oe=n(T(),1);var m=n(c(),1),be={password:"Incorrect master password.",retry:"Too many attempts. Try again in one minute.",setup:"Set DASHBOARD_MASTER_PASSWORD in the backend environment, then restart ESPET."};function ie(){let[e,d]=(0,oe.useState)(!1),s=be[new URLSearchParams(location.search).get("error")??""];return(0,m.jsx)(P,{children:(0,m.jsx)("main",{className:"espet-login",children:(0,m.jsx)(v,{className:"espet-login-card",children:(0,m.jsxs)("form",{method:"post",action:"/login",onSubmit:()=>d(!0),children:[(0,m.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"",width:"48",height:"48"}),(0,m.jsx)("h1",{children:"Sign in to ESPET"}),s&&(0,m.jsx)(D,{type:"error",message:s,showIcon:!0}),(0,m.jsx)("label",{htmlFor:"master-password",children:"Master password"}),(0,m.jsx)(Y.Password,{id:"master-password",name:"password",autoComplete:"current-password",required:!0,size:"large"}),(0,m.jsx)(w,{type:"primary",htmlType:"submit",size:"large",loading:e,block:!0,children:"Sign in"})]})})})})}var R=n(c(),1),re=document.getElementById("root");re&&(0,ne.createRoot)(re).render(location.pathname==="/login"?(0,R.jsx)(ie,{}):(0,R.jsx)(ae,{}));
