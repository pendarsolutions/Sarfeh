import { LangProvider } from "./lang";
import { Reports } from "./Reports";
import { mount } from "./mount";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["گزارش تست سرورهای ابری ایران", "Reports of Iranian cloud server tests"] as const;

mount(
  <LangProvider titles={TITLES}>
    <Reports />
  </LangProvider>,
);
