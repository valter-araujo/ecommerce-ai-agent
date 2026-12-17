// Who is shopping, in the header: a button with the shopper's face and region that opens the list of demo
// customers. Picking one starts a new session as that customer, so region, currency and stock follow.
import { useEffect, useRef, useState } from "react";
import { api, type CustomerCard, type Session } from "../api";
import type { Locale } from "../i18n";
import { countryName } from "../screens/Welcome";
import { Icon } from "./Icon";
import type { StoreText } from "./storeText";

interface SwitchProps {
  s: StoreText;
  /** Null for a visitor who has not signed in: the list then signs in instead of switching. */
  me: Session["customer"] | null;
  locale: Locale;
  open: boolean;
  onOpen: (open: boolean) => void;
  onPick: (customerId: string) => void;
}

export function ShopperSwitch({ s, me, locale, open, onOpen, onPick }: SwitchProps) {
  const [customers, setCustomers] = useState<CustomerCard[]>([]);
  const box = useRef<HTMLDivElement>(null);
  const name = me ? (me.name ?? me.id).split(" ")[0] : null;

  useEffect(() => {
    if (open && customers.length === 0) api.customers().then(setCustomers).catch(() => setCustomers([]));
  }, [open, customers.length]);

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
        onClick={() => onOpen(!open)}
      >
        <span className="avatar">{me ? initials(me.name ?? me.id) : <Icon name="user" size={16} />}</span>
        <span className="header-two">
          <span className="small muted">{name ? s.hello(name) : s.helloGuest}</span>
          <b>
            {me ? s.changeCustomer : s.signIn}
            <Icon name="chevron-down" size={14} />
          </b>
        </span>
      </button>
      {open && (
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
                    <span className="region-chip">{customer.region}</span>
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
