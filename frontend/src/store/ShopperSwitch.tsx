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
  session: Session;
  locale: Locale;
  onSwitch: (customerId: string) => void;
}

export function ShopperSwitch({ s, session, locale, onSwitch }: SwitchProps) {
  const [open, setOpen] = useState(false);
  const [customers, setCustomers] = useState<CustomerCard[]>([]);
  const box = useRef<HTMLDivElement>(null);
  const me = session.customer;

  useEffect(() => {
    if (open && customers.length === 0) api.customers().then(setCustomers).catch(() => setCustomers([]));
  }, [open, customers.length]);

  // Close on a click outside or on Escape.
  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => box.current?.contains(event.target as Node) || setOpen(false);
    const escape = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div className="shopper-switch" ref={box}>
      <button
        type="button"
        className="shopper"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={s.shoppingAs(me.name ?? me.id)}
        onClick={() => setOpen(!open)}
      >
        <span className="avatar">{initials(me.name ?? me.id)}</span>
        <span className="shopper-text">
          {(me.name ?? me.id).split(" ")[0]}
          <span className="where">
            <Icon name="map-pin" size={14} />
            <span className="region">{me.region}</span>
          </span>
        </span>
        <Icon name="chevron-down" size={16} className="muted" />
      </button>
      {open && (
        <div className="shopper-menu">
          <p className="muted small">{s.switchHint}</p>
          <ul role="listbox" aria-label={s.whoIsShopping}>
            {customers.map((customer) => {
              const current = customer.id === me.id;
              return (
                <li key={customer.id} role="option" aria-selected={current}>
                  <button
                    type="button"
                    className={current ? "on" : ""}
                    onClick={() => {
                      setOpen(false);
                      if (!current) onSwitch(customer.id);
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
