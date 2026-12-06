import{J as i,M as s,da as p}from"./chunk-3FCYV7WD.js";import{d as n}from"./chunk-NM6J3ND7.js";var r=n(i(),1),b=s(({css:e})=>({chip:e`
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 15px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 500;
    color: #d4d4d4;
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.12);
    backdrop-filter: blur(14px) saturate(1.1);
    -webkit-backdrop-filter: blur(14px) saturate(1.1);
    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.45);
    white-space: nowrap;
    transition: border-color 0.2s ease, color 0.2s ease;
  `,neutral:e`
    color: #d4d4d4;
  `,success:e`
    color: #8fd9ae;
    background: rgba(143, 217, 174, 0.1);
    border-color: rgba(143, 217, 174, 0.28);
  `,warning:e`
    color: #e6cf94;
    background: rgba(230, 207, 148, 0.1);
    border-color: rgba(230, 207, 148, 0.28);
  `,danger:e`
    color: #eda7a7;
    background: rgba(237, 167, 167, 0.1);
    border-color: rgba(237, 167, 167, 0.28);
  `,dot:e`
    display: inline-block;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex: none;
  `,pulse:e`
    @keyframes espet-chip-pulse {
      0%,
      100% {
        opacity: 1;
      }
      50% {
        opacity: 0.3;
      }
    }
    animation: espet-chip-pulse 1.6s ease-in-out infinite;
  `})),f={neutral:"#a3a3a3",success:"#8fd9ae",warning:"#e6cf94",danger:"#eda7a7"};function x({tone:e="neutral",dot:o=!0,dotColor:d,pulse:l,title:c,className:u,children:g}){let{styles:t,cx:a}=b();return(0,r.jsxs)("span",{title:c,className:a(t.chip,t[e],u),children:[o&&(0,r.jsx)("span",{className:a(t.dot,l&&t.pulse),style:{background:d??f[e]}}),g]})}function m({section:e}){let{dirty:o}=p();return o[e]?(0,r.jsx)(x,{tone:"warning",pulse:!0,title:"Edits not saved to the device yet",children:"Unsaved Changes"}):null}export{x as a,m as b};
