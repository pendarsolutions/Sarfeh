import { LangProvider } from "./lang";
import { Performance } from "./Performance";
import { mount } from "./mount";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["عملکرد سرورهای ابری ایران، تست‌شده", "Iranian cloud servers, tested"] as const;

mount(
  <LangProvider titles={TITLES}>
    <Performance />
  </LangProvider>,
);
