import{a as F,b as w,c as y,d as k,e as C}from"./chunks/chunk-ZWOY4VE3.js";import{b as v,d as m}from"./chunks/chunk-KVCHSPXU.js";import{c as D,d as H}from"./chunks/chunk-UTAE4C6M.js";import{E as L,G as c,J as u,O as R,Q as z,Y,Z as G,a as P,c as te,g as B,p as M,u as T,y as I}from"./chunks/chunk-V4ZFXJNO.js";import{d as l}from"./chunks/chunk-NM6J3ND7.js";var X=l(te(),1);var i=l(P(),1);var g=l(c(),1);function O(){return(0,g.jsxs)("div",{className:"espet-bg","aria-hidden":"true",children:[(0,g.jsx)("div",{className:"espet-orb a"}),(0,g.jsx)("div",{className:"espet-orb b"}),(0,g.jsx)("div",{className:"espet-orb c"}),(0,g.jsx)("div",{className:"espet-orb d"})]})}var f=l(P(),1);var t=l(c(),1),V=[...F,{id:w.id,label:w.label,icon:w.icon},{id:y.id,label:y.label,icon:y.icon}],A=`
  background: rgba(255, 255, 255, 0.06);
  backdrop-filter: blur(20px) saturate(1.1);
  -webkit-backdrop-filter: blur(20px) saturate(1.1);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
`,j=u(({css:e})=>({spacer:e`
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
    ${A}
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
    ${A}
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
    ${A}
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
  `}));function _(){let e=v();return(0,t.jsx)(m.span,{className:"espet-logomark",whileHover:e?void 0:{scale:1.12,rotate:-4},whileTap:e?void 0:{scale:.92},transition:{type:"spring",stiffness:400,damping:12},children:(0,t.jsx)("img",{src:"/static/brand/espet_logo.jpg",alt:"ESPET logo",width:46,height:46})})}function ae(){let[e,s]=(0,f.useState)(!1);return(0,f.useEffect)(()=>{let a=()=>s(window.scrollY>28);return a(),window.addEventListener("scroll",a,{passive:!0}),()=>window.removeEventListener("scroll",a)},[]),e}function oe(){let[e,s]=(0,f.useState)(typeof window<"u"&&window.matchMedia("(max-width: 819px)").matches);return(0,f.useEffect)(()=>{let a=window.matchMedia("(max-width: 819px)"),d=()=>s(a.matches);return a.addEventListener("change",d),()=>a.removeEventListener("change",d)},[]),e}function re({active:e,onClick:s,children:a}){let{styles:d,cx:p}=j(),n=v();return(0,t.jsxs)(m.div,{className:p(d.link,e&&d.linkActive),onClick:s,whileHover:n?void 0:{scale:1.05,y:-1},whileTap:n?void 0:{scale:.94},transition:{type:"spring",stiffness:420,damping:24},children:[e&&(0,t.jsx)(m.span,{layoutId:"espet-nav-pill",className:d.activePill,transition:n?{duration:0}:{type:"spring",stiffness:380,damping:30}}),(0,t.jsx)("span",{className:d.linkLabel,children:a})]})}function W({current:e,onNavigate:s}){let{styles:a,cx:d}=j(),p=oe(),n=v(),x={scale:ae()&&!n?.97:1},b=o=>n?{duration:0}:{type:"spring",stiffness:260,damping:22,delay:o},N=V.map(o=>({id:o.id,label:o.label,icon:o.icon,active:e===o.id}));return p?(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:a.spacer}),(0,t.jsxs)(m.div,{className:a.mbar,initial:n?!1:{y:-80,opacity:0},animate:{y:0,opacity:1,...x},transition:b(0),style:{transformOrigin:"top center"},children:[(0,t.jsxs)("div",{className:a.brand,onClick:()=>s("overview"),children:[(0,t.jsx)(_,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:a.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:a.brandSub,children:k(e).title})]})]}),(0,t.jsx)(H,{})]}),(0,t.jsx)(m.nav,{className:a.dock,"aria-label":"Primary",initial:n?!1:{y:90,opacity:0},animate:{y:0,opacity:1},transition:b(.05),children:N.map(o=>(0,t.jsxs)(m.div,{className:d(a.dockBtn,o.active&&a.dockActive),onClick:()=>s(o.id),whileHover:n?void 0:{scale:1.06},whileTap:n?void 0:{scale:.86},transition:{type:"spring",stiffness:460,damping:22},children:[o.active&&(0,t.jsx)(m.span,{layoutId:"espet-dock-pill",className:a.dockPill,transition:n?{duration:0}:{type:"spring",stiffness:380,damping:28}}),(0,t.jsxs)("span",{className:a.dockLabel,children:[(0,t.jsx)(z,{name:o.icon,size:20}),(0,t.jsx)("span",{children:o.label})]})]},o.id))})]}):(0,t.jsxs)(t.Fragment,{children:[(0,t.jsx)("div",{className:a.spacer}),(0,t.jsxs)(m.div,{className:a.bar,initial:n?!1:{y:-90,opacity:0},animate:{y:0,opacity:1,...x},transition:b(0),children:[(0,t.jsxs)("div",{className:a.brand,onClick:()=>s("overview"),children:[(0,t.jsx)(_,{}),(0,t.jsxs)("div",{children:[(0,t.jsx)("div",{className:a.brandName,children:"ESPET"}),(0,t.jsx)("div",{className:a.brandSub,children:"Control Center"})]})]}),(0,t.jsx)("nav",{className:a.nav,"aria-label":"Primary",children:V.map(o=>(0,t.jsxs)(re,{active:e===o.id,onClick:()=>s(o.id),children:[(0,t.jsx)(z,{name:o.icon,size:17}),o.label]},o.id))})]})]})}var $=l(c(),1),h={accent:"#e5e5e5",blue:"#93c5fd",success:"#8fd9ae",warning:"#e6cf94",danger:"#eda7a7",successBg:"rgba(143, 217, 174, 0.10)",warningBg:"rgba(230, 207, 148, 0.10)",dangerBg:"rgba(237, 167, 167, 0.10)",successBorder:"rgba(143, 217, 174, 0.28)",warningBorder:"rgba(230, 207, 148, 0.28)",dangerBorder:"rgba(237, 167, 167, 0.28)",violet:"#a3a3a3",amber:"#d4d4d4",red:"#a3a3a3",bg:"#050505",elevated:"#101010",text:"#f5f5f5",textMuted:"#a3a3a3",textDim:"#737373",border:"rgba(255,255,255,0.08)",glass:"rgba(255,255,255,0.055)",glassStrong:"rgba(255,255,255,0.08)"},ie={algorithm:L.darkAlgorithm,token:{colorPrimary:h.accent,colorInfo:"#d4d4d4",colorSuccess:h.success,colorWarning:h.warning,colorError:h.danger,colorBgBase:h.bg,colorBgContainer:h.elevated,borderRadius:14,controlHeight:40,fontFamily:'Outfit, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',fontFamilyCode:"'JetBrains Mono', ui-monospace, monospace",fontSize:15},components:{Modal:{contentBg:"#0d0d0d",headerBg:"#0d0d0d"},Message:{contentBg:"#141414"},Card:{colorBgContainer:"rgba(255,255,255,0.055)"},Segmented:{itemSelectedBg:"rgba(147, 197, 253, 0.22)",itemSelectedColor:"#dbeafe"},Radio:{colorPrimary:"rgba(147, 197, 253, 0.5)",buttonSolidCheckedBg:"rgba(147, 197, 253, 0.22)",buttonSolidCheckedColor:"#dbeafe",buttonSolidCheckedBorderColor:"rgba(147, 197, 253, 0.35)"},Button:{paddingInline:18,paddingInlineSM:12,paddingInlineLG:26,controlHeight:40,controlHeightSM:30,fontWeight:500}}};function U({children:e}){return(0,$.jsx)(R,{appearance:"dark",themeMode:"dark",theme:ie,children:e})}var r=l(c(),1),J={overview:(0,i.lazy)(()=>import("./chunks/Home-MKT7P55V.js").then(e=>({default:e.HomeView}))),cloud:(0,i.lazy)(()=>import("./chunks/Cloud-YMXC55Z3.js").then(e=>({default:e.CloudView}))),chat:(0,i.lazy)(()=>import("./chunks/Chat-TA6G7LXT.js").then(e=>({default:e.ChatView}))),camera:(0,i.lazy)(()=>import("./chunks/Camera-NS25CINR.js").then(e=>({default:e.CameraView}))),assistant:(0,i.lazy)(()=>import("./chunks/AssistantPage-TBQOX23P.js").then(e=>({default:e.AssistantPage}))),system:(0,i.lazy)(()=>import("./chunks/SystemPage-XGSIOMHQ.js").then(e=>({default:e.SystemPage})))},ne=u(({css:e})=>({shell:e`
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
  `,footCredit:e`
    color: #737373;
  `}));function q(){return C(location.hash.replace(/^#/,"")||"overview")}function se(){let{styles:e}=ne(),{anyDirty:s,clearAllDirty:a,confirm:d}=Y(),[p,n]=(0,i.useState)(q),S=(0,i.useRef)(s);S.current=s,(0,i.useEffect)(()=>{location.hash||location.replace("#overview");let o=()=>n(q());return window.addEventListener("hashchange",o),()=>window.removeEventListener("hashchange",o)},[]);let x=o=>{let E=C(o);E.view===p.view&&E.section===p.section||(S.current?d({title:"Unsaved changes",message:"You have unsaved edits on this page. Leave anyway?",okLabel:"Discard & leave",danger:!0}).then(ee=>{ee&&(a(),location.hash=o)}):location.hash=o)},b=k(p.view),N=J[p.view]??J.overview;return(0,r.jsxs)("div",{className:e.shell,children:[(0,r.jsx)(O,{}),(0,r.jsx)(W,{current:p.view,onNavigate:x}),(0,r.jsxs)("main",{className:e.content,id:"view-root",children:[p.view!=="chat"&&(0,r.jsxs)("header",{className:e.head,children:[(0,r.jsx)("h1",{children:b.title}),(0,r.jsx)("p",{children:b.subtitle})]}),(0,r.jsx)(i.Suspense,{fallback:(0,r.jsx)(M,{style:{background:"rgba(255,255,255,0.05)",border:"1px solid rgba(255,255,255,0.1)"},children:(0,r.jsx)(T,{justify:"center",style:{padding:48},children:(0,r.jsx)(I,{tip:"Loading\u2026",size:"large"})})}),children:(0,r.jsx)(N,{section:p.section})})]}),(0,r.jsxs)("footer",{className:e.footer,children:[(0,r.jsx)("span",{className:e.footBrand,children:"ESPET Control Center"}),(0,r.jsx)("span",{className:e.footSep,children:"\xB7"}),(0,r.jsx)("span",{className:e.footCredit,children:"powered by ESPET"})]}),(0,r.jsx)(D,{})]})}function K(){return(0,r.jsx)(U,{children:(0,r.jsx)(B,{children:(0,r.jsx)(G,{children:(0,r.jsx)(se,{})})})})}var Z=l(c(),1),Q=document.getElementById("root");Q&&(0,X.createRoot)(Q).render((0,Z.jsx)(K,{}));
