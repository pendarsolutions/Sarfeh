import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { LangProvider } from "./lang";
import { Performance } from "./Performance";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["عملکرد سرورهای ابری ایران، تست‌شده", "Iranian cloud servers, tested"] as const;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LangProvider titles={TITLES}>
      <Performance />
    </LangProvider>
  </StrictMode>,
);
