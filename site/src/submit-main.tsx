import { LangProvider } from "./lang";
import { Submit } from "./Submit";
import { mount } from "./mount";
import "@pendar/tokens.css";
import "./site.css";

const TITLES = ["قیمت‌هایتان را در صرفه ثبت کنید", "Put your prices on Sarfeh"] as const;

mount(
  <LangProvider titles={TITLES}>
    <Submit />
  </LangProvider>,
);
