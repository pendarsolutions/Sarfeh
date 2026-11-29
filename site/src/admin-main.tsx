import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Admin } from "./Admin";
import { LangProvider } from "./lang";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["درخواست‌های ثبت قیمت", "Price submissions"] as const;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LangProvider titles={TITLES}>
      <Admin />
    </LangProvider>
  </StrictMode>,
);
