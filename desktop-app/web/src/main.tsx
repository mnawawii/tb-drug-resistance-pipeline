import React from "react";
import ReactDOM from "react-dom/client";
import "./styles/tokens.css";
import { LanguageProvider } from "./i18n";
import { ToastProvider } from "./components/Toast";
import { App } from "./App";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <LanguageProvider>
      <ToastProvider>
        <App />
      </ToastProvider>
    </LanguageProvider>
  </React.StrictMode>
);
