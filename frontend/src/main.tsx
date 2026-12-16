import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { iconUrl } from "./components/Logo";
import "./styles.css";

const favicon = document.createElement("link");
favicon.rel = "icon";
favicon.href = iconUrl;
document.head.append(favicon);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
