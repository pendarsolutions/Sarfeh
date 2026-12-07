import { LangProvider } from "./lang";
import { Prices } from "./Prices";
import { mount } from "./mount";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["قیمت سرور ابری در ایران، کنار هم", "Iranian cloud server prices, side by side"] as const;

mount(
  <LangProvider titles={TITLES}>
    <Prices />
  </LangProvider>,
);
