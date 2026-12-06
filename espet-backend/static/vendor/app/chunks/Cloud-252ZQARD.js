import{a as q}from"./chunk-JSJ2CQ3L.js";import{J as K,M as J,T as V,U as h,V as w,W,Y as d,Z as m,a as de,da as j,i as U,l as g,r as F,y as u}from"./chunk-3FCYV7WD.js";import{d as L}from"./chunk-NM6J3ND7.js";var o=L(de(),1);var e=L(K(),1),i={status:"Current runtime state of the gateway background worker and device WebSocket links.",telegram:"The server long-polls Telegram on this token and relays messages over WebSocket to the bound ESP32. The device never creates Telegram HTTPS sockets.",enabled:"When off, the backend does not poll Telegram.",token:"From @BotFather. Saved on server \u2014 never transmitted to ESP32 firmware.",relay:"The ESP32 agent builds chat completion prompts; the backend injects the API key and forwards them to the provider. The device never holds the LLM key.",url:"OpenAI-compatible endpoint (OpenAI, DeepSeek, OpenRouter, Ollama, LM Studio, vLLM).",key:"Stored safely on this server. Never shared with the microcontroller.",model:"If left empty, the model requested by the device firmware is preserved.",bindings:"Incoming Telegram messages from a chat ID are forwarded only to the matching ESP32 device ID. Auto-binds on the first message if exactly one device is online.",hybrid:"Hybrid Mode keeps secrets and heavy network polling on the backend, while the ESP32 focuses on real-time voice, hardware control, and local sensors over the lightweight WebSocket protocol."},Q=J(({css:t})=>({stack:t`
    display: flex;
    flex-direction: column;
    gap: 20px;
  `,statusGrid:t`
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin-bottom: 8px;
    @media (max-width: 819px) {
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
    }
  `,statusBox:t`
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    padding: 14px 16px;
  `,statusLabel:t`
    font-size: 11px;
    color: #737373;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    font-weight: 500;
  `,statusVal:t`
    font-size: 14px;
    font-weight: 500;
    margin-top: 6px;
    display: flex;
    align-items: center;
    gap: 8px;
    @media (max-width: 819px) {
      & > span {
        min-width: 0;
        white-space: normal;
        overflow-wrap: anywhere;
      }
    }
  `,formGroup:t`
    margin-bottom: 16px;
    &:last-child {
      margin-bottom: 0;
    }
  `,fieldLabel:t`
    display: block;
    font-size: 13px;
    font-weight: 500;
    margin-bottom: 6px;
    color: #f5f5f5;
  `,fieldHead:t`
    @media (max-width: 819px) {
      display: flex;
      align-items: center;
      gap: 4px;
      margin-bottom: 6px;

      & > label {
        margin-bottom: 0;
      }
    }
  `,helpButton:t`
    && {
      flex: none;
      width: 32px;
      height: 32px;
    }
  `,fieldHint:t`
    font-size: 12px;
    color: #737373;
    margin-top: 5px;
  `,toggleBox:t`
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 18px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    margin-bottom: 18px;
    gap: 16px;
    @media (max-width: 819px) {
      flex-wrap: wrap;
      & > .ant-segmented {
        flex: none;
      }
    }
  `,btnRow:t`
    display: flex;
    gap: 10px;
    align-items: center;
    justify-content: flex-end;
    margin-top: 18px;
  `,actions:t`
    && {
      margin-top: 10px;
    }
    @media (max-width: 819px) {
      flex-wrap: nowrap;
      gap: 6px;
      & > .ant-btn:not(.ant-btn-text) {
        padding-inline: 10px;
        font-size: 13px;
      }
    }
  `,saveButton:t`
    @media (min-width: 820px) {
      && {
        padding-inline: 26px;
      }
    }
  `,table:t`
    width: 100%;
    border-collapse: collapse;
    margin-top: 12px;
    font-size: 13px;
    th,
    td {
      text-align: left;
      padding: 10px 12px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }
    th {
      color: #737373;
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      font-weight: 600;
    }
    th:last-child {
      width: 80px;
    }
    @media (max-width: 819px) {
      table-layout: fixed;
      overflow-wrap: anywhere;
      th,
      td {
        padding-inline: 6px;
      }
      th:last-child {
        width: 72px;
      }
    }
  `,unbindBtn:t`
    color: #eda7a7;
    background: none;
    border: none;
    padding: 4px 8px;
    cursor: pointer;
    font-size: 12px;
    font-family: inherit;
    transition: opacity 0.15s;
    &:hover {
      text-decoration: underline;
      opacity: 0.85;
    }
  `,bindForm:t`
    display: grid;
    grid-template-columns: 1fr 1fr auto;
    gap: 10px;
    margin-top: 14px;
    @media (max-width: 819px) {
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
    }
    @media (max-width: 640px) {
      grid-template-columns: 1fr;
    }
  `}));function c({label:t,text:N}){let{styles:l}=Q();return(0,e.jsx)(U,{title:N,trigger:["hover","focus"],children:(0,e.jsx)(g,{type:"text",size:"small",className:l.helpButton,"aria-label":`About ${t}`,icon:(0,e.jsx)(d,{name:"info",size:14})})})}function xe(){let{styles:t,cx:N}=Q(),l=V(),r=W(),{toast:n}=j(),[ce,X]=(0,o.useState)(!0),[Y,C]=(0,o.useState)(!1),[Z,_]=(0,o.useState)(!1),[ee,I]=(0,o.useState)(!1),[P,z]=(0,o.useState)(!1),[k,D]=(0,o.useState)(""),[T,H]=(0,o.useState)("https://api.openai.com/v1"),[S,R]=(0,o.useState)(""),[B,A]=(0,o.useState)(""),[b,te]=(0,o.useState)(!1),[y,ae]=(0,o.useState)([]),[E,le]=(0,o.useState)({}),[M,O]=(0,o.useState)(""),[G,$]=(0,o.useState)(""),v=(0,o.useCallback)(async()=>{try{let a=await m("/api/cloud/gateway-config");z(!!a.cloud_gateway_enabled),D(a.telegram_bot_token||""),H(a.llm_base_url||"https://api.openai.com/v1"),R(a.llm_api_key||""),A(a.llm_model||""),te(!!a.poller_running);let s=await m("/api/cloud/devices");ae(s.connected||[]);let f=await m("/api/cloud/bindings");le(f.bindings||{})}catch(a){n("Failed to load cloud gateway: "+a.message,"error")}finally{X(!1)}},[n]);(0,o.useEffect)(()=>{v()},[v]);let ie=async()=>{let a=k.trim();if(!a){n("Enter a bot token first","error");return}_(!0);try{let s=await m("/api/cloud/test-telegram",{method:"POST",body:JSON.stringify({token:a})});s.ok&&s.bot?n(`Token valid! Bot: @${s.bot.username} (${s.bot.first_name})`,"success"):n("Telegram check failed: "+(s.error||"unknown error"),"error")}catch(s){n("Telegram test failed: "+s.message,"error")}finally{_(!1)}},oe=async()=>{let a=S.trim(),s=T.trim(),f=B.trim();if(!a||!s){n("Enter API key and Base URL first","error");return}I(!0);try{let p=await m("/api/cloud/test-llm",{method:"POST",body:JSON.stringify({api_key:a,base_url:s,model:f})});p.ok?n(`LLM OK! [${p.model}] replied: "${p.reply}"`,"success"):n("LLM check failed: "+(p.error||`HTTP ${p.status}`),"error")}catch(p){n("LLM test failed: "+p.message,"error")}finally{I(!1)}},se=async()=>{C(!0);try{let a={cloud_gateway_enabled:P,telegram_bot_token:k.trim(),llm_base_url:T.trim(),llm_api_key:S.trim(),llm_model:B.trim()};await m("/api/cloud/gateway-config",{method:"PUT",body:JSON.stringify(a)}),n("Gateway & LLM configuration saved!","success"),await v()}catch(a){n("Save failed: "+a.message,"error")}finally{C(!1)}},ne=async()=>{let a=M.trim(),s=G.trim();if(!a||!s){n("Enter both Chat ID and Device ID","error");return}try{await m("/api/cloud/bind",{method:"POST",body:JSON.stringify({chat_id:a,device_id:s})}),O(""),$(""),n(`Bound chat ${a} \u2192 ${s}`,"success"),await v()}catch(f){n("Bind failed: "+f.message,"error")}},re=async a=>{try{await m("/api/cloud/unbind",{method:"POST",body:JSON.stringify({chat_id:String(a)})}),n(`Unbound chat ${a}`,"success"),await v()}catch(s){n("Unbind failed: "+s.message,"error")}},x=Object.keys(E);return(0,e.jsxs)("div",{className:t.stack,children:[(0,e.jsxs)(h,{children:[(0,e.jsxs)("div",{className:r.styles.cardHead,children:[(0,e.jsxs)("div",{className:r.styles.cardTitle,children:[(0,e.jsx)(d,{name:"server",size:16})," Live Status",l&&(0,e.jsx)(c,{label:"Live Status",text:i.status})]}),(0,e.jsx)(q,{tone:b?"success":"neutral",pulse:b,children:b?"Gateway Active":"Gateway Idle"})]}),!l&&(0,e.jsx)("p",{className:r.styles.cardSub,children:i.status}),(0,e.jsxs)("div",{className:t.statusGrid,children:[(0,e.jsxs)("div",{className:t.statusBox,children:[(0,e.jsx)("div",{className:t.statusLabel,children:"Telegram Poller"}),(0,e.jsx)("div",{className:t.statusVal,children:(0,e.jsx)(w,{tone:b?"success":"default",children:b?"Active \xB7 Polling":"Stopped / Disabled"})})]}),(0,e.jsxs)("div",{className:t.statusBox,children:[(0,e.jsx)("div",{className:t.statusLabel,children:"Connected ESP32 Devices"}),(0,e.jsx)("div",{className:t.statusVal,children:(0,e.jsx)(w,{tone:y.length>0?"success":"default",children:y.length>0?`${y.length} online (${y.join(", ")})`:"0 online (device disconnected)"})})]}),(0,e.jsxs)("div",{className:t.statusBox,children:[(0,e.jsx)("div",{className:t.statusLabel,children:"Chat \u21C4 Device Bindings"}),(0,e.jsx)("div",{className:t.statusVal,children:(0,e.jsxs)(w,{tone:x.length>0?"success":"default",children:[x.length," bound"]})})]})]})]}),(0,e.jsxs)(h,{children:[(0,e.jsx)("div",{className:r.styles.cardHead,children:(0,e.jsxs)("div",{className:r.styles.cardTitle,children:[(0,e.jsx)(d,{name:"bot",size:16})," Telegram Bot Gateway",l&&(0,e.jsx)(c,{label:"Telegram Bot Gateway",text:i.telegram})]})}),!l&&(0,e.jsx)("p",{className:r.styles.cardSub,children:i.telegram}),(0,e.jsxs)("div",{className:t.toggleBox,children:[(0,e.jsxs)("div",{children:[(0,e.jsxs)("div",{className:t.fieldHead,children:[(0,e.jsx)("div",{style:{fontWeight:500,fontSize:14,color:"#f5f5f5"},children:"Enable Cloud Telegram Gateway"}),l&&(0,e.jsx)(c,{label:"Enable Cloud Telegram Gateway",text:i.enabled})]}),!l&&(0,e.jsx)("div",{className:t.fieldHint,children:i.enabled})]}),(0,e.jsx)(F,{options:[{label:"Disabled",value:!1},{label:"Enabled",value:!0}],value:P,onChange:a=>z(!!a)})]}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsxs)("div",{className:t.fieldHead,children:[(0,e.jsx)("label",{className:t.fieldLabel,htmlFor:"cloud-telegram-token",children:"Telegram Bot Token"}),l&&(0,e.jsx)(c,{label:"Telegram Bot Token",text:i.token})]}),(0,e.jsx)(u.Password,{id:"cloud-telegram-token",value:k,onChange:a=>D(a.target.value),placeholder:"123456789:ABCdefGhIJKlmNoPQRstuVWXyz",className:"espet-mono"}),!l&&(0,e.jsx)("div",{className:t.fieldHint,children:i.token})]}),(0,e.jsx)("div",{className:t.btnRow,children:(0,e.jsx)(g,{onClick:ie,loading:Z,icon:(0,e.jsx)(d,{name:"check",size:14}),children:"Test Bot Token"})})]}),(0,e.jsxs)(h,{children:[(0,e.jsx)("div",{className:r.styles.cardHead,children:(0,e.jsxs)("div",{className:r.styles.cardTitle,children:[(0,e.jsx)(d,{name:"spark",size:16})," Server-Side LLM Relay",l&&(0,e.jsx)(c,{label:"Server-Side LLM Relay",text:i.relay})]})}),!l&&(0,e.jsx)("p",{className:r.styles.cardSub,children:i.relay}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsxs)("div",{className:t.fieldHead,children:[(0,e.jsx)("label",{className:t.fieldLabel,htmlFor:"cloud-llm-url",children:"API Base URL"}),l&&(0,e.jsx)(c,{label:"API Base URL",text:i.url})]}),(0,e.jsx)(u,{id:"cloud-llm-url",value:T,onChange:a=>H(a.target.value),placeholder:"https://api.openai.com/v1",className:"espet-mono"}),!l&&(0,e.jsx)("div",{className:t.fieldHint,children:i.url})]}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsxs)("div",{className:t.fieldHead,children:[(0,e.jsx)("label",{className:t.fieldLabel,htmlFor:"cloud-llm-key",children:"API Key"}),l&&(0,e.jsx)(c,{label:"API Key",text:i.key})]}),(0,e.jsx)(u.Password,{id:"cloud-llm-key",value:S,onChange:a=>R(a.target.value),placeholder:"sk-\u2026",className:"espet-mono"}),!l&&(0,e.jsx)("div",{className:t.fieldHint,children:i.key})]}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsxs)("div",{className:t.fieldHead,children:[(0,e.jsx)("label",{className:t.fieldLabel,htmlFor:"cloud-llm-model",children:"Model Override (optional)"}),l&&(0,e.jsx)(c,{label:"Model Override",text:i.model})]}),(0,e.jsx)(u,{id:"cloud-llm-model",value:B,onChange:a=>A(a.target.value),placeholder:"gpt-4o-mini, deepseek-chat, qwen/qwen3.8-omni-flash:free\u2026",className:"espet-mono"}),!l&&(0,e.jsx)("div",{className:t.fieldHint,children:i.model})]}),(0,e.jsx)("div",{className:t.btnRow,children:(0,e.jsx)(g,{onClick:oe,loading:ee,icon:(0,e.jsx)(d,{name:"spark",size:14}),children:"Test LLM Connection"})})]}),(0,e.jsxs)(h,{children:[(0,e.jsx)("div",{className:r.styles.cardHead,children:(0,e.jsxs)("div",{className:r.styles.cardTitle,children:[(0,e.jsx)(d,{name:"send",size:16})," Telegram Chat \u21C4 Device Bindings",l&&(0,e.jsx)(c,{label:"Telegram Chat \u21C4 Device Bindings",text:i.bindings})]})}),!l&&(0,e.jsx)("p",{className:r.styles.cardSub,children:i.bindings}),(0,e.jsxs)("table",{className:t.table,children:[(0,e.jsx)("thead",{children:(0,e.jsxs)("tr",{children:[(0,e.jsx)("th",{children:"Telegram Chat ID"}),(0,e.jsx)("th",{children:"ESP32 Device ID"}),(0,e.jsx)("th",{children:"Action"})]})}),(0,e.jsx)("tbody",{children:x.length===0?(0,e.jsx)("tr",{children:(0,e.jsx)("td",{colSpan:3,style:{color:"#737373",textAlign:"center",padding:24},children:"No bindings registered yet."})}):x.map(a=>(0,e.jsxs)("tr",{children:[(0,e.jsx)("td",{className:"espet-mono",children:a}),(0,e.jsx)("td",{className:"espet-mono",children:E[a]}),(0,e.jsx)("td",{children:(0,e.jsx)("button",{className:t.unbindBtn,onClick:()=>re(a),children:"Unbind"})})]},a))})]}),(0,e.jsxs)("div",{className:t.bindForm,children:[(0,e.jsx)(u,{value:M,onChange:a=>O(a.target.value),placeholder:"Chat ID (e.g. 123456789)",className:"espet-mono"}),(0,e.jsx)(u,{value:G,onChange:a=>$(a.target.value),placeholder:"Device ID (e.g. espet-device)",className:"espet-mono"}),(0,e.jsx)(g,{onClick:ne,icon:(0,e.jsx)(d,{name:"plus",size:14}),children:"Bind"})]})]}),(0,e.jsxs)("div",{className:N(t.btnRow,t.actions),children:[(0,e.jsx)(g,{onClick:v,icon:(0,e.jsx)(d,{name:"refresh",size:14}),children:"Reload"}),l&&(0,e.jsx)(c,{label:"Hybrid Mode",text:i.hybrid}),(0,e.jsx)(g,{type:"primary",onClick:se,loading:Y,icon:(0,e.jsx)(d,{name:"save",size:14}),className:t.saveButton,children:l?"Save & Restart":"Save Configuration & Restart Gateway"})]}),!l&&(0,e.jsxs)("div",{className:r.styles.sectionNote,children:[(0,e.jsx)(d,{name:"info",size:16}),(0,e.jsx)("span",{children:i.hybrid})]})]})}export{xe as CloudView};
