import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Login } from "./views/Login";
import "./global.css";

const el = document.getElementById("root");
if (el) {
  createRoot(el).render(location.pathname === "/login" ? <Login /> : <App />);
}
