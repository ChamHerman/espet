import{a as _,b as S,c as N,d as C,e as E}from"./chunks/chunk-ZWOY4VE3.js";import{b as k,d as g}from"./chunks/chunk-NUGA54Q6.js";import{c as j,d as U}from"./chunks/chunk-4MCEQQPS.js";import{E as G,G as d,J as y,O as H,Q as T,Z as V,_ as W,a as B,c as se,f as L,g as F,l as v,p as w,u as D,x as O,y as Y}from"./chunks/chunk-QNITXBEW.js";import{d as i}from"./chunks/chunk-NM6J3ND7.js";var ie=i(se(),1);var s=i(B(),1);var b=i(d(),1);function $(){return(0,b.jsxs)("div",{className:"espet-bg","aria-hidden":"true",children:[(0,b.jsx)("div",{className:"espet-orb a"}),(0,b.jsx)("div",{className:"espet-orb b"}),(0,b.jsx)("div",{className:"espet-orb c"}),(0,b.jsx)("div",{className:"espet-orb d"})]})}var h=i(B(),1);var t=i(d(),1),q=[..._,{id:S.id,label:S.label,icon:S.icon},{id:N.id,label:N.label,icon:N.icon}],M=`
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
    padding: 0 20px;
    border-radius: 20px;
    transform-origin: top center;
    ${M}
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
    transition: color 0.15s ease;
    &:hover {
      color: #e5e5e5;
    }
  `,linkActive:e`
    color: #ffffff;
  `,linkLabel:e`
    position: relative;
    z-index: 1;
    display: inline-flex;
    align-items: center;
    gap: 8px;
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
    ${M}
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
    ${M}
    background: rgba(255, 255, 255, 0.08);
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
  `}));function J(){let e=k();return(0,t.jsx)(g.span,{className:"espet-logomark",whileHover:e?void 0:{scale:1.12,rotate:-4},whileTap:e?void 0:{scale:.92},transition:{type:"spring",stiffness:400,damping:12},children:(0,t.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"ESPET logo",width:46,height:46})})}function le(){let[e,n]=(0,h.useState)(!1);return(0,h.useEffect)(()=>{let a=()=>n(window.scrollY>28);return a(),window.addEventListener("scroll",a,{passive:!0}),()=>window.removeEventListener("scroll",a)},[]),e}function de(){let[e,n]=(0,h.useState)(typeof window<"u"&&window.matchMedia("(max-width: 819px)").matches);return(0,h.useEffect)(()=>{let a=window.matchMedia("(max-width: 819px)"),c=()=>n(a.matches);return a.addEventListener("change",c),()=>a.removeEventListener("change",c)},[]),e}function pe({active:e,onClick:n,children:a}){let{styles:c,cx:m}=K(),l=k();return(0,t.jsxs)(g.div,{className:m(c.link,e&&c.linkActive),onClick:n,whileHover:l?void 0:{scale:1.05,y:-1},whileTap:l?void 0:{scale:.94},transition:{type:"spring",stiffness:420,damping:24},children:[e&&(0,t.jsx)(g.span,{layoutId:"espet-nav-pill",className:c.activePill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:30}}),(0,t.jsx)("span",{className:c.linkLabel,children:a})]})}function Q({current:e,onNavigate:n}){let{styles:a,cx:c}=K(),m=de(),l=k(),x={scale:le()&&!l?.97:1},f=o=>l?{duration:0}:{type:"spring",stiffness:260,damping:22,delay:o},P=q.map(o=>({id:o.id,label:o.label,icon:o.icon,active:e===o.id}));return m?(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:a.spacer}),(0,t.jsxs)(g.div,{className:a.mbar,initial:l?!1:{y:-80,opacity:0},animate:{y:0,opacity:1,...x},transition:f(0),style:{transformOrigin:"top center"},children:[(0,t.jsxs)("div",{className:a.brand,onClick:()=>n("overview"),children:[(0,t.jsx)(J,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:a.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:a.brandSub,children:C(e).title})]})]}),(0,t.jsx)(U,{})]}),(0,t.jsx)(g.nav,{className:a.dock,"aria-label":"Primary",initial:l?!1:{y:90,opacity:0},animate:{y:0,opacity:1},transition:f(.05),children:P.map(o=>(0,t.jsxs)(g.div,{className:c(a.dockBtn,o.active&&a.dockActive),onClick:()=>n(o.id),whileHover:l?void 0:{scale:1.06},whileTap:l?void 0:{scale:.86},transition:{type:"spring",stiffness:460,damping:22},children:[o.active&&(0,t.jsx)(g.span,{layoutId:"espet-dock-pill",className:a.dockPill,transition:l?{duration:0}:{type:"spring",stiffness:380,damping:28}}),(0,t.jsxs)("span",{className:a.dockLabel,children:[(0,t.jsx)(T,{name:o.icon,size:20}),(0,t.jsx)("span",{children:o.label})]})]},o.id))})]}):(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:a.spacer}),(0,t.jsxs)(g.div,{className:a.bar,initial:l?!1:{y:-90,opacity:0},animate:{y:0,opacity:1,...x},transition:f(0),children:[(0,t.jsxs)("div",{className:a.brand,onClick:()=>n("overview"),children:[(0,t.jsx)(J,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:a.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:a.brandSub,children:"Control Center"})]})]}),(0,t.jsx)("nav",{className:a.nav,"aria-label":"Primary",children:q.map(o=>(0,t.jsxs)(pe,{active:e===o.id,onClick:()=>n(o.id),children:[(0,t.jsx)(T,{name:o.icon,size:17}),o.label]},o.id))})]})]})}var X=i(d(),1),u={accent:"#e5e5e5",blue:"#93c5fd",success:"#8fd9ae",warning:"#e6cf94",danger:"#eda7a7",successBg:"rgba(143, 217, 174, 0.10)",warningBg:"rgba(230, 207, 148, 0.10)",dangerBg:"rgba(237, 167, 167, 0.10)",successBorder:"rgba(143, 217, 174, 0.28)",warningBorder:"rgba(230, 207, 148, 0.28)",dangerBorder:"rgba(237, 167, 167, 0.28)",violet:"#a3a3a3",amber:"#d4d4d4",red:"#a3a3a3",bg:"#050505",elevated:"#101010",text:"#f5f5f5",textMuted:"#a3a3a3",textDim:"#737373",border:"rgba(255,255,255,0.08)",glass:"rgba(255,255,255,0.055)",glassStrong:"rgba(255,255,255,0.08)"},ce={algorithm:G.darkAlgorithm,token:{colorPrimary:u.accent,colorInfo:"#d4d4d4",colorSuccess:u.success,colorWarning:u.warning,colorError:u.danger,colorBgBase:u.bg,colorBgContainer:u.elevated,borderRadius:14,controlHeight:40,fontFamily:'Outfit, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',fontFamilyCode:"'JetBrains Mono', ui-monospace, monospace",fontSize:15},components:{Modal:{contentBg:"#0d0d0d",headerBg:"#0d0d0d"},Message:{contentBg:"#141414"},Card:{colorBgContainer:"rgba(255,255,255,0.055)"},Segmented:{itemSelectedBg:"rgba(147, 197, 253, 0.22)",itemSelectedColor:"#dbeafe"},Radio:{colorPrimary:"rgba(147, 197, 253, 0.5)",buttonSolidCheckedBg:"rgba(147, 197, 253, 0.22)",buttonSolidCheckedColor:"#dbeafe",buttonSolidCheckedBorderColor:"rgba(147, 197, 253, 0.35)"},Button:{paddingInline:18,paddingInlineSM:12,paddingInlineLG:26,controlHeight:40,controlHeightSM:30,fontWeight:500}}};function A({children:e}){return(0,X.jsx)(H,{appearance:"dark",themeMode:"dark",theme:ce,children:e})}var r=i(d(),1),Z={overview:(0,s.lazy)(()=>import("./chunks/Home-L2ULA3SX.js").then(e=>({default:e.HomeView}))),cloud:(0,s.lazy)(()=>import("./chunks/Cloud-2RLIJTAE.js").then(e=>({default:e.CloudView}))),chat:(0,s.lazy)(()=>import("./chunks/Chat-FWOWBIO4.js").then(e=>({default:e.ChatView}))),camera:(0,s.lazy)(()=>import("./chunks/Camera-QGVV2KYD.js").then(e=>({default:e.CameraView}))),assistant:(0,s.lazy)(()=>import("./chunks/AssistantPage-YSGRQNNC.js").then(e=>({default:e.AssistantPage}))),system:(0,s.lazy)(()=>import("./chunks/SystemPage-OSRVFHRP.js").then(e=>({default:e.SystemPage})))},me=y(({css:e})=>({shell:e`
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
  `}));function ee(){return E(location.hash.replace(/^#/,"")||"overview")}function ge(){let{styles:e}=me(),{anyDirty:n,clearAllDirty:a,confirm:c}=V(),[m,l]=(0,s.useState)(ee),z=(0,s.useRef)(n);z.current=n,(0,s.useEffect)(()=>{location.hash||location.replace("#overview");let o=()=>l(ee());return window.addEventListener("hashchange",o),()=>window.removeEventListener("hashchange",o)},[]);let x=o=>{let I=E(o);I.view===m.view&&I.section===m.section||(z.current?c({title:"Unsaved changes",message:"You have unsaved edits on this page. Leave anyway?",okLabel:"Discard & leave",danger:!0}).then(ne=>{ne&&(a(),location.hash=o)}):location.hash=o)},f=C(m.view),P=Z[m.view]??Z.overview;return(0,r.jsxs)("div",{className:e.shell,children:[(0,r.jsx)($,{}),(0,r.jsx)(Q,{current:m.view,onNavigate:x}),(0,r.jsxs)("main",{className:e.content,id:"view-root",children:[m.view!=="chat"&&(0,r.jsxs)("header",{className:e.head,children:[(0,r.jsx)("h1",{children:f.title}),(0,r.jsx)("p",{children:f.subtitle})]}),(0,r.jsx)(s.Suspense,{fallback:(0,r.jsx)(w,{style:{background:"rgba(255,255,255,0.05)",border:"1px solid rgba(255,255,255,0.1)"},children:(0,r.jsx)(D,{justify:"center",style:{padding:48},children:(0,r.jsx)(Y,{tip:"Loading\u2026",size:"large"})})}),children:(0,r.jsx)(P,{section:m.section})})]}),(0,r.jsxs)("footer",{className:e.footer,children:[(0,r.jsx)("span",{className:e.footBrand,children:"ESPET Control Center"}),(0,r.jsx)("span",{className:e.footSep,children:"\xB7"}),(0,r.jsx)("form",{action:"/logout",method:"post",children:(0,r.jsx)(v,{type:"text",size:"small",htmlType:"submit",children:"Sign out"})})]}),(0,r.jsx)(j,{})]})}function te(){return(0,r.jsx)(A,{children:(0,r.jsx)(F,{children:(0,r.jsx)(W,{children:(0,r.jsx)(ge,{})})})})}var ae=i(B(),1);var p=i(d(),1),be={password:"Incorrect master password.",retry:"Too many attempts. Try again in one minute.",setup:"Set DASHBOARD_MASTER_PASSWORD in the backend environment, then restart ESPET."};function oe(){let[e,n]=(0,ae.useState)(!1),a=be[new URLSearchParams(location.search).get("error")??""];return(0,p.jsx)(A,{children:(0,p.jsx)("main",{className:"espet-login",children:(0,p.jsx)(w,{className:"espet-login-card",children:(0,p.jsxs)("form",{method:"post",action:"/login",onSubmit:()=>n(!0),children:[(0,p.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"",width:"48",height:"48"}),(0,p.jsx)("h1",{children:"Sign in to ESPET"}),a&&(0,p.jsx)(L,{type:"error",message:a,showIcon:!0}),(0,p.jsx)("label",{htmlFor:"master-password",children:"Master password"}),(0,p.jsx)(O.Password,{id:"master-password",name:"password",autoComplete:"current-password",required:!0,size:"large"}),(0,p.jsx)(v,{type:"primary",htmlType:"submit",size:"large",loading:e,block:!0,children:"Sign in"})]})})})})}var R=i(d(),1),re=document.getElementById("root");re&&(0,ie.createRoot)(re).render(location.pathname==="/login"?(0,R.jsx)(oe,{}):(0,R.jsx)(te,{}));
