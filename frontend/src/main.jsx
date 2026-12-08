import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./responsive.css";
import { ThemeProvider } from "./Common_Component/ThemeProvider";
import { initializeTheme } from "./Common_Component/themeUtils";
import { applySettingsPreferences } from "./Pages/Dashboard/Member/settingsPreferences";

initializeTheme();
applySettingsPreferences();

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <ThemeProvider>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </ThemeProvider>
  </React.StrictMode>
);
