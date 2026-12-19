// Who is shopping, in the header. A visitor gets the list of demo customers to sign in; a customer gets
// «Minha conta» (orders, Mira's preferences, «Avise-me», profile) and «Trocar cliente», which opens the list.
// Picking a customer starts a new session as them, so region, currency and stock follow.
import { useEffect, useRef, useState } from "react";
import { api, type CustomerCard, type Session } from "../api";
import type { Locale } from "../i18n";
import { countryName } from "../screens/Welcome";
import { Icon } from "./Icon";
import { regionName, type StoreText } from "./storeText";

interface SwitchProps {
  s: StoreText;
  /** Null for a visitor who has not signed in: the list then signs in instead of switching. */
  me: Session["customer"] | null;
  locale: Locale;
  open: boolean;
  onOpen: (open: boolean) => void;
  onPick: (customerId: string) => void;
  /** Opens «Minha conta», at one of its sections. */
  onAccount: (section: AccountSection) => void;
  /** Opened from «Minha conta» › «Trocar cliente»: show the list straight away. */
  listFirst?: boolean;
}

export type AccountSection = "orders" | "favorites" | "preferences" | "alerts" | "profile";
export const ACCOUNT_SECTIONS: AccountSection[] = ["orders", "favorites", "preferences", "alerts", "profile"];

export function ShopperSwitch({ s, me, locale, open, onOpen, onPick, onAccount, listFirst = false }: SwitchProps) {
  const [customers, setCustomers] = useState<CustomerCard[]>([]);
  const [listing, setListing] = useState(false); // a customer chose «Trocar cliente»
  const showList = !me || listing || listFirst;
  const box = useRef<HTMLDivElement>(null);
  const name = me ? (me.name ?? me.id).split(" ")[0] : null;

  useEffect(() => {
    if (open && showList && customers.length === 0) api.customers().then(setCustomers).catch(() => setCustomers([]));
  }, [open, showList, customers.length]);

  // Close on a click outside or on Escape.
  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => box.current?.contains(event.target as Node) || onOpen(false);
    const escape = (event: KeyboardEvent) => event.key === "Escape" && onOpen(false);
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open, onOpen]);

  return (
    <div className="shopper-switch" ref={box}>
      <button
        type="button"
        className="shopper"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={me ? s.shoppingAs(me.name ?? me.id) : s.whoIsShopping}
        onClick={() => {
          setListing(false);
          onOpen(!open);
        }}
      >
        <span className="avatar">{me ? initials(me.name ?? me.id) : <Icon name="user" size={16} />}</span>
        <span className="header-two">
          <span className="small muted">{name ? s.hello(name) : s.helloGuest}</span>
          <b>
            {me ? s.account.menuLabel : s.signIn}
            <Icon name="chevron-down" size={14} />
          </b>
        </span>
      </button>
      {open && me && !listing && (
        <div className="shopper-menu account-menu">
          <div className="account-menu-me">
            <span className="avatar">{initials(me.name ?? me.id)}</span>
            <span>
              <b>{me.name ?? me.id}</b>
              <span className="muted small">
                {countryName(me.country, locale)} · {regionName(me.region, locale)}
              </span>
            </span>
          </div>
          <ul>
            {ACCOUNT_SECTIONS.map((section) => (
              <li key={section}>
                <button
                  type="button"
                  onClick={() => {
                    onOpen(false);
                    onAccount(section);
                  }}
                >
                  {s.account[section]}
                </button>
              </li>
            ))}
          </ul>
          <button type="button" className="account-menu-switch" onClick={() => setListing(true)}>
            {s.account.switchCustomer}
          </button>
        </div>
      )}
      {open && showList && (
        <div className="shopper-menu">
          <p className="muted small">{me ? s.switchHint : s.pickHint}</p>
          <ul role="listbox" aria-label={s.whoIsShopping}>
            {customers.map((customer) => {
              const current = customer.id === me?.id;
              return (
                <li key={customer.id} role="option" aria-selected={current}>
                  <button
                    type="button"
                    className={current ? "on" : ""}
                    onClick={() => {
                      onOpen(false);
                      if (!current) onPick(customer.id);
                    }}
                  >
                    <span className="avatar">{initials(customer.name ?? customer.id)}</span>
                    <span className="shopper-text">
                      <b>{customer.name ?? customer.id}</b>
                      <span className="muted small">{countryName(customer.country, locale)}</span>
                    </span>
                    {!sameName(regionName(customer.region, locale), countryName(customer.country, locale)) && (
                      <span className="region-chip" title={s.shipsFrom}>{regionName(customer.region, locale)}</span>
                    )}
                    {current && <Icon name="check" size={18} className="check" />}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}

export function initials(name: string): string {
  return name
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

// The chip only adds something when the region is not the country itself ("México" ships from "EUA").
const sameName = (a: string | null, b: string | null) => a?.replace(/\s/g, " ") === b?.replace(/\s/g, " ");
