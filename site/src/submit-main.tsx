import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { LangProvider } from "./lang";
import { Submit } from "./Submit";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["قیمت‌هایتان را در صرفه ثبت کنید", "Put your prices on Sarfeh"] as const;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LangProvider titles={TITLES}>
      <Submit />
    </LangProvider>
  </StrictMode>,
);
