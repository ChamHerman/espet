import{a as v,b as y,c as J}from"./chunk-C6COAP5R.js";import{a as U}from"./chunk-MN2JO5FE.js";import{G as H,J as M,Q as l,R as r,Z as $,a as ae,l as p,r as G,x as c}from"./chunk-L6JJCDR3.js";import{d as k}from"./chunk-NM6J3ND7.js";var s=k(ae(),1);var e=k(H(),1),se=M(({css:t})=>({stack:t`
    display: flex;
    flex-direction: column;
    gap: 20px;
  `,statusGrid:t`
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin-bottom: 8px;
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
  `,btnRow:t`
    display: flex;
    gap: 10px;
    align-items: center;
    justify-content: flex-end;
    margin-top: 18px;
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
    @media (max-width: 640px) {
      grid-template-columns: 1fr;
    }
  `}));function ue(){let{styles:t}=se(),n=J(),{toast:i}=$(),[oe,K]=(0,s.useState)(!0),[V,T]=(0,s.useState)(!1),[W,S]=(0,s.useState)(!1),[F,L]=(0,s.useState)(!1),[C,_]=(0,s.useState)(!1),[h,B]=(0,s.useState)(""),[N,I]=(0,s.useState)("https://api.openai.com/v1"),[x,P]=(0,s.useState)(""),[w,D]=(0,s.useState)(""),[g,j]=(0,s.useState)(!1),[f,q]=(0,s.useState)([]),[z,Q]=(0,s.useState)({}),[R,O]=(0,s.useState)(""),[A,E]=(0,s.useState)(""),m=(0,s.useCallback)(async()=>{try{let a=await r("/api/cloud/gateway-config");_(!!a.cloud_gateway_enabled),B(a.telegram_bot_token||""),I(a.llm_base_url||"https://api.openai.com/v1"),P(a.llm_api_key||""),D(a.llm_model||""),j(!!a.poller_running);let o=await r("/api/cloud/devices");q(o.connected||[]);let u=await r("/api/cloud/bindings");Q(u.bindings||{})}catch(a){i("Failed to load cloud gateway: "+a.message,"error")}finally{K(!1)}},[i]);(0,s.useEffect)(()=>{m()},[m]);let X=async()=>{let a=h.trim();if(!a){i("Enter a bot token first","error");return}S(!0);try{let o=await r("/api/cloud/test-telegram",{method:"POST",body:JSON.stringify({token:a})});o.ok&&o.bot?i(`Token valid! Bot: @${o.bot.username} (${o.bot.first_name})`,"success"):i("Telegram check failed: "+(o.error||"unknown error"),"error")}catch(o){i("Telegram test failed: "+o.message,"error")}finally{S(!1)}},Y=async()=>{let a=x.trim(),o=N.trim(),u=w.trim();if(!a||!o){i("Enter API key and Base URL first","error");return}L(!0);try{let d=await r("/api/cloud/test-llm",{method:"POST",body:JSON.stringify({api_key:a,base_url:o,model:u})});d.ok?i(`LLM OK! [${d.model}] replied: "${d.reply}"`,"success"):i("LLM check failed: "+(d.error||`HTTP ${d.status}`),"error")}catch(d){i("LLM test failed: "+d.message,"error")}finally{L(!1)}},Z=async()=>{T(!0);try{let a={cloud_gateway_enabled:C,telegram_bot_token:h.trim(),llm_base_url:N.trim(),llm_api_key:x.trim(),llm_model:w.trim()};await r("/api/cloud/gateway-config",{method:"PUT",body:JSON.stringify(a)}),i("Gateway & LLM configuration saved!","success"),await m()}catch(a){i("Save failed: "+a.message,"error")}finally{T(!1)}},ee=async()=>{let a=R.trim(),o=A.trim();if(!a||!o){i("Enter both Chat ID and Device ID","error");return}try{await r("/api/cloud/bind",{method:"POST",body:JSON.stringify({chat_id:a,device_id:o})}),O(""),E(""),i(`Bound chat ${a} \u2192 ${o}`,"success"),await m()}catch(u){i("Bind failed: "+u.message,"error")}},te=async a=>{try{await r("/api/cloud/unbind",{method:"POST",body:JSON.stringify({chat_id:String(a)})}),i(`Unbound chat ${a}`,"success"),await m()}catch(o){i("Unbind failed: "+o.message,"error")}},b=Object.keys(z);return(0,e.jsxs)("div",{className:t.stack,children:[(0,e.jsxs)(v,{children:[(0,e.jsxs)("div",{className:n.styles.cardHead,children:[(0,e.jsxs)("div",{className:n.styles.cardTitle,children:[(0,e.jsx)(l,{name:"server",size:16})," Live Status"]}),(0,e.jsx)(U,{tone:g?"success":"neutral",pulse:g,children:g?"Gateway Active":"Gateway Idle"})]}),(0,e.jsx)("p",{className:n.styles.cardSub,children:"Current runtime state of the gateway background worker and device WebSocket links."}),(0,e.jsxs)("div",{className:t.statusGrid,children:[(0,e.jsxs)("div",{className:t.statusBox,children:[(0,e.jsx)("div",{className:t.statusLabel,children:"Telegram Poller"}),(0,e.jsx)("div",{className:t.statusVal,children:(0,e.jsx)(y,{tone:g?"success":"default",children:g?"Active \xB7 Polling":"Stopped / Disabled"})})]}),(0,e.jsxs)("div",{className:t.statusBox,children:[(0,e.jsx)("div",{className:t.statusLabel,children:"Connected ESP32 Devices"}),(0,e.jsx)("div",{className:t.statusVal,children:(0,e.jsx)(y,{tone:f.length>0?"success":"default",children:f.length>0?`${f.length} online (${f.join(", ")})`:"0 online (device disconnected)"})})]}),(0,e.jsxs)("div",{className:t.statusBox,children:[(0,e.jsx)("div",{className:t.statusLabel,children:"Chat \u21C4 Device Bindings"}),(0,e.jsx)("div",{className:t.statusVal,children:(0,e.jsxs)(y,{tone:b.length>0?"success":"default",children:[b.length," bound"]})})]})]})]}),(0,e.jsxs)(v,{children:[(0,e.jsx)("div",{className:n.styles.cardHead,children:(0,e.jsxs)("div",{className:n.styles.cardTitle,children:[(0,e.jsx)(l,{name:"bot",size:16})," Telegram Bot Gateway"]})}),(0,e.jsx)("p",{className:n.styles.cardSub,children:"The server long-polls Telegram on this token and relays messages over WebSocket to the bound ESP32. The device never creates Telegram HTTPS sockets."}),(0,e.jsxs)("div",{className:t.toggleBox,children:[(0,e.jsxs)("div",{children:[(0,e.jsx)("div",{style:{fontWeight:500,fontSize:14,color:"#f5f5f5"},children:"Enable Cloud Telegram Gateway"}),(0,e.jsx)("div",{className:t.fieldHint,children:"When off, the backend does not poll Telegram."})]}),(0,e.jsx)(G,{options:[{label:"Disabled",value:!1},{label:"Enabled",value:!0}],value:C,onChange:a=>_(!!a)})]}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsx)("label",{className:t.fieldLabel,children:"Telegram Bot Token"}),(0,e.jsx)(c.Password,{value:h,onChange:a=>B(a.target.value),placeholder:"123456789:ABCdefGhIJKlmNoPQRstuVWXyz",className:"espet-mono"}),(0,e.jsx)("div",{className:t.fieldHint,children:"From @BotFather. Saved on server \u2014 never transmitted to ESP32 firmware."})]}),(0,e.jsx)("div",{className:t.btnRow,children:(0,e.jsx)(p,{onClick:X,loading:W,icon:(0,e.jsx)(l,{name:"check",size:14}),children:"Test Bot Token"})})]}),(0,e.jsxs)(v,{children:[(0,e.jsx)("div",{className:n.styles.cardHead,children:(0,e.jsxs)("div",{className:n.styles.cardTitle,children:[(0,e.jsx)(l,{name:"spark",size:16})," Server-Side LLM Relay"]})}),(0,e.jsx)("p",{className:n.styles.cardSub,children:"The ESP32 agent builds chat completion prompts; the backend injects the API key and forwards them to the provider. The device never holds the LLM key."}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsx)("label",{className:t.fieldLabel,children:"API Base URL"}),(0,e.jsx)(c,{value:N,onChange:a=>I(a.target.value),placeholder:"https://api.openai.com/v1",className:"espet-mono"}),(0,e.jsx)("div",{className:t.fieldHint,children:"OpenAI-compatible endpoint (OpenAI, DeepSeek, OpenRouter, Ollama, LM Studio, vLLM)."})]}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsx)("label",{className:t.fieldLabel,children:"API Key"}),(0,e.jsx)(c.Password,{value:x,onChange:a=>P(a.target.value),placeholder:"sk-\u2026",className:"espet-mono"}),(0,e.jsx)("div",{className:t.fieldHint,children:"Stored safely on this server. Never shared with the microcontroller."})]}),(0,e.jsxs)("div",{className:t.formGroup,children:[(0,e.jsx)("label",{className:t.fieldLabel,children:"Model Override (optional)"}),(0,e.jsx)(c,{value:w,onChange:a=>D(a.target.value),placeholder:"gpt-4o-mini, deepseek-chat, qwen/qwen3.8-omni-flash:free\u2026",className:"espet-mono"}),(0,e.jsx)("div",{className:t.fieldHint,children:"If left empty, the model requested by the device firmware is preserved."})]}),(0,e.jsx)("div",{className:t.btnRow,children:(0,e.jsx)(p,{onClick:Y,loading:F,icon:(0,e.jsx)(l,{name:"spark",size:14}),children:"Test LLM Connection"})})]}),(0,e.jsxs)(v,{children:[(0,e.jsx)("div",{className:n.styles.cardHead,children:(0,e.jsxs)("div",{className:n.styles.cardTitle,children:[(0,e.jsx)(l,{name:"send",size:16})," Telegram Chat \u21C4 Device Bindings"]})}),(0,e.jsx)("p",{className:n.styles.cardSub,children:"Incoming Telegram messages from a chat ID are forwarded only to the matching ESP32 device ID. Auto-binds on the first message if exactly one device is online."}),(0,e.jsxs)("table",{className:t.table,children:[(0,e.jsx)("thead",{children:(0,e.jsxs)("tr",{children:[(0,e.jsx)("th",{children:"Telegram Chat ID"}),(0,e.jsx)("th",{children:"ESP32 Device ID"}),(0,e.jsx)("th",{style:{width:80},children:"Action"})]})}),(0,e.jsx)("tbody",{children:b.length===0?(0,e.jsx)("tr",{children:(0,e.jsx)("td",{colSpan:3,style:{color:"#737373",textAlign:"center",padding:24},children:"No bindings registered yet."})}):b.map(a=>(0,e.jsxs)("tr",{children:[(0,e.jsx)("td",{className:"espet-mono",children:a}),(0,e.jsx)("td",{className:"espet-mono",children:z[a]}),(0,e.jsx)("td",{children:(0,e.jsx)("button",{className:t.unbindBtn,onClick:()=>te(a),children:"Unbind"})})]},a))})]}),(0,e.jsxs)("div",{className:t.bindForm,children:[(0,e.jsx)(c,{value:R,onChange:a=>O(a.target.value),placeholder:"Chat ID (e.g. 123456789)",className:"espet-mono"}),(0,e.jsx)(c,{value:A,onChange:a=>E(a.target.value),placeholder:"Device ID (e.g. espet-device)",className:"espet-mono"}),(0,e.jsx)(p,{onClick:ee,icon:(0,e.jsx)(l,{name:"plus",size:14}),children:"Bind"})]})]}),(0,e.jsxs)("div",{className:t.btnRow,style:{marginTop:10},children:[(0,e.jsx)(p,{onClick:m,icon:(0,e.jsx)(l,{name:"refresh",size:14}),children:"Reload"}),(0,e.jsx)(p,{type:"primary",onClick:Z,loading:V,icon:(0,e.jsx)(l,{name:"save",size:14}),style:{paddingInline:26},children:"Save Configuration & Restart Gateway"})]}),(0,e.jsxs)("div",{className:n.styles.sectionNote,children:[(0,e.jsx)(l,{name:"info",size:16}),(0,e.jsx)("span",{children:"Hybrid Mode keeps secrets and heavy network polling on your local server, while the ESP32 focuses on real-time voice, hardware control, and local sensors over the lightweight LAN WebSocket protocol."})]})]})}export{ue as CloudView};
