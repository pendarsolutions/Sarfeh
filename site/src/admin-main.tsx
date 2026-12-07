import { Admin } from "./Admin";
import { LangProvider } from "./lang";
import { mount } from "./mount";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["درخواست‌های ثبت قیمت", "Price submissions"] as const;

mount(
  <LangProvider titles={TITLES}>
    <Admin />
  </LangProvider>,
);
